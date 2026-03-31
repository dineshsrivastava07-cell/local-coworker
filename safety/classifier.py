"""
Local Coworker - Safety Layer
Action classification and safety controls
"""

import re
import logging
from typing import Optional, List, Set, Tuple
from urllib.parse import urlparse

from core.config import get_settings, SafetyConfig
from core.models import ActionCategory, ToolType, ToolCall

logger = logging.getLogger(__name__)


class ActionClassifier:
    """
    Classifies actions by safety category
    
    Categories:
    - SAFE: No approval needed, minimal risk
    - MODERATE: Confirmation needed, reversible actions
    - CRITICAL: Full approval required, irreversible actions
    - BLOCKED: Never execute, security risk
    """
    
    def __init__(self, config: Optional[SafetyConfig] = None):
        self.config = config or get_settings().safety
        
        # Build action sets for fast lookup
        self._safe_actions: Set[str] = set(self.config.safe_actions)
        self._moderate_actions: Set[str] = set(self.config.moderate_actions)
        self._critical_actions: Set[str] = set(self.config.critical_actions)
        self._blocked_actions: Set[str] = set(self.config.blocked_actions)
        
        # Blocked domain patterns
        self._blocked_domains: Set[str] = set(self.config.blocked_domains)
        
        # Allowed file extensions
        self._allowed_extensions: Set[str] = set(self.config.allowed_file_extensions)
        
        # Dangerous shell command patterns
        self._dangerous_patterns = [
            r'\brm\s+-rf\b',
            r'\bsudo\b',
            r'\bchmod\s+777\b',
            r'\b(curl|wget).*\|\s*(bash|sh)\b',
            r'\bdd\s+if=',
            r'\bmkfs\b',
            r'\bformat\b',
            r':(){.*};:',  # Fork bomb
            r'\beval\b.*\$',
            r'>\s*/dev/sd',
            r'\bkillall\b',
            r'\bpkill\b',
        ]
        self._dangerous_regex = [re.compile(p, re.IGNORECASE) for p in self._dangerous_patterns]
    
    def classify(self, tool_call: ToolCall) -> ActionCategory:
        """
        Classify a tool call by safety category
        
        Args:
            tool_call: The tool invocation to classify
        
        Returns:
            ActionCategory enum value
        """
        action = tool_call.tool_name.lower()
        
        # Check explicit classifications first
        if action in self._blocked_actions:
            return ActionCategory.BLOCKED
        
        if action in self._critical_actions:
            return ActionCategory.CRITICAL
        
        if action in self._moderate_actions:
            return ActionCategory.MODERATE
        
        if action in self._safe_actions:
            return ActionCategory.SAFE
        
        # Tool-specific classification
        category = self._classify_by_tool_type(tool_call)
        if category:
            return category
        
        # Content-based classification
        category = self._classify_by_content(tool_call)
        if category:
            return category
        
        # Default to moderate for unknown actions
        logger.warning(f"Unknown action '{action}', defaulting to MODERATE")
        return ActionCategory.MODERATE
    
    def _classify_by_tool_type(self, tool_call: ToolCall) -> Optional[ActionCategory]:
        """Classify based on tool type"""
        tool_type = tool_call.tool_type
        action = tool_call.tool_name.lower()
        args = tool_call.arguments
        
        if tool_type == ToolType.SHELL:
            # All shell commands need careful scrutiny
            return self._classify_shell_command(args.get("command", ""))
        
        if tool_type == ToolType.EMAIL:
            if "send" in action:
                return ActionCategory.CRITICAL
            return ActionCategory.MODERATE
        
        if tool_type == ToolType.FILESYSTEM:
            return self._classify_filesystem_action(action, args)
        
        if tool_type == ToolType.BROWSER:
            return self._classify_browser_action(action, args)
        
        return None
    
    def _classify_shell_command(self, command: str) -> ActionCategory:
        """Classify a shell command"""
        if not command:
            return ActionCategory.SAFE
        
        # Check for dangerous patterns
        for pattern in self._dangerous_regex:
            if pattern.search(command):
                logger.warning(f"Blocked dangerous command pattern: {command}")
                return ActionCategory.BLOCKED
        
        # Safe commands
        safe_commands = {'ls', 'pwd', 'echo', 'cat', 'head', 'tail', 'wc', 'date', 'whoami'}
        first_word = command.strip().split()[0] if command.strip() else ""
        
        if first_word in safe_commands:
            return ActionCategory.SAFE
        
        # Moderate commands
        moderate_commands = {'mkdir', 'touch', 'cp', 'mv', 'grep', 'find', 'sed', 'awk'}
        if first_word in moderate_commands:
            return ActionCategory.MODERATE
        
        # Everything else is critical
        return ActionCategory.CRITICAL
    
    def _classify_filesystem_action(self, action: str, args: dict) -> ActionCategory:
        """Classify filesystem operations"""
        path = args.get("path", args.get("file_path", ""))
        
        # Check for system paths
        system_paths = ['/etc', '/usr', '/bin', '/sbin', '/var', '/boot', '/sys', '/proc']
        for sys_path in system_paths:
            if path.startswith(sys_path):
                logger.warning(f"Blocked system path access: {path}")
                return ActionCategory.BLOCKED
        
        # Delete operations are critical
        if "delete" in action or "remove" in action:
            return ActionCategory.CRITICAL
        
        # Write operations are moderate
        if "write" in action or "create" in action:
            # Check file extension
            ext = path[path.rfind('.'):].lower() if '.' in path else ""
            if ext and ext not in self._allowed_extensions:
                logger.warning(f"Blocked file extension: {ext}")
                return ActionCategory.BLOCKED
            return ActionCategory.MODERATE
        
        # Read operations are safe
        if "read" in action or "list" in action:
            return ActionCategory.SAFE
        
        return ActionCategory.MODERATE
    
    def _classify_browser_action(self, action: str, args: dict) -> ActionCategory:
        """Classify browser operations"""
        url = args.get("url", "")
        
        if url:
            # Check for blocked domains
            if self._is_blocked_domain(url):
                return ActionCategory.BLOCKED
            
            # HTTPS preference
            if url.startswith("http://"):
                logger.info(f"Non-HTTPS URL detected: {url}")
        
        # Form submissions and clicks are moderate
        if any(x in action for x in ["submit", "click", "type", "fill"]):
            return ActionCategory.MODERATE
        
        # Navigation is safe
        if any(x in action for x in ["open", "navigate", "search", "scroll"]):
            return ActionCategory.SAFE
        
        return ActionCategory.MODERATE
    
    def _classify_by_content(self, tool_call: ToolCall) -> Optional[ActionCategory]:
        """Classify based on argument content"""
        args = tool_call.arguments
        
        # Check for bulk operations
        if any(k in args for k in ["recipients", "files", "targets"]):
            value = args.get("recipients") or args.get("files") or args.get("targets")
            if isinstance(value, list) and len(value) > 5:
                return ActionCategory.CRITICAL
        
        # Check for external URLs
        for value in args.values():
            if isinstance(value, str) and self._is_blocked_domain(value):
                return ActionCategory.BLOCKED
        
        return None
    
    def _is_blocked_domain(self, url: str) -> bool:
        """Check if a URL is from a blocked domain"""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            
            for blocked in self._blocked_domains:
                if blocked in domain:
                    logger.warning(f"Blocked domain detected: {domain}")
                    return True
            
            return False
        except Exception:
            return False
    
    def requires_approval(self, category: ActionCategory) -> bool:
        """Check if category requires user approval"""
        if not self.config.enable_approval_gate:
            return False
        return category in (ActionCategory.MODERATE, ActionCategory.CRITICAL)
    
    def is_blocked(self, category: ActionCategory) -> bool:
        """Check if category is blocked"""
        return category == ActionCategory.BLOCKED
    
    def get_approval_level(self, category: ActionCategory) -> str:
        """Get human-readable approval level"""
        levels = {
            ActionCategory.SAFE: "none",
            ActionCategory.MODERATE: "confirm",
            ActionCategory.CRITICAL: "full_approval",
            ActionCategory.BLOCKED: "blocked",
        }
        return levels.get(category, "unknown")


# Singleton instance
_classifier: Optional[ActionClassifier] = None


def get_classifier() -> ActionClassifier:
    """Get singleton ActionClassifier"""
    global _classifier
    if _classifier is None:
        _classifier = ActionClassifier()
    return _classifier
