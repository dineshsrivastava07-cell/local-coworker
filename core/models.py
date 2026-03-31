"""
Local Coworker - Core Data Models
Pydantic models for the entire system
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List, Union
from pydantic import BaseModel, Field
import uuid


# ============================================================================
# Enums
# ============================================================================

class ActionCategory(str, Enum):
    """Action safety categories"""
    SAFE = "safe"
    MODERATE = "moderate"
    CRITICAL = "critical"
    BLOCKED = "blocked"


class ApprovalStatus(str, Enum):
    """Approval gate status"""
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"
    TIMEOUT = "timeout"


class TaskStatus(str, Enum):
    """Task execution status"""
    PENDING = "pending"
    PLANNING = "planning"
    EXECUTING = "executing"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class MessageRole(str, Enum):
    """Chat message roles"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ToolType(str, Enum):
    """Available tool types"""
    FILESYSTEM = "filesystem"
    BROWSER = "browser"
    EMAIL = "email"
    SEARCH = "search"
    DOCUMENT = "document"
    SHELL = "shell"
    CALENDAR = "calendar"
    MEMORY = "memory"


# ============================================================================
# Core Models
# ============================================================================

class Message(BaseModel):
    """Chat message model"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None


class Conversation(BaseModel):
    """Conversation container"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    messages: List[Message] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def add_message(self, role: MessageRole, content: str, **kwargs) -> Message:
        msg = Message(role=role, content=content, **kwargs)
        self.messages.append(msg)
        self.updated_at = datetime.utcnow()
        return msg


# ============================================================================
# Task Models
# ============================================================================

class TaskStep(BaseModel):
    """Individual step in a task plan"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    description: str
    tool: Optional[ToolType] = None
    tool_input: Dict[str, Any] = Field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Any] = None
    error: Optional[str] = None
    requires_approval: bool = False
    approval_status: Optional[ApprovalStatus] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class TaskPlan(BaseModel):
    """Complete task execution plan"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    original_request: str
    intent: str
    steps: List[TaskStep] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    final_result: Optional[str] = None
    
    @property
    def pending_approvals(self) -> List[TaskStep]:
        return [s for s in self.steps if s.approval_status == ApprovalStatus.PENDING]
    
    @property
    def current_step(self) -> Optional[TaskStep]:
        for step in self.steps:
            if step.status == TaskStatus.PENDING:
                return step
        return None


# ============================================================================
# Tool Models
# ============================================================================

class ToolCall(BaseModel):
    """Tool invocation request"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tool_type: ToolType
    tool_name: str
    arguments: Dict[str, Any]
    category: ActionCategory = ActionCategory.SAFE
    requires_approval: bool = False
    description: str = ""  # Human-readable description


class ToolResult(BaseModel):
    """Tool execution result"""
    call_id: str = ""
    success: bool
    output: Any = None
    error: Optional[str] = None
    execution_time: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# Approval Models
# ============================================================================

class ApprovalRequest(BaseModel):
    """Request for user approval"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str
    step_id: str
    action_description: str
    tool_call: ToolCall
    context: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    status: ApprovalStatus = ApprovalStatus.PENDING


class ApprovalResponse(BaseModel):
    """User's response to approval request"""
    request_id: str
    status: ApprovalStatus
    edited_arguments: Optional[Dict[str, Any]] = None
    user_message: Optional[str] = None
    responded_at: datetime = Field(default_factory=datetime.utcnow)


# ============================================================================
# Memory Models
# ============================================================================

class MemoryDocument(BaseModel):
    """Document stored in vector memory"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    collection: str
    embedding: Optional[List[float]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class MemoryQuery(BaseModel):
    """Query against vector memory"""
    query: str
    collection: str
    n_results: int = 5
    where: Optional[Dict[str, Any]] = None
    include_embeddings: bool = False


class MemoryResult(BaseModel):
    """Result from memory query"""
    documents: List[MemoryDocument]
    distances: Optional[List[float]] = None
    total_results: int


# ============================================================================
# Context Models
# ============================================================================

class SystemContext(BaseModel):
    """Current system context"""
    current_task: Optional[str] = None
    active_application: Optional[str] = None
    last_action: Optional[str] = None
    working_directory: str = Field(default_factory=lambda: str(Path.home()))
    open_files: List[str] = Field(default_factory=list)
    browser_tabs: List[Dict[str, str]] = Field(default_factory=list)
    clipboard_content: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class UserPreferences(BaseModel):
    """User preferences stored in memory"""
    default_browser: str = "chromium"
    email_signature: Optional[str] = None
    preferred_file_format: str = "markdown"
    timezone: str = "Asia/Kolkata"
    language: str = "en"
    custom_shortcuts: Dict[str, str] = Field(default_factory=dict)


# ============================================================================
# LangGraph State Models
# ============================================================================

class AgentState(BaseModel):
    """State for LangGraph workflow"""
    # Input
    user_input: str
    conversation: Conversation
    
    # Planning
    intent: Optional[str] = None
    plan: Optional[TaskPlan] = None
    
    # Context
    system_context: SystemContext = Field(default_factory=SystemContext)
    memory_context: List[MemoryDocument] = Field(default_factory=list)
    
    # Execution
    current_step_index: int = 0
    tool_calls: List[ToolCall] = Field(default_factory=list)
    tool_results: List[ToolResult] = Field(default_factory=list)
    
    # Approval
    pending_approval: Optional[ApprovalRequest] = None
    
    # Output
    response: Optional[str] = None
    status: TaskStatus = TaskStatus.PENDING
    error: Optional[str] = None
    
    class Config:
        arbitrary_types_allowed = True


# ============================================================================
# API Models
# ============================================================================

class ChatRequest(BaseModel):
    """API request for chat"""
    message: str
    conversation_id: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    """API response for chat"""
    message: str
    conversation_id: str
    status: TaskStatus
    plan: Optional[TaskPlan] = None
    approval_request: Optional[ApprovalRequest] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class StreamChunk(BaseModel):
    """Streaming response chunk"""
    type: str  # "text", "status", "approval", "tool", "error"
    content: Any
    metadata: Dict[str, Any] = Field(default_factory=dict)


# Import Path for SystemContext
from pathlib import Path
