"""
Local Coworker - Safety Layer
Approval gate for user confirmation of actions
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Callable, Awaitable
import uuid

from core.config import get_settings
from core.models import (
    ActionCategory,
    ApprovalStatus,
    ApprovalRequest,
    ApprovalResponse,
    ToolCall,
)
from core.exceptions import (
    ApprovalRequiredError,
    ApprovalDeniedError,
    ApprovalTimeoutError,
    ActionBlockedError,
)
from safety.classifier import ActionClassifier, get_classifier

logger = logging.getLogger(__name__)


class ApprovalGate:
    """
    Manages user approval workflow for critical actions
    
    Flow:
    1. Action comes in
    2. Classify action category
    3. If requires approval:
       a. Create approval request
       b. Notify user interface
       c. Wait for response (with timeout)
       d. Process response (approve/edit/deny)
    4. Return decision
    """
    
    def __init__(
        self,
        classifier: Optional[ActionClassifier] = None,
        approval_timeout: int = 300,  # 5 minutes default
    ):
        self.classifier = classifier or get_classifier()
        self.approval_timeout = approval_timeout
        
        # Pending approvals storage
        self._pending: Dict[str, ApprovalRequest] = {}
        
        # Approval response futures
        self._futures: Dict[str, asyncio.Future] = {}
        
        # Callback for notifying UI about approval requests
        self._notify_callback: Optional[Callable[[ApprovalRequest], Awaitable[None]]] = None
    
    def set_notify_callback(
        self,
        callback: Callable[[ApprovalRequest], Awaitable[None]]
    ):
        """Set callback for approval notifications"""
        self._notify_callback = callback
    
    async def check_action(
        self,
        tool_call: ToolCall,
        task_id: str = "",
        step_id: str = "",
        auto_approve_safe: bool = True,
    ) -> ApprovalResponse:
        """
        Check if action is allowed and get approval if needed
        
        Args:
            tool_call: The tool invocation to check
            task_id: Associated task ID
            step_id: Associated step ID
            auto_approve_safe: Automatically approve SAFE actions
        
        Returns:
            ApprovalResponse indicating the decision
        
        Raises:
            ActionBlockedError: If action is blocked
            ApprovalDeniedError: If user denies action
            ApprovalTimeoutError: If approval times out
        """
        # Classify the action
        category = self.classifier.classify(tool_call)
        tool_call.category = category
        tool_call.requires_approval = self.classifier.requires_approval(category)
        
        logger.info(f"Action '{tool_call.tool_name}' classified as {category.value}")
        
        # Handle blocked actions
        if self.classifier.is_blocked(category):
            raise ActionBlockedError(
                f"Action '{tool_call.tool_name}' is blocked for security reasons",
                {"tool_call": tool_call.model_dump()}
            )
        
        # Auto-approve safe actions
        if category == ActionCategory.SAFE and auto_approve_safe:
            return ApprovalResponse(
                request_id="auto",
                status=ApprovalStatus.APPROVED,
            )
        
        # Check if approval is required
        if not tool_call.requires_approval:
            return ApprovalResponse(
                request_id="auto",
                status=ApprovalStatus.APPROVED,
            )
        
        # Create and process approval request
        return await self._request_approval(tool_call, task_id, step_id)
    
    async def _request_approval(
        self,
        tool_call: ToolCall,
        task_id: str,
        step_id: str,
    ) -> ApprovalResponse:
        """Request user approval for an action"""
        
        # Create approval request
        request = ApprovalRequest(
            task_id=task_id,
            step_id=step_id,
            action_description=self._build_action_description(tool_call),
            tool_call=tool_call,
            expires_at=datetime.utcnow() + timedelta(seconds=self.approval_timeout),
        )
        
        # Store pending request
        self._pending[request.id] = request
        
        # Create future for response
        loop = asyncio.get_event_loop()
        future = loop.create_future()
        self._futures[request.id] = future
        
        # Notify UI
        if self._notify_callback:
            try:
                await self._notify_callback(request)
            except Exception as e:
                logger.error(f"Failed to notify about approval request: {e}")
        
        # Wait for response with timeout
        try:
            response = await asyncio.wait_for(
                future,
                timeout=self.approval_timeout
            )
            return response
        except asyncio.TimeoutError:
            # Cleanup
            self._cleanup_request(request.id)
            raise ApprovalTimeoutError(
                f"Approval request timed out after {self.approval_timeout}s"
            )
    
    def _build_action_description(self, tool_call: ToolCall) -> str:
        """Build human-readable action description"""
        action = tool_call.tool_name
        args = tool_call.arguments
        
        # Tool-specific descriptions
        descriptions = {
            "send_email": lambda a: f"Send email to {a.get('recipients', 'unknown')}",
            "delete_file": lambda a: f"Delete file: {a.get('path', 'unknown')}",
            "delete_directory": lambda a: f"Delete directory: {a.get('path', 'unknown')}",
            "write_file": lambda a: f"Write to file: {a.get('path', 'unknown')}",
            "create_file": lambda a: f"Create file: {a.get('path', 'unknown')}",
            "run_command": lambda a: f"Run command: {a.get('command', 'unknown')}",
            "browser_click": lambda a: f"Click element on page",
            "browser_submit": lambda a: f"Submit form on page",
            "bulk_operation": lambda a: f"Bulk operation on {len(a.get('items', []))} items",
        }
        
        if action in descriptions:
            return descriptions[action](args)
        
        # Generic description
        return f"Execute {action} with {len(args)} parameters"
    
    def respond(
        self,
        request_id: str,
        status: ApprovalStatus,
        edited_arguments: Optional[Dict[str, Any]] = None,
        user_message: Optional[str] = None,
    ) -> bool:
        """
        Respond to an approval request
        
        Args:
            request_id: ID of the approval request
            status: Approval decision
            edited_arguments: Modified arguments (if EDITED)
            user_message: Optional message from user
        
        Returns:
            True if response was processed
        """
        if request_id not in self._pending:
            logger.warning(f"Unknown approval request: {request_id}")
            return False
        
        if request_id not in self._futures:
            logger.warning(f"No future for approval request: {request_id}")
            return False
        
        response = ApprovalResponse(
            request_id=request_id,
            status=status,
            edited_arguments=edited_arguments,
            user_message=user_message,
        )
        
        # Resolve the future
        future = self._futures[request_id]
        if not future.done():
            future.set_result(response)
        
        # Cleanup
        self._cleanup_request(request_id)
        
        logger.info(f"Approval request {request_id} resolved: {status.value}")
        return True
    
    def _cleanup_request(self, request_id: str):
        """Clean up a processed or expired request"""
        self._pending.pop(request_id, None)
        self._futures.pop(request_id, None)
    
    def get_pending_requests(self) -> Dict[str, ApprovalRequest]:
        """Get all pending approval requests"""
        # Clean up expired requests
        now = datetime.utcnow()
        expired = [
            rid for rid, req in self._pending.items()
            if req.expires_at and req.expires_at < now
        ]
        for rid in expired:
            self._cleanup_request(rid)
        
        return self._pending.copy()
    
    def cancel_request(self, request_id: str) -> bool:
        """Cancel a pending approval request"""
        if request_id not in self._futures:
            return False
        
        future = self._futures[request_id]
        if not future.done():
            future.set_exception(ApprovalDeniedError("Request cancelled"))
        
        self._cleanup_request(request_id)
        return True
    
    def cancel_all(self):
        """Cancel all pending approval requests"""
        for request_id in list(self._futures.keys()):
            self.cancel_request(request_id)


class SafeDefaultsEnforcer:
    """
    Enforces safe defaults for actions
    
    - Draft instead of send
    - Preview instead of execute
    - Suggest instead of act
    """
    
    def __init__(self):
        self.config = get_settings().safety
    
    def apply_safe_defaults(self, tool_call: ToolCall) -> ToolCall:
        """
        Apply safe defaults to a tool call
        
        Modifies the tool call arguments to use safer alternatives
        """
        if not self.config.auto_draft_mode:
            return tool_call
        
        action = tool_call.tool_name.lower()
        args = tool_call.arguments.copy()
        
        # Email: draft instead of send
        if action == "send_email":
            tool_call.tool_name = "draft_email"
            tool_call.description = f"[SAFE MODE] Draft email instead of sending"
        
        # File operations: suggest location instead of writing
        if action == "write_file" and "path" in args:
            args["mode"] = "preview"
            tool_call.description = f"[SAFE MODE] Preview file content before writing"
        
        # Browser: don't auto-submit forms
        if action == "browser_submit":
            args["dry_run"] = True
            tool_call.description = f"[SAFE MODE] Preview form submission"
        
        tool_call.arguments = args
        return tool_call


# Singleton instances
_approval_gate: Optional[ApprovalGate] = None
_safe_defaults: Optional[SafeDefaultsEnforcer] = None


def get_approval_gate() -> ApprovalGate:
    """Get singleton ApprovalGate"""
    global _approval_gate
    if _approval_gate is None:
        _approval_gate = ApprovalGate()
    return _approval_gate


def get_safe_defaults() -> SafeDefaultsEnforcer:
    """Get singleton SafeDefaultsEnforcer"""
    global _safe_defaults
    if _safe_defaults is None:
        _safe_defaults = SafeDefaultsEnforcer()
    return _safe_defaults
