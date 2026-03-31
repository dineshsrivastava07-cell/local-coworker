"""
Brain Layer - LangGraph Workflow
The main orchestration graph that coordinates all nodes.
"""
import logging
from typing import Callable, Any, Optional
from functools import partial

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from core.config import Settings
from core.exceptions import WorkflowError

from layers.brain.state import (
    AgentGraphState, WorkflowPhase, IntentType, 
    create_initial_state, StateManager
)
from layers.brain.nodes import WorkflowNodes
from layers.intelligence.ollama import OllamaClient
from layers.memory.chroma import ChromaMemory
from safety.classifier import ActionClassifier
from safety.gate import ApprovalGate, SafeDefaultsEnforcer

logger = logging.getLogger(__name__)


class CoworkerGraph:
    """
    The main LangGraph workflow for the Local Coworker system.
    Orchestrates routing, planning, execution, and response generation.
    """
    
    def __init__(
        self,
        settings: Settings,
        llm_client: OllamaClient,
        memory: ChromaMemory,
        approval_callback: Optional[Callable] = None
    ):
        """
        Initialize the workflow graph.
        
        Args:
            settings: Application settings
            llm_client: Ollama client for LLM operations
            memory: ChromaDB memory instance
            approval_callback: Callback to notify UI of approval requests
        """
        self.settings = settings
        self.llm = llm_client
        self.memory = memory
        
        # Initialize safety components
        self.classifier = ActionClassifier(settings.safety)
        self.approval_gate = ApprovalGate(
            classifier=self.classifier
        )
        self.safe_defaults = SafeDefaultsEnforcer()
        
        # Initialize workflow nodes
        self.nodes = WorkflowNodes(
            llm_client=self.llm,
            memory=self.memory,
            classifier=self.classifier,
            approval_gate=self.approval_gate,
            safe_defaults=self.safe_defaults
        )
        
        # Build the graph
        self.graph = self._build_graph()
        
        # Memory saver for conversation history
        self.checkpointer = MemorySaver()
        
        # Compile the graph
        self.compiled = self.graph.compile(checkpointer=self.checkpointer)
        
        logger.info("CoworkerGraph initialized")
    
    def _build_graph(self) -> StateGraph:
        """
        Build the LangGraph workflow.
        
        The workflow follows this pattern:
        1. Memory Retrieval -> Get context
        2. Router -> Determine intent and routing
        3. Planner (if task) -> Create execution plan
        4. Executor -> Execute steps
        5. Approval (if needed) -> Wait for user approval
        6. Critic (after critical steps) -> Validate results
        7. Responder -> Generate final response
        8. Memory Storage -> Store results
        """
        # Create the graph with our state schema
        graph = StateGraph(AgentGraphState)
        
        # Add all nodes
        graph.add_node("memory_retrieval", self.nodes.memory_retrieval_node)
        graph.add_node("router", self.nodes.router_node)
        graph.add_node("planner", self.nodes.planner_node)
        graph.add_node("executor", self.nodes.executor_node)
        graph.add_node("approval", self.nodes.approval_node)
        graph.add_node("critic", self.nodes.critic_node)
        graph.add_node("responder", self.nodes.responder_node)
        graph.add_node("memory_storage", self.nodes.memory_storage_node)
        
        # Set entry point
        graph.set_entry_point("memory_retrieval")
        
        # Add edges
        # Memory retrieval always goes to router
        graph.add_edge("memory_retrieval", "router")
        
        # Router conditional edges
        graph.add_conditional_edges(
            "router",
            self._route_after_router,
            {
                "planner": "planner",
                "responder": "responder",
                "executor": "executor",
                "end": END
            }
        )
        
        # Planner always goes to executor
        graph.add_edge("planner", "executor")
        
        # Executor conditional edges
        graph.add_conditional_edges(
            "executor",
            self._route_after_executor,
            {
                "approval": "approval",
                "critic": "critic",
                "responder": "responder",
                "executor": "executor",
                "end": END
            }
        )
        
        # Approval conditional edges
        graph.add_conditional_edges(
            "approval",
            self._route_after_approval,
            {
                "executor": "executor",
                "responder": "responder",
                "end": END
            }
        )
        
        # Critic conditional edges
        graph.add_conditional_edges(
            "critic",
            self._route_after_critic,
            {
                "executor": "executor",
                "responder": "responder",
                "end": END
            }
        )
        
        # Responder goes to memory storage
        graph.add_edge("responder", "memory_storage")
        
        # Memory storage ends the workflow
        graph.add_edge("memory_storage", END)
        
        return graph
    
    # =========================================================================
    # Routing Functions
    # =========================================================================
    
    def _route_after_router(self, state: AgentGraphState) -> str:
        """Determine next node after routing."""
        phase = state.get("phase", WorkflowPhase.ROUTING)
        
        if state.get("error_message"):
            return "end"
        
        if phase == WorkflowPhase.PLANNING:
            return "planner"
        elif phase == WorkflowPhase.EXECUTING:
            return "executor"
        elif phase == WorkflowPhase.RESPONDING:
            return "responder"
        else:
            return "responder"
    
    def _route_after_executor(self, state: AgentGraphState) -> str:
        """Determine next node after execution."""
        phase = state.get("phase", WorkflowPhase.EXECUTING)
        
        if state.get("error_message"):
            return "responder"
        
        if not StateManager.can_continue(state):
            return "responder"
        
        if phase == WorkflowPhase.APPROVING:
            return "approval"
        elif phase == WorkflowPhase.CRITIQUING:
            return "critic"
        elif phase == WorkflowPhase.RESPONDING:
            return "responder"
        elif phase == WorkflowPhase.EXECUTING:
            # Continue execution
            return "executor"
        else:
            return "responder"
    
    def _route_after_approval(self, state: AgentGraphState) -> str:
        """Determine next node after approval."""
        phase = state.get("phase", WorkflowPhase.APPROVING)
        
        if state.get("error_message"):
            return "responder"
        
        if phase == WorkflowPhase.EXECUTING:
            return "executor"
        elif phase == WorkflowPhase.RESPONDING:
            return "responder"
        else:
            return "responder"
    
    def _route_after_critic(self, state: AgentGraphState) -> str:
        """Determine next node after critique."""
        phase = state.get("phase", WorkflowPhase.CRITIQUING)
        
        if state.get("error_message"):
            return "responder"
        
        if phase == WorkflowPhase.EXECUTING:
            return "executor"
        elif phase == WorkflowPhase.RESPONDING:
            return "responder"
        else:
            return "responder"
    
    # =========================================================================
    # Public Interface
    # =========================================================================
    
    async def run(
        self,
        user_input: str,
        session_id: str,
        thread_id: Optional[str] = None
    ) -> AgentGraphState:
        """
        Run the workflow for a user input.
        
        Args:
            user_input: The user's message
            session_id: Current session identifier
            thread_id: Optional thread ID for conversation continuity
            
        Returns:
            Final AgentGraphState with results
        """
        logger.info(f"Starting workflow for input: {user_input[:50]}...")
        
        # Create initial state
        initial_state = create_initial_state(
            user_input=user_input,
            session_id=session_id
        )
        
        # Configure run
        config = {
            "configurable": {
                "thread_id": thread_id or session_id
            }
        }
        
        try:
            # Run the graph
            final_state = await self.compiled.ainvoke(initial_state, config)
            logger.info(f"Workflow completed: {final_state.get('phase')}")
            return final_state
            
        except Exception as e:
            logger.error(f"Workflow error: {e}")
            raise WorkflowError(f"Workflow execution failed: {str(e)}")
    
    async def stream(
        self,
        user_input: str,
        session_id: str,
        thread_id: Optional[str] = None
    ):
        """
        Stream the workflow execution, yielding state updates.
        
        Args:
            user_input: The user's message
            session_id: Current session identifier
            thread_id: Optional thread ID for conversation continuity
            
        Yields:
            Tuple of (node_name, state) for each step
        """
        logger.info(f"Starting streaming workflow for input: {user_input[:50]}...")
        
        initial_state = create_initial_state(
            user_input=user_input,
            session_id=session_id
        )
        
        config = {
            "configurable": {
                "thread_id": thread_id or session_id
            }
        }
        
        try:
            async for event in self.compiled.astream(initial_state, config):
                for node_name, state in event.items():
                    logger.debug(f"Stream: {node_name} -> {state.get('phase')}")
                    yield node_name, state
                    
        except Exception as e:
            logger.error(f"Stream error: {e}")
            raise WorkflowError(f"Streaming execution failed: {str(e)}")
    
    def submit_approval(
        self,
        approval_id: str,
        approved: bool,
        reason: Optional[str] = None,
        modified_params: Optional[dict] = None
    ):
        """
        Submit an approval decision for a pending action.
        
        Args:
            approval_id: ID of the approval request
            approved: Whether the action is approved
            reason: Optional reason for the decision
            modified_params: Optional modified parameters
        """
        self.approval_gate.submit_approval(
            approval_id=approval_id,
            approved=approved,
            reason=reason,
            modified_params=modified_params
        )
    
    def get_pending_approvals(self) -> list[dict]:
        """Get all pending approval requests."""
        return self.approval_gate.get_pending_requests()
    
    def cancel_pending_approvals(self):
        """Cancel all pending approval requests."""
        self.approval_gate.cancel_all()


def create_coworker_graph(
    settings: Optional[Settings] = None,
    approval_callback: Optional[Callable] = None
) -> CoworkerGraph:
    """
    Factory function to create a fully initialized CoworkerGraph.
    
    Args:
        settings: Optional settings (uses defaults if not provided)
        approval_callback: Optional callback for approval notifications
        
    Returns:
        Initialized CoworkerGraph
    """
    if settings is None:
        settings = Settings()
    
    # Initialize LLM client
    llm_client = OllamaClient(settings.ollama)
    
    # Initialize memory
    memory = ChromaMemory(settings.chroma)
    
    # Create and return the graph
    return CoworkerGraph(
        settings=settings,
        llm_client=llm_client,
        memory=memory,
        approval_callback=approval_callback
    )
