"""
Tools Package - Action capabilities for Local Coworker

Provides:
- FileSystemTool: File/folder operations
- BrowserTool: Web automation via Playwright
- SearchTool: Web search (DuckDuckGo/Tavily)
- ShellTool: Safe command execution
- EmailTool: Browser-based email composition
- DocumentTool: Create Excel, Word, PPT, PDF files
"""

from tools.base import BaseTool, ToolRegistry
from tools.filesystem import FileSystemTool
from tools.browser import BrowserTool
from tools.search import SearchTool
from tools.shell import ShellTool
from tools.email import EmailTool
from tools.document import DocumentTool

__all__ = [
    "BaseTool",
    "ToolRegistry",
    "FileSystemTool",
    "BrowserTool",
    "SearchTool",
    "ShellTool",
    "EmailTool",
    "DocumentTool",
]


def create_default_registry() -> ToolRegistry:
    """Create a registry with all default tools registered."""
    registry = ToolRegistry()
    
    # Register all tools using register_instance since we're passing instances
    registry.register_instance(FileSystemTool())
    registry.register_instance(BrowserTool())
    registry.register_instance(SearchTool())
    registry.register_instance(ShellTool())
    registry.register_instance(EmailTool())
    registry.register_instance(DocumentTool())
    
    return registry


def get_tool_definitions() -> list[dict]:
    """Get all tool definitions for LLM context."""
    registry = create_default_registry()
    return registry.get_tool_definitions()
