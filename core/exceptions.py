"""
Local Coworker - Custom Exceptions
All custom exceptions for the system
"""


class LocalCoworkerError(Exception):
    """Base exception for Local Coworker"""
    def __init__(self, message: str, details: dict = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


# ============================================================================
# LLM Exceptions
# ============================================================================

class LLMError(LocalCoworkerError):
    """Base exception for LLM-related errors"""
    pass


class LLMConnectionError(LLMError):
    """Failed to connect to LLM service"""
    pass


class LLMTimeoutError(LLMError):
    """LLM request timed out"""
    pass


class LLMResponseError(LLMError):
    """Invalid or unexpected LLM response"""
    pass


class ModelNotFoundError(LLMError):
    """Requested model not available"""
    pass


# ============================================================================
# Memory Exceptions
# ============================================================================

class MemoryError(LocalCoworkerError):
    """Base exception for memory-related errors"""
    pass


class CollectionNotFoundError(MemoryError):
    """ChromaDB collection not found"""
    pass


class EmbeddingError(MemoryError):
    """Failed to generate embeddings"""
    pass


class MemoryQueryError(MemoryError):
    """Failed to query memory"""
    pass


# ============================================================================
# Tool Exceptions
# ============================================================================

class ToolError(LocalCoworkerError):
    """Base exception for tool-related errors"""
    pass


class ToolNotFoundError(ToolError):
    """Requested tool not found"""
    pass


class ToolExecutionError(ToolError):
    """Tool execution failed"""
    pass


class ToolTimeoutError(ToolError):
    """Tool execution timed out"""
    pass


class InvalidToolArgumentsError(ToolError):
    """Invalid arguments passed to tool"""
    pass


# ============================================================================
# Safety Exceptions
# ============================================================================

class SafetyError(LocalCoworkerError):
    """Base exception for safety-related errors"""
    pass


class ActionBlockedError(SafetyError):
    """Action blocked by safety controls"""
    pass


class ApprovalRequiredError(SafetyError):
    """Action requires user approval"""
    def __init__(self, message: str, approval_request: dict = None):
        super().__init__(message, {"approval_request": approval_request})
        self.approval_request = approval_request


class ApprovalDeniedError(SafetyError):
    """User denied the action"""
    pass


class ApprovalTimeoutError(SafetyError):
    """Approval request timed out"""
    pass


class DomainBlockedError(SafetyError):
    """Domain is blocked"""
    pass


# ============================================================================
# Execution Exceptions
# ============================================================================

class ExecutionError(LocalCoworkerError):
    """Base exception for execution-related errors"""
    pass


class DesktopAutomationError(ExecutionError):
    """Desktop automation failed"""
    pass


class BrowserAutomationError(ExecutionError):
    """Browser automation failed"""
    pass


class FileOperationError(ExecutionError):
    """File operation failed"""
    pass


class ProcessError(ExecutionError):
    """External process failed"""
    pass


# ============================================================================
# Workflow Exceptions
# ============================================================================

class WorkflowError(LocalCoworkerError):
    """Base exception for workflow-related errors"""
    pass


class PlanningError(WorkflowError):
    """Failed to create execution plan"""
    pass


class StepExecutionError(WorkflowError):
    """Failed to execute a workflow step"""
    pass


class StateError(WorkflowError):
    """Invalid workflow state"""
    pass


class CycleDetectedError(WorkflowError):
    """Workflow cycle detected"""
    pass


# ============================================================================
# API Exceptions
# ============================================================================

class APIError(LocalCoworkerError):
    """Base exception for API-related errors"""
    pass


class ValidationError(APIError):
    """Request validation failed"""
    pass


class AuthenticationError(APIError):
    """Authentication failed (not used in v1 but reserved)"""
    pass


class RateLimitError(APIError):
    """Rate limit exceeded"""
    pass


class WebSocketError(APIError):
    """WebSocket connection error"""
    pass


# ============================================================================
# Configuration Exceptions
# ============================================================================

class ConfigurationError(LocalCoworkerError):
    """Configuration error"""
    pass


class MissingConfigError(ConfigurationError):
    """Required configuration missing"""
    pass


class InvalidConfigError(ConfigurationError):
    """Invalid configuration value"""
    pass
