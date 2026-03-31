"""
Local Coworker - Tools Layer
Base tool class and registry
"""

import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Type, Callable
from datetime import datetime
import time

from core.models import ToolType, ToolCall, ToolResult, ActionCategory
from core.exceptions import ToolError, ToolNotFoundError, InvalidToolArgumentsError

logger = logging.getLogger(__name__)


class BaseTool(ABC):
    """
    Base class for all tools
    
    Tools are the capabilities of the Local Coworker system.
    Each tool provides specific operations that can be invoked
    by the LangGraph workflow.
    """
    
    # Tool metadata - override in subclasses
    name: str = "base_tool"
    description: str = "Base tool class"
    tool_type: ToolType = ToolType.MEMORY
    
    # Default category for actions (can be overridden per action)
    default_category: ActionCategory = ActionCategory.SAFE
    
    def __init__(self):
        self._actions: Dict[str, Callable] = {}
        self._action_categories: Dict[str, ActionCategory] = {}
        self._register_actions()
    
    def _register_actions(self):
        """Register available actions for this tool. Override in subclasses."""
        pass
    
    def register_action(
        self, 
        name: str, 
        handler: Callable, 
        category: ActionCategory = None
    ) -> None:
        """Register an action with the tool."""
        self._actions[name] = handler
        self._action_categories[name] = category or self.default_category
    
    def get_actions(self) -> Dict[str, tuple]:
        """Get dict of available actions with their descriptions and categories."""
        return {
            name: (f"Action: {name}", self._action_categories.get(name, self.default_category))
            for name in self._actions.keys()
        }
    
    def get_action_names(self) -> List[str]:
        """Get list of action names."""
        return list(self._actions.keys())
    
    def get_action_schema(self, action: str) -> Dict[str, Any]:
        """Get schema for an action's arguments"""
        if action not in self._actions:
            raise InvalidToolArgumentsError(f"Unknown action: {action}")
        
        func = self._actions[action]
        # Could use inspect to get function signature
        return {"action": action, "tool": self.name}
    
    async def execute(self, action: str, **kwargs) -> ToolResult:
        """
        Execute a tool action
        
        Args:
            action: Action name to execute
            **kwargs: Action arguments
        
        Returns:
            ToolResult with output or error
        """
        if action not in self._actions:
            return ToolResult(
                call_id=kwargs.get("call_id", ""),
                success=False,
                error=f"Unknown action: {action}",
            )
        
        start_time = time.time()
        call_id = kwargs.pop("call_id", "")
        
        try:
            func = self._actions[action]
            
            # Check if async
            import asyncio
            if asyncio.iscoroutinefunction(func):
                result = await func(**kwargs)
            else:
                result = func(**kwargs)
            
            execution_time = time.time() - start_time
            
            # If the action already returned a ToolResult, use it
            if isinstance(result, ToolResult):
                result.execution_time = execution_time
                if not result.call_id:
                    result.call_id = call_id
                return result
            
            # Otherwise wrap the result
            return ToolResult(
                call_id=call_id,
                success=True,
                output=result,
                execution_time=execution_time,
                metadata={"action": action, "tool": self.name},
            )
            
        except Exception as e:
            logger.error(f"Tool {self.name}.{action} failed: {e}")
            return ToolResult(
                call_id=call_id,
                success=False,
                error=str(e),
                execution_time=time.time() - start_time,
                metadata={"action": action, "tool": self.name},
            )
    
    def to_tool_call(self, action: str, arguments: Dict[str, Any]) -> ToolCall:
        """Create a ToolCall for this tool"""
        return ToolCall(
            tool_type=self.tool_type,
            tool_name=action,
            arguments=arguments,
            category=self.default_category,
            description=f"{self.name}: {action}",
        )
    
    def get_tool_definition(self) -> Dict[str, Any]:
        """Get tool definition for LLM function calling"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": self.get_actions(),
                            "description": "Action to perform"
                        },
                        "arguments": {
                            "type": "object",
                            "description": "Arguments for the action"
                        }
                    },
                    "required": ["action"]
                }
            }
        }


class ToolRegistry:
    """
    Registry of available tools
    
    Manages tool discovery, registration, and invocation.
    """
    
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self._tool_classes: Dict[str, Type[BaseTool]] = {}
    
    @property
    def tools(self) -> Dict[str, BaseTool]:
        """Get all registered tools."""
        return self._tools
    
    def register(self, tool_class: Type[BaseTool]) -> None:
        """Register a tool class"""
        instance = tool_class()
        self._tools[instance.name] = instance
        self._tool_classes[instance.name] = tool_class
        logger.info(f"Registered tool: {instance.name}")
    
    def register_instance(self, tool: BaseTool) -> None:
        """Register a tool instance"""
        self._tools[tool.name] = tool
        logger.info(f"Registered tool instance: {tool.name}")
    
    def get(self, name: str) -> BaseTool:
        """Get a tool by name"""
        if name not in self._tools:
            raise ToolNotFoundError(f"Tool not found: {name}")
        return self._tools[name]
    
    def get_by_type(self, tool_type: ToolType) -> List[BaseTool]:
        """Get all tools of a specific type"""
        return [t for t in self._tools.values() if t.tool_type == tool_type]
    
    def list_tools(self) -> List[str]:
        """List all registered tool names"""
        return list(self._tools.keys())
    
    def get_all_tools(self) -> Dict[str, BaseTool]:
        """Get all registered tools"""
        return self._tools.copy()
    
    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get all tool definitions for LLM"""
        return [tool.get_tool_definition() for tool in self._tools.values()]
    
    async def execute(
        self,
        tool_name: str,
        action: str,
        arguments: Dict[str, Any],
        call_id: str = "",
    ) -> ToolResult:
        """
        Execute a tool action
        
        Args:
            tool_name: Name of the tool
            action: Action to execute
            arguments: Action arguments
            call_id: Optional call ID for tracking
        
        Returns:
            ToolResult with output or error
        """
        try:
            tool = self.get(tool_name)
            return await tool.execute(action, call_id=call_id, **arguments)
        except ToolNotFoundError as e:
            return ToolResult(
                call_id=call_id,
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Tool execution failed: {e}")
            return ToolResult(
                call_id=call_id,
                success=False,
                error=str(e),
            )
    
    async def execute_tool_call(self, tool_call: ToolCall) -> ToolResult:
        """Execute a ToolCall object"""
        # Extract tool name from tool_type and tool_name
        tool_name = tool_call.tool_type.value
        action = tool_call.tool_name
        
        return await self.execute(
            tool_name=tool_name,
            action=action,
            arguments=tool_call.arguments,
            call_id=tool_call.id,
        )


# Global registry
_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """Get the global tool registry"""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry


def register_tool(tool_class: Type[BaseTool]) -> Type[BaseTool]:
    """Decorator to register a tool class"""
    get_tool_registry().register(tool_class)
    return tool_class
