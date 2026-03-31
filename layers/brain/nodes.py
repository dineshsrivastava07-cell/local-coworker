"""
Brain Layer - Workflow Nodes
Implements the individual nodes for the LangGraph workflow.
Each node is a function that transforms the state.

Flow: User → Router → Planner → Executor (via Goose) → Critic → Responder
"""
import json
import logging
from typing import Any, Optional
from datetime import datetime
import uuid

from core.models import (
    Message, MessageRole, TaskPlan, TaskStep, TaskStatus,
    ToolCall, ToolResult, ApprovalRequest, ApprovalStatus, ActionCategory
)
from core.exceptions import LLMError, ToolError, SafetyError

from layers.brain.state import (
    AgentGraphState, WorkflowPhase, IntentType, 
    StateManager, update_state_timestamp
)
from layers.intelligence.ollama import OllamaClient
from layers.intelligence.prompts import (
    SYSTEM_PROMPT_ROUTER, SYSTEM_PROMPT_PLANNER,
    SYSTEM_PROMPT_EXECUTOR, SYSTEM_PROMPT_CRITIC,
    build_chat_messages, format_tool_result
)
from layers.memory.chroma import ChromaMemory
from layers.execution.goose import GooseExecutor, GooseTask, GooseToolBridge, create_goose_bridge
from safety.classifier import ActionClassifier
from safety.gate import ApprovalGate, SafeDefaultsEnforcer
from tools.base import ToolRegistry, get_tool_registry

logger = logging.getLogger(__name__)


class WorkflowNodes:
    """
    Collection of nodes for the LangGraph workflow.
    Each method is a node that processes and returns state.
    
    Execution Flow:
        Router → Planner → Executor (Goose) → Critic → Responder
    """
    
    def __init__(
        self,
        llm_client: OllamaClient,
        memory: ChromaMemory,
        classifier: ActionClassifier,
        approval_gate: ApprovalGate,
        safe_defaults: SafeDefaultsEnforcer,
        tool_registry: ToolRegistry = None,
        goose_bridge: Optional[GooseToolBridge] = None,
        use_goose: bool = True
    ):
        self.llm = llm_client
        self.memory = memory
        self.classifier = classifier
        self.approval_gate = approval_gate
        self.safe_defaults = safe_defaults
        self.tool_registry = tool_registry or get_tool_registry()
        self.state_manager = StateManager()
        
        # Goose is the primary execution engine
        self.use_goose = use_goose
        self.goose_bridge = goose_bridge or (create_goose_bridge() if use_goose else None)
        
        if self.use_goose and self.goose_bridge:
            logger.info("WorkflowNodes: Goose execution engine enabled")
        else:
            logger.info("WorkflowNodes: Using direct tool execution (Goose disabled)")
    
    # =========================================================================
    # ROUTER NODE - Determines intent and routing
    # =========================================================================
    
    async def router_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Routes the user input to the appropriate workflow path.
        Determines: intent type, complexity, tool requirements.
        """
        logger.info("Router: Analyzing user input")
        
        try:
            user_input = state["current_input"]
            
            # Build routing prompt
            routing_prompt = f"""Analyze this user request and respond with JSON only:

User: {user_input}

Respond with exactly this JSON structure:
{{
    "intent_type": "task|question|conversation|clarification|confirmation|cancellation",
    "requires_tools": true|false,
    "complexity_score": 0.0-1.0,
    "reasoning": "brief explanation"
}}

Guidelines:
- "task": User wants something done (create, send, organize, automate)
- "question": User wants information or explanation
- "conversation": Casual chat, greetings, small talk
- "clarification": User asking for more details about previous response
- "confirmation": User confirming a proposed action
- "cancellation": User canceling or stopping something

complexity_score:
- 0.0-0.3: Simple (single action, direct answer)
- 0.4-0.6: Moderate (few steps, some context needed)
- 0.7-1.0: Complex (multi-step, research, multiple tools)
"""
            
            # Get LLM response
            response = await self.llm.generate(
                prompt=routing_prompt,
                system=SYSTEM_PROMPT_ROUTER,
                temperature=0.1  # Low temperature for consistent routing
            )
            
            # Parse JSON response
            try:
                # Extract JSON from response
                response_text = response.strip()
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0]
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0]
                
                routing_result = json.loads(response_text)
            except json.JSONDecodeError:
                # Fallback to task intent
                logger.warning("Router: Failed to parse JSON, defaulting to task intent")
                routing_result = {
                    "intent_type": "task",
                    "requires_tools": True,
                    "complexity_score": 0.5
                }
            
            # Update state
            intent_str = routing_result.get("intent_type", "task").upper()
            try:
                state["intent_type"] = IntentType[intent_str]
            except KeyError:
                state["intent_type"] = IntentType.TASK
            
            state["requires_tools"] = routing_result.get("requires_tools", True)
            state["complexity_score"] = float(routing_result.get("complexity_score", 0.5))
            
            # Determine next phase based on intent
            if state["intent_type"] in [IntentType.TASK]:
                state["phase"] = WorkflowPhase.PLANNING
            elif state["intent_type"] in [IntentType.QUESTION, IntentType.CONVERSATION]:
                state["phase"] = WorkflowPhase.RESPONDING
            elif state["intent_type"] == IntentType.CONFIRMATION:
                # Handle confirmation of pending approval
                if state.get("pending_approval"):
                    state["approval_status"] = ApprovalStatus.APPROVED
                    state["phase"] = WorkflowPhase.EXECUTING
                else:
                    state["phase"] = WorkflowPhase.RESPONDING
            elif state["intent_type"] == IntentType.CANCELLATION:
                if state.get("pending_approval"):
                    state["approval_status"] = ApprovalStatus.DENIED
                state["phase"] = WorkflowPhase.RESPONDING
            else:
                state["phase"] = WorkflowPhase.RESPONDING
            
            logger.info(f"Router: Intent={state['intent_type']}, Phase={state['phase']}")
            
        except Exception as e:
            logger.error(f"Router error: {e}")
            state = self.state_manager.set_error(state, f"Routing failed: {str(e)}")
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # PLANNER NODE - Creates execution plan
    # =========================================================================
    
    async def planner_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Creates a detailed execution plan for the task.
        Breaks down complex tasks into steps with tool assignments.
        """
        logger.info("Planner: Creating execution plan")
        
        try:
            user_input = state["current_input"]
            context = state.get("relevant_context", [])
            preferences = state.get("user_preferences", {})
            
            # Get available tools
            available_tools = self.tool_registry.get_tool_definitions()
            tools_desc = "\n".join([
                f"- {t['name']}: {t['description']}"
                for t in available_tools
            ])
            
            # Build planning prompt
            planning_prompt = f"""Create an execution plan for this task:

User Request: {user_input}

Available Tools:
{tools_desc}

Context from Memory:
{json.dumps(context[:3], indent=2) if context else "No relevant context"}

User Preferences:
{json.dumps(preferences, indent=2) if preferences else "No specific preferences"}

Respond with JSON only:
{{
    "task_description": "Clear description of what needs to be done",
    "steps": [
        {{
            "step_number": 1,
            "description": "What this step does",
            "tool_name": "tool to use or null",
            "tool_action": "specific action or null",
            "tool_params": {{}},
            "depends_on": [],
            "estimated_risk": "safe|moderate|critical"
        }}
    ],
    "estimated_duration": "short|medium|long",
    "requires_user_input": false,
    "warnings": []
}}

Guidelines:
- Break complex tasks into clear steps
- Assign appropriate tools to each step
- Mark dangerous operations as critical
- Consider dependencies between steps
- Include validation/verification steps for important tasks
"""
            
            response = await self.llm.generate(
                prompt=planning_prompt,
                system=SYSTEM_PROMPT_PLANNER,
                temperature=0.3
            )
            
            # Parse plan
            try:
                response_text = response.strip()
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0]
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0]
                
                plan_data = json.loads(response_text)
            except json.JSONDecodeError:
                logger.warning("Planner: Failed to parse JSON, creating simple plan")
                plan_data = {
                    "task_description": user_input,
                    "steps": [{
                        "step_number": 1,
                        "description": "Execute the requested task",
                        "tool_name": None,
                        "tool_action": None,
                        "tool_params": {},
                        "depends_on": [],
                        "estimated_risk": "safe"
                    }]
                }
            
            # Convert to TaskPlan model
            steps = []
            for step_data in plan_data.get("steps", []):
                risk_str = step_data.get("estimated_risk", "safe").upper()
                try:
                    category = ActionCategory[risk_str]
                except KeyError:
                    category = ActionCategory.SAFE
                
                step = TaskStep(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    step_number=step_data.get("step_number", len(steps) + 1),
                    description=step_data.get("description", ""),
                    tool_name=step_data.get("tool_name"),
                    tool_action=step_data.get("tool_action"),
                    tool_params=step_data.get("tool_params", {}),
                    depends_on=step_data.get("depends_on", []),
                    status=TaskStatus.PENDING,
                    action_category=category
                )
                steps.append(step)
            
            task_plan = TaskPlan(
                id=f"plan_{uuid.uuid4().hex[:8]}",
                task_description=plan_data.get("task_description", user_input),
                steps=steps,
                total_steps=len(steps),
                status=TaskStatus.PENDING
            )
            
            state["task_plan"] = task_plan
            state["current_step_index"] = 0
            state["phase"] = WorkflowPhase.EXECUTING
            
            logger.info(f"Planner: Created plan with {len(steps)} steps")
            
        except Exception as e:
            logger.error(f"Planner error: {e}")
            state = self.state_manager.set_error(state, f"Planning failed: {str(e)}")
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # EXECUTOR NODE - Executes tool calls
    # =========================================================================
    
    async def executor_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Executes the current step in the plan.
        Handles tool calls, safety checks, and result collection.
        """
        logger.info("Executor: Processing current step")
        state = self.state_manager.increment_iteration(state)
        
        if not self.state_manager.can_continue(state):
            return state
        
        try:
            current_step = self.state_manager.get_current_step(state)
            
            if not current_step:
                # No more steps, move to response generation
                state["phase"] = WorkflowPhase.RESPONDING
                return update_state_timestamp(state)
            
            # Check if step requires tool execution
            if current_step.tool_name and current_step.tool_action:
                # Classify the action for safety
                category = self.classifier.classify_action(
                    tool_name=current_step.tool_name,
                    action=current_step.tool_action,
                    params=current_step.tool_params
                )
                state["action_category"] = category
                
                # Check if approval is needed
                if category in [ActionCategory.CRITICAL, ActionCategory.MODERATE]:
                    state["requires_approval"] = True
                    
                    # Check if we already have approval
                    if state.get("approval_status") != ApprovalStatus.APPROVED:
                        # Create approval request
                        approval_req = ApprovalRequest(
                            id=f"approval_{uuid.uuid4().hex[:8]}",
                            action_description=f"{current_step.tool_name}.{current_step.tool_action}",
                            action_details=current_step.tool_params,
                            category=category,
                            step_id=current_step.id,
                            auto_approve_timeout=None  # No auto-approve for critical
                        )
                        state["pending_approval"] = approval_req
                        state["phase"] = WorkflowPhase.APPROVING
                        
                        logger.info(f"Executor: Requesting approval for {category} action")
                        return update_state_timestamp(state)
                
                # Check for blocked actions
                if category == ActionCategory.BLOCKED:
                    result = ToolResult(
                        tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                        tool_name=current_step.tool_name,
                        action=current_step.tool_action,
                        success=False,
                        output=None,
                        error="This action is blocked for safety reasons"
                    )
                    state["tool_results"].append(result)
                    state = self.state_manager.mark_step_complete(state)
                    return update_state_timestamp(state)
                
                # Apply safe defaults if needed
                params = current_step.tool_params.copy()
                if category in [ActionCategory.MODERATE, ActionCategory.CRITICAL]:
                    params, was_modified = self.safe_defaults.apply_defaults(
                        current_step.tool_name,
                        current_step.tool_action,
                        params
                    )
                    if was_modified:
                        state["safe_mode_applied"] = True
                
                # Execute the tool - USE GOOSE as the execution engine
                try:
                    if self.use_goose and self.goose_bridge:
                        # Execute via Goose (primary execution path)
                        logger.info(f"Executing via Goose: {current_step.tool_name}.{current_step.tool_action}")
                        
                        goose_task = GooseTask(
                            task_id=f"task_{uuid.uuid4().hex[:8]}",
                            instruction=f"{current_step.tool_action}: {json.dumps(params)}",
                            context={
                                "tool": current_step.tool_name,
                                "action": current_step.tool_action,
                                "step_description": current_step.description,
                            },
                            working_dir=params.get("working_dir"),
                            category=category
                        )
                        
                        goose_result = await self.goose_bridge.execute(
                            tool_name=current_step.tool_name,
                            action=current_step.tool_action,
                            params=params,
                            task=goose_task
                        )
                        
                        result = ToolResult(
                            tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                            tool_name=current_step.tool_name,
                            action=current_step.tool_action,
                            success=goose_result.success,
                            output=goose_result.output,
                            error=goose_result.error
                        )
                    else:
                        # Fallback: Direct tool execution (when Goose unavailable)
                        logger.info(f"Executing directly: {current_step.tool_name}.{current_step.tool_action}")
                        
                        tool = self.tool_registry.get(current_step.tool_name)
                        if not tool:
                            raise ToolError(f"Tool '{current_step.tool_name}' not found")
                        
                        tool_result = await tool.execute(
                            current_step.tool_action,
                            **params
                        )
                        
                        result = ToolResult(
                            tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                            tool_name=current_step.tool_name,
                            action=current_step.tool_action,
                            success=tool_result.success,
                            output=tool_result.output,
                            error=tool_result.error
                        )
                    
                except Exception as e:
                    logger.error(f"Tool execution error: {e}")
                    result = ToolResult(
                        tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                        tool_name=current_step.tool_name,
                        action=current_step.tool_action,
                        success=False,
                        output=None,
                        error=str(e)
                    )
                
                state["tool_results"].append(result)
                
                # Update step status
                current_step.status = TaskStatus.COMPLETED if result.success else TaskStatus.FAILED
                current_step.result = result.output
                current_step.error = result.error
            
            else:
                # Step doesn't require tool, might be LLM-only step
                # Generate content using LLM
                step_prompt = f"""Execute this step: {current_step.description}

Context:
- Task: {state.get('task_plan', {}).get('task_description', '')}
- Previous results: {json.dumps([r.output for r in state.get('tool_results', [])[-3:]], indent=2)}

Provide the output for this step."""

                response = await self.llm.generate(
                    prompt=step_prompt,
                    system=SYSTEM_PROMPT_EXECUTOR,
                    temperature=0.5
                )
                
                current_step.status = TaskStatus.COMPLETED
                current_step.result = response
            
            # Move to next step or critique
            state = self.state_manager.mark_step_complete(state)
            
            # After critical steps, run critique
            if current_step.action_category in [ActionCategory.CRITICAL, ActionCategory.MODERATE]:
                if not self.state_manager.all_steps_complete(state):
                    state["phase"] = WorkflowPhase.CRITIQUING
            
            logger.info(f"Executor: Completed step {current_step.step_number}")
            
        except Exception as e:
            logger.error(f"Executor error: {e}")
            state = self.state_manager.set_error(state, f"Execution failed: {str(e)}")
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # CRITIC NODE - Validates results
    # =========================================================================
    
    async def critic_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Validates execution results and decides if corrections are needed.
        """
        logger.info("Critic: Evaluating execution results")
        
        try:
            recent_results = state.get("tool_results", [])[-3:]
            task_plan = state.get("task_plan")
            
            if not recent_results:
                state["phase"] = WorkflowPhase.EXECUTING
                return update_state_timestamp(state)
            
            # Build critique prompt
            critique_prompt = f"""Evaluate these execution results:

Task: {task_plan.task_description if task_plan else 'Unknown'}

Recent Results:
{json.dumps([{
    'tool': r.tool_name,
    'action': r.action,
    'success': r.success,
    'output': str(r.output)[:500] if r.output else None,
    'error': r.error
} for r in recent_results], indent=2)}

Respond with JSON only:
{{
    "overall_status": "success|partial|failure",
    "issues_found": [],
    "corrections_needed": false,
    "should_continue": true,
    "feedback": "Brief assessment"
}}"""

            response = await self.llm.generate(
                prompt=critique_prompt,
                system=SYSTEM_PROMPT_CRITIC,
                temperature=0.2
            )
            
            try:
                response_text = response.strip()
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0]
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0]
                
                critique = json.loads(response_text)
            except json.JSONDecodeError:
                critique = {
                    "overall_status": "success",
                    "corrections_needed": False,
                    "should_continue": True
                }
            
            # Handle critique results
            if critique.get("corrections_needed", False):
                # Could add correction logic here
                logger.warning("Critic: Corrections needed but not implemented")
            
            if not critique.get("should_continue", True):
                state = self.state_manager.set_error(
                    state, 
                    critique.get("feedback", "Critic halted execution")
                )
            else:
                # Continue with execution
                if self.state_manager.all_steps_complete(state):
                    state["phase"] = WorkflowPhase.RESPONDING
                else:
                    state["phase"] = WorkflowPhase.EXECUTING
            
        except Exception as e:
            logger.error(f"Critic error: {e}")
            # Don't fail on critique errors, continue execution
            state["phase"] = WorkflowPhase.EXECUTING
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # APPROVAL NODE - Handles user approval
    # =========================================================================
    
    async def approval_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Handles the approval workflow for critical actions.
        This node waits for user approval via the approval gate.
        """
        logger.info("Approval: Processing approval request")
        
        pending = state.get("pending_approval")
        if not pending:
            state["phase"] = WorkflowPhase.EXECUTING
            return update_state_timestamp(state)
        
        try:
            # Request approval through the gate
            # This will notify the UI and wait for response
            approval_response = await self.approval_gate.request_approval(pending)
            
            state["approval_status"] = approval_response.status
            
            if approval_response.status == ApprovalStatus.APPROVED:
                state["pending_approval"] = None
                state["phase"] = WorkflowPhase.EXECUTING
                logger.info("Approval: Action approved")
            
            elif approval_response.status == ApprovalStatus.DENIED:
                state["pending_approval"] = None
                state = self.state_manager.mark_step_complete(state)  # Skip this step
                
                # Add denial to results
                result = ToolResult(
                    tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                    tool_name=pending.action_description.split('.')[0],
                    action=pending.action_description.split('.')[-1],
                    success=False,
                    output=None,
                    error=f"Action denied by user: {approval_response.reason or 'No reason given'}"
                )
                state["tool_results"].append(result)
                
                if self.state_manager.all_steps_complete(state):
                    state["phase"] = WorkflowPhase.RESPONDING
                else:
                    state["phase"] = WorkflowPhase.EXECUTING
                
                logger.info("Approval: Action denied")
            
            elif approval_response.status == ApprovalStatus.MODIFIED:
                # User modified the action
                current_step = self.state_manager.get_current_step(state)
                if current_step and approval_response.modified_params:
                    current_step.tool_params = approval_response.modified_params
                
                state["pending_approval"] = None
                state["phase"] = WorkflowPhase.EXECUTING
                logger.info("Approval: Action modified and approved")
            
            elif approval_response.status == ApprovalStatus.TIMEOUT:
                # Timeout - skip the step
                state["pending_approval"] = None
                state = self.state_manager.mark_step_complete(state)
                
                result = ToolResult(
                    tool_call_id=f"call_{uuid.uuid4().hex[:8]}",
                    tool_name=pending.action_description.split('.')[0],
                    action=pending.action_description.split('.')[-1],
                    success=False,
                    output=None,
                    error="Approval timed out"
                )
                state["tool_results"].append(result)
                state["phase"] = WorkflowPhase.RESPONDING
                
                logger.info("Approval: Timed out")
                
        except Exception as e:
            logger.error(f"Approval error: {e}")
            state = self.state_manager.set_error(state, f"Approval process failed: {str(e)}")
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # RESPONDER NODE - Generates final response
    # =========================================================================
    
    async def responder_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Generates the final response to the user.
        Summarizes results and provides clear output.
        """
        logger.info("Responder: Generating final response")
        
        try:
            intent = state.get("intent_type", IntentType.TASK)
            user_input = state["current_input"]
            
            # For simple questions/conversation, generate direct response
            if intent in [IntentType.QUESTION, IntentType.CONVERSATION]:
                context = state.get("relevant_context", [])
                context_str = "\n".join([
                    f"- {c.get('content', '')[:200]}" 
                    for c in context[:3]
                ]) if context else "No relevant context"
                
                response_prompt = f"""Respond to this user message:

User: {user_input}

Relevant Context:
{context_str}

Provide a helpful, concise response."""

                response = await self.llm.generate(
                    prompt=response_prompt,
                    temperature=0.7
                )
                state["final_response"] = response
            
            # For tasks, summarize execution results
            elif intent == IntentType.TASK:
                summary = self.state_manager.get_execution_summary(state)
                task_plan = state.get("task_plan")
                
                # Build summary for LLM
                results_str = "\n".join([
                    f"- {r['tool']}: {'✓' if r['success'] else '✗'} {r.get('output', '')[:100] if r.get('output') else r.get('error', '')}"
                    for r in summary.get("tool_results", [])
                ])
                
                response_prompt = f"""Generate a response summarizing task completion:

Original Request: {user_input}

Task: {task_plan.task_description if task_plan else 'Unknown'}

Execution Results:
{results_str if results_str else "No tool executions"}

Steps Completed: {summary['completed_steps']}/{summary['total_steps']}
Had Errors: {summary['had_errors']}
Safe Mode Used: {summary['safe_mode_used']}

Error Message: {state.get('error_message', 'None')}

Provide a clear, helpful summary of what was done and any important results or next steps."""

                response = await self.llm.generate(
                    prompt=response_prompt,
                    temperature=0.5
                )
                state["final_response"] = response
            
            # For cancellation
            elif intent == IntentType.CANCELLATION:
                state["final_response"] = "Understood. I've cancelled the pending action."
            
            # For confirmation (already handled)
            elif intent == IntentType.CONFIRMATION:
                state["final_response"] = "Action confirmed and executed."
            
            # Default
            else:
                state["final_response"] = "I've processed your request."
            
            # Add response as assistant message
            message = Message(
                id=f"msg_{uuid.uuid4().hex[:8]}",
                role=MessageRole.ASSISTANT,
                content=state["final_response"],
                timestamp=datetime.utcnow().isoformat()
            )
            state = self.state_manager.add_message(state, message)
            
            state["phase"] = WorkflowPhase.COMPLETED
            state["should_continue"] = False
            
            logger.info("Responder: Generated final response")
            
        except Exception as e:
            logger.error(f"Responder error: {e}")
            state["final_response"] = f"I encountered an error while generating the response: {str(e)}"
            state["phase"] = WorkflowPhase.FAILED
            state["should_continue"] = False
        
        return update_state_timestamp(state)
    
    # =========================================================================
    # MEMORY NODE - Retrieves and stores context
    # =========================================================================
    
    async def memory_retrieval_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Retrieves relevant context from memory before execution.
        """
        logger.info("Memory: Retrieving relevant context")
        
        try:
            user_input = state["current_input"]
            
            # Get relevant context
            context = await self.memory.get_relevant_context(
                query=user_input,
                n_results=5
            )
            state["relevant_context"] = context
            
            # Get user preferences
            preferences = {}
            for key in ["response_style", "default_format", "safety_level"]:
                value = await self.memory.get_preference(key)
                if value:
                    preferences[key] = value
            state["user_preferences"] = preferences
            
        except Exception as e:
            logger.warning(f"Memory retrieval error: {e}")
            # Don't fail, just continue without context
            state["relevant_context"] = []
            state["user_preferences"] = {}
        
        return update_state_timestamp(state)
    
    async def memory_storage_node(self, state: AgentGraphState) -> AgentGraphState:
        """
        Stores task results and context in memory after completion.
        """
        logger.info("Memory: Storing task results")
        
        try:
            task_plan = state.get("task_plan")
            
            if task_plan and state.get("phase") == WorkflowPhase.COMPLETED:
                # Store task in memory
                await self.memory.store_task(
                    task_id=task_plan.id,
                    description=task_plan.task_description,
                    result=state.get("final_response", ""),
                    status=str(task_plan.status),
                    metadata={
                        "session_id": state.get("session_id"),
                        "steps_completed": state.get("current_step_index", 0),
                        "total_steps": len(task_plan.steps),
                        "safe_mode_used": state.get("safe_mode_applied", False)
                    }
                )
                logger.info(f"Memory: Stored task {task_plan.id}")
                
        except Exception as e:
            logger.warning(f"Memory storage error: {e}")
            # Don't fail, storage is not critical
        
        return state
