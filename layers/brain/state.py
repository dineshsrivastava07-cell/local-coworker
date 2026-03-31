"""
Brain Layer - State Management
Defines the state schema for the LangGraph workflow.
"""
from typing import TypedDict, Annotated, Optional, Any
from operator import add
from enum import Enum
from datetime import datetime

from core.models import (
    Message, TaskPlan, TaskStep, ToolCall, ToolResult,
    ApprovalRequest, ApprovalStatus, TaskStatus, ActionCategory
)


class WorkflowPhase(str, Enum):
    """Current phase of the workflow."""
    ROUTING = "routing"
    PLANNING = "planning"
    EXECUTING = "executing"
    APPROVING = "approving"
    CRITIQUING = "critiquing"
    RESPONDING = "responding"
    COMPLETED = "completed"
    FAILED = "failed"


class IntentType(str, Enum):
    """Types of user intent."""
    TASK = "task"  # Requires planning and execution
    QUESTION = "question"  # Direct answer needed
    CONVERSATION = "conversation"  # Casual chat
    CLARIFICATION = "clarification"  # User needs more info
    CONFIRMATION = "confirmation"  # User confirming action
    CANCELLATION = "cancellation"  # User canceling action


def merge_messages(left: list[Message], right: list[Message]) -> list[Message]:
    """Merge message lists, avoiding duplicates by id."""
    existing_ids = {m.id for m in left}
    result = list(left)
    for msg in right:
        if msg.id not in existing_ids:
            result.append(msg)
            existing_ids.add(msg.id)
    return result


def merge_tool_results(left: list[ToolResult], right: list[ToolResult]) -> list[ToolResult]:
    """Merge tool result lists."""
    existing_ids = {r.tool_call_id for r in left}
    result = list(left)
    for tr in right:
        if tr.tool_call_id not in existing_ids:
            result.append(tr)
            existing_ids.add(tr.tool_call_id)
    return result


class AgentGraphState(TypedDict, total=False):
    """
    State schema for the LangGraph workflow.
    This is passed between nodes and accumulates information.
    """
    # Core conversation state
    messages: Annotated[list[Message], merge_messages]
    current_input: str
    session_id: str
    
    # Intent and routing
    intent_type: IntentType
    requires_tools: bool
    complexity_score: float  # 0-1, determines planning depth
    
    # Planning state
    task_plan: Optional[TaskPlan]
    current_step_index: int
    
    # Execution state
    current_tool_call: Optional[ToolCall]
    tool_results: Annotated[list[ToolResult], merge_tool_results]
    pending_approval: Optional[ApprovalRequest]
    
    # Safety state
    action_category: ActionCategory
    requires_approval: bool
    approval_status: ApprovalStatus
    safe_mode_applied: bool
    
    # Workflow control
    phase: WorkflowPhase
    iteration_count: int
    max_iterations: int
    should_continue: bool
    
    # Memory context
    relevant_context: list[dict[str, Any]]
    user_preferences: dict[str, Any]
    
    # Output state
    final_response: str
    error_message: Optional[str]
    
    # Metadata
    started_at: str
    updated_at: str


def create_initial_state(
    user_input: str,
    session_id: str,
    context: list[dict[str, Any]] | None = None,
    preferences: dict[str, Any] | None = None
) -> AgentGraphState:
    """
    Create the initial state for a new workflow run.
    
    Args:
        user_input: The user's message
        session_id: Current session identifier
        context: Retrieved context from memory
        preferences: User preferences from memory
        
    Returns:
        Initial AgentGraphState
    """
    now = datetime.utcnow().isoformat()
    
    return AgentGraphState(
        # Core
        messages=[],
        current_input=user_input,
        session_id=session_id,
        
        # Intent (will be set by router)
        intent_type=IntentType.TASK,
        requires_tools=False,
        complexity_score=0.5,
        
        # Planning
        task_plan=None,
        current_step_index=0,
        
        # Execution
        current_tool_call=None,
        tool_results=[],
        pending_approval=None,
        
        # Safety
        action_category=ActionCategory.SAFE,
        requires_approval=False,
        approval_status=ApprovalStatus.NOT_REQUIRED,
        safe_mode_applied=False,
        
        # Control
        phase=WorkflowPhase.ROUTING,
        iteration_count=0,
        max_iterations=10,
        should_continue=True,
        
        # Memory
        relevant_context=context or [],
        user_preferences=preferences or {},
        
        # Output
        final_response="",
        error_message=None,
        
        # Metadata
        started_at=now,
        updated_at=now
    )


def update_state_timestamp(state: AgentGraphState) -> AgentGraphState:
    """Update the state's updated_at timestamp."""
    state["updated_at"] = datetime.utcnow().isoformat()
    return state


class StateManager:
    """
    Manages state transitions and validations.
    Provides helper methods for common state operations.
    """
    
    @staticmethod
    def transition_phase(
        state: AgentGraphState, 
        new_phase: WorkflowPhase
    ) -> AgentGraphState:
        """Transition to a new workflow phase."""
        state["phase"] = new_phase
        state["updated_at"] = datetime.utcnow().isoformat()
        return state
    
    @staticmethod
    def increment_iteration(state: AgentGraphState) -> AgentGraphState:
        """Increment iteration count and check limits."""
        state["iteration_count"] = state.get("iteration_count", 0) + 1
        if state["iteration_count"] >= state.get("max_iterations", 10):
            state["should_continue"] = False
            state["error_message"] = "Maximum iterations reached"
        return state
    
    @staticmethod
    def add_message(state: AgentGraphState, message: Message) -> AgentGraphState:
        """Add a message to the conversation."""
        messages = state.get("messages", [])
        messages.append(message)
        state["messages"] = messages
        return state
    
    @staticmethod
    def set_error(state: AgentGraphState, error: str) -> AgentGraphState:
        """Set an error and transition to failed phase."""
        state["error_message"] = error
        state["phase"] = WorkflowPhase.FAILED
        state["should_continue"] = False
        return state
    
    @staticmethod
    def mark_step_complete(state: AgentGraphState) -> AgentGraphState:
        """Mark current step as complete and move to next."""
        state["current_step_index"] = state.get("current_step_index", 0) + 1
        
        # Check if all steps are done
        task_plan = state.get("task_plan")
        if task_plan and state["current_step_index"] >= len(task_plan.steps):
            state["phase"] = WorkflowPhase.RESPONDING
        
        return state
    
    @staticmethod
    def needs_approval(state: AgentGraphState) -> bool:
        """Check if current action needs approval."""
        category = state.get("action_category", ActionCategory.SAFE)
        return category in [ActionCategory.CRITICAL, ActionCategory.MODERATE]
    
    @staticmethod
    def can_continue(state: AgentGraphState) -> bool:
        """Check if workflow can continue."""
        if not state.get("should_continue", True):
            return False
        if state.get("error_message"):
            return False
        if state.get("iteration_count", 0) >= state.get("max_iterations", 10):
            return False
        return True
    
    @staticmethod
    def get_current_step(state: AgentGraphState) -> Optional[TaskStep]:
        """Get the current step to execute."""
        task_plan = state.get("task_plan")
        if not task_plan:
            return None
        
        idx = state.get("current_step_index", 0)
        if idx < len(task_plan.steps):
            return task_plan.steps[idx]
        return None
    
    @staticmethod
    def all_steps_complete(state: AgentGraphState) -> bool:
        """Check if all planned steps are complete."""
        task_plan = state.get("task_plan")
        if not task_plan:
            return True
        
        idx = state.get("current_step_index", 0)
        return idx >= len(task_plan.steps)
    
    @staticmethod
    def get_execution_summary(state: AgentGraphState) -> dict[str, Any]:
        """Get a summary of the execution for response generation."""
        return {
            "total_steps": len(state.get("task_plan", {}).get("steps", [])) if state.get("task_plan") else 0,
            "completed_steps": state.get("current_step_index", 0),
            "tool_results": [
                {
                    "tool": r.tool_name,
                    "success": r.success,
                    "output": r.output[:200] if r.output else None
                }
                for r in state.get("tool_results", [])
            ],
            "had_errors": bool(state.get("error_message")),
            "required_approvals": state.get("requires_approval", False),
            "safe_mode_used": state.get("safe_mode_applied", False)
        }
