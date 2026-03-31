"""
Test Suite - Brain Layer (LangGraph Workflow)
==============================================
Tests for the orchestration and workflow components.
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from pathlib import Path
import sys

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.models import (
    Message, MessageRole, TaskStatus, ActionCategory,
    ApprovalStatus, ApprovalRequest
)
from layers.brain.state import (
    AgentGraphState, WorkflowPhase, IntentType,
    StateManager, create_initial_state
)


class TestStateManagement:
    """Tests for state management."""
    
    def test_create_initial_state(self):
        """Test creating initial state with user message."""
        state = create_initial_state("Hello, can you help me?")
        
        assert state["phase"] == WorkflowPhase.ROUTING
        assert len(state["messages"]) == 1
        assert state["messages"][0].role == MessageRole.USER
        assert state["messages"][0].content == "Hello, can you help me?"
        assert state["intent"] is None
        assert state["current_step"] == 0
        assert state["error"] is None
    
    def test_create_initial_state_with_session(self):
        """Test creating initial state with session ID."""
        state = create_initial_state("Test message", session_id="test-123")
        
        assert state["session_id"] == "test-123"
    
    def test_state_manager_add_message(self):
        """Test adding messages via StateManager."""
        state = create_initial_state("Initial message")
        manager = StateManager(state)
        
        manager.add_message(MessageRole.ASSISTANT, "Hello! How can I help?")
        
        assert len(state["messages"]) == 2
        assert state["messages"][1].role == MessageRole.ASSISTANT
        assert state["messages"][1].content == "Hello! How can I help?"
    
    def test_state_manager_set_phase(self):
        """Test setting workflow phase."""
        state = create_initial_state("Test")
        manager = StateManager(state)
        
        manager.set_phase(WorkflowPhase.PLANNING)
        
        assert state["phase"] == WorkflowPhase.PLANNING
    
    def test_state_manager_set_error(self):
        """Test setting error state."""
        state = create_initial_state("Test")
        manager = StateManager(state)
        
        manager.set_error("Something went wrong")
        
        assert state["error"] == "Something went wrong"
        assert state["phase"] == WorkflowPhase.ERROR
    
    def test_state_manager_needs_approval(self):
        """Test checking if approval is needed."""
        state = create_initial_state("Test")
        manager = StateManager(state)
        
        # Initially no approval needed
        assert not manager.needs_approval()
        
        # Set pending approval
        state["pending_approval"] = ApprovalRequest(
            request_id="req-1",
            action_type="send_email",
            description="Send email to user@example.com",
            details={},
            category=ActionCategory.CRITICAL
        )
        
        assert manager.needs_approval()
    
    def test_state_manager_is_complete(self):
        """Test checking if workflow is complete."""
        state = create_initial_state("Test")
        manager = StateManager(state)
        
        # Not complete initially
        assert not manager.is_complete()
        
        # Complete when in COMPLETE phase
        state["phase"] = WorkflowPhase.COMPLETE
        assert manager.is_complete()
    
    def test_state_manager_should_continue(self):
        """Test checking if workflow should continue."""
        state = create_initial_state("Test")
        manager = StateManager(state)
        
        state["phase"] = WorkflowPhase.PLANNING
        assert manager.should_continue()
        
        state["phase"] = WorkflowPhase.COMPLETE
        assert not manager.should_continue()
        
        state["phase"] = WorkflowPhase.ERROR
        assert not manager.should_continue()


class TestWorkflowPhase:
    """Tests for WorkflowPhase enum."""
    
    def test_all_phases_defined(self):
        """Test all required phases are defined."""
        phases = [
            WorkflowPhase.ROUTING,
            WorkflowPhase.PLANNING,
            WorkflowPhase.EXECUTING,
            WorkflowPhase.CRITIQUING,
            WorkflowPhase.RESPONDING,
            WorkflowPhase.WAITING_APPROVAL,
            WorkflowPhase.COMPLETE,
            WorkflowPhase.ERROR,
        ]
        
        for phase in phases:
            assert phase is not None


class TestIntentType:
    """Tests for IntentType enum."""
    
    def test_all_intents_defined(self):
        """Test all required intents are defined."""
        intents = [
            IntentType.CHAT,
            IntentType.TASK,
            IntentType.QUERY,
            IntentType.CLARIFICATION,
        ]
        
        for intent in intents:
            assert intent is not None


class TestWorkflowNodes:
    """Tests for workflow node functions."""
    
    @pytest.fixture
    def mock_ollama(self):
        """Create mock Ollama client."""
        mock = AsyncMock()
        mock.generate.return_value = '{"intent": "TASK", "confidence": 0.9}'
        mock.chat.return_value = "I'll help you with that."
        return mock
    
    @pytest.fixture
    def mock_memory(self):
        """Create mock memory."""
        mock = Mock()
        mock.query.return_value = []
        return mock
    
    @pytest.fixture
    def mock_registry(self):
        """Create mock tool registry."""
        mock = Mock()
        mock.get_tool_definitions.return_value = []
        return mock
    
    @pytest.fixture
    def mock_gate(self):
        """Create mock approval gate."""
        mock = Mock()
        mock.classifier = Mock()
        mock.classifier.classify.return_value = ActionCategory.SAFE
        return mock
    
    @pytest.mark.asyncio
    async def test_router_node_chat_intent(self, mock_ollama, mock_memory, mock_registry, mock_gate):
        """Test router node classifies chat intent."""
        from layers.brain.nodes import WorkflowNodes
        
        mock_ollama.generate.return_value = '{"intent": "CHAT", "confidence": 0.95}'
        
        nodes = WorkflowNodes(
            ollama=mock_ollama,
            memory=mock_memory,
            tool_registry=mock_registry,
            approval_gate=mock_gate
        )
        
        state = create_initial_state("Hello, how are you?")
        result = await nodes.router_node(state)
        
        assert result["intent"] == IntentType.CHAT
        assert result["phase"] == WorkflowPhase.RESPONDING
    
    @pytest.mark.asyncio
    async def test_router_node_task_intent(self, mock_ollama, mock_memory, mock_registry, mock_gate):
        """Test router node classifies task intent."""
        from layers.brain.nodes import WorkflowNodes
        
        mock_ollama.generate.return_value = '{"intent": "TASK", "confidence": 0.9}'
        
        nodes = WorkflowNodes(
            ollama=mock_ollama,
            memory=mock_memory,
            tool_registry=mock_registry,
            approval_gate=mock_gate
        )
        
        state = create_initial_state("Create a new document")
        result = await nodes.router_node(state)
        
        assert result["intent"] == IntentType.TASK
        assert result["phase"] == WorkflowPhase.PLANNING
    
    @pytest.mark.asyncio
    async def test_planner_node_creates_plan(self, mock_ollama, mock_memory, mock_registry, mock_gate):
        """Test planner node creates execution plan."""
        from layers.brain.nodes import WorkflowNodes
        
        plan_response = '''
        {
            "goal": "Create a document",
            "steps": [
                {"id": 1, "action": "Create file", "tool": "filesystem", "critical": false}
            ]
        }
        '''
        mock_ollama.generate.return_value = plan_response
        
        nodes = WorkflowNodes(
            ollama=mock_ollama,
            memory=mock_memory,
            tool_registry=mock_registry,
            approval_gate=mock_gate
        )
        
        state = create_initial_state("Create a document")
        state["intent"] = IntentType.TASK
        state["phase"] = WorkflowPhase.PLANNING
        
        result = await nodes.planner_node(state)
        
        assert result["plan"] is not None
        assert result["phase"] == WorkflowPhase.EXECUTING
    
    @pytest.mark.asyncio
    async def test_responder_node_generates_response(self, mock_ollama, mock_memory, mock_registry, mock_gate):
        """Test responder node generates final response."""
        from layers.brain.nodes import WorkflowNodes
        
        mock_ollama.chat.return_value = "Here's your response!"
        
        nodes = WorkflowNodes(
            ollama=mock_ollama,
            memory=mock_memory,
            tool_registry=mock_registry,
            approval_gate=mock_gate
        )
        
        state = create_initial_state("Hello")
        state["intent"] = IntentType.CHAT
        state["phase"] = WorkflowPhase.RESPONDING
        
        result = await nodes.responder_node(state)
        
        assert result["response"] == "Here's your response!"
        assert result["phase"] == WorkflowPhase.COMPLETE


class TestCoworkerGraph:
    """Tests for the main workflow graph."""
    
    @pytest.fixture
    def mock_components(self):
        """Create all mock components."""
        return {
            "ollama": AsyncMock(),
            "memory": Mock(),
            "registry": Mock(),
            "gate": Mock(),
        }
    
    @pytest.mark.asyncio
    async def test_graph_creation(self, mock_components):
        """Test graph can be created."""
        from layers.brain.graph import create_coworker_graph
        
        mock_components["ollama"].generate.return_value = '{"intent": "CHAT"}'
        mock_components["ollama"].chat.return_value = "Hello!"
        mock_components["registry"].get_tool_definitions.return_value = []
        mock_components["gate"].classifier = Mock()
        mock_components["gate"].classifier.classify.return_value = ActionCategory.SAFE
        
        graph = create_coworker_graph(
            ollama=mock_components["ollama"],
            memory=mock_components["memory"],
            tool_registry=mock_components["registry"],
            approval_gate=mock_components["gate"]
        )
        
        assert graph is not None
    
    @pytest.mark.asyncio
    async def test_simple_chat_flow(self, mock_components):
        """Test simple chat message flow."""
        from layers.brain.graph import CoworkerGraph
        
        mock_components["ollama"].generate.return_value = '{"intent": "CHAT", "confidence": 0.95}'
        mock_components["ollama"].chat.return_value = "Hello! How can I help?"
        mock_components["registry"].get_tool_definitions.return_value = []
        mock_components["gate"].classifier = Mock()
        mock_components["gate"].classifier.classify.return_value = ActionCategory.SAFE
        
        graph = CoworkerGraph(
            ollama=mock_components["ollama"],
            memory=mock_components["memory"],
            tool_registry=mock_components["registry"],
            approval_gate=mock_components["gate"]
        )
        
        result = await graph.run("Hello!")
        
        assert result is not None
        assert "response" in result or "messages" in result


class TestConditionalRouting:
    """Tests for conditional routing logic."""
    
    def test_route_after_router_chat(self):
        """Test routing after router for chat intent."""
        from layers.brain.graph import route_after_router
        
        state = create_initial_state("Hello")
        state["intent"] = IntentType.CHAT
        
        next_node = route_after_router(state)
        
        assert next_node == "responder"
    
    def test_route_after_router_task(self):
        """Test routing after router for task intent."""
        from layers.brain.graph import route_after_router
        
        state = create_initial_state("Create file")
        state["intent"] = IntentType.TASK
        
        next_node = route_after_router(state)
        
        assert next_node == "planner"
    
    def test_route_after_executor_needs_approval(self):
        """Test routing when approval is needed."""
        from layers.brain.graph import route_after_executor
        
        state = create_initial_state("Send email")
        state["pending_approval"] = ApprovalRequest(
            request_id="req-1",
            action_type="send_email",
            description="Send email",
            details={},
            category=ActionCategory.CRITICAL
        )
        
        next_node = route_after_executor(state)
        
        assert next_node == "approval"
    
    def test_route_after_critic_proceed(self):
        """Test routing after critic when proceeding."""
        from layers.brain.graph import route_after_critic
        
        state = create_initial_state("Task")
        state["critic_result"] = {"proceed": True}
        state["current_step"] = 0
        state["plan"] = Mock()
        state["plan"].steps = [Mock()]
        
        next_node = route_after_critic(state)
        
        assert next_node == "responder"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
