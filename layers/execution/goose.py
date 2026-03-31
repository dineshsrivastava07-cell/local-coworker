"""
Execution Layer - Goose Integration
====================================
Integrates with Block's Goose AI agent for desktop automation.
Goose handles: shell commands, file editing, browser automation, code execution.

Goose is the EXECUTION engine - it receives tasks from LangGraph and executes them.
"""

import asyncio
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

from core.config import GooseConfig, get_settings
from core.models import ToolResult, ActionCategory
from core.exceptions import ExecutionError

logger = logging.getLogger(__name__)


class GooseProvider(str, Enum):
    """LLM providers Goose can use"""
    OLLAMA = "ollama"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


@dataclass
class GooseTask:
    """Task to be executed by Goose"""
    task_id: str
    instruction: str
    context: Dict[str, Any] = field(default_factory=dict)
    working_dir: Optional[str] = None
    timeout: int = 300  # 5 minutes default
    category: ActionCategory = ActionCategory.MODERATE


@dataclass
class GooseResult:
    """Result from Goose execution"""
    task_id: str
    success: bool
    output: str
    error: Optional[str] = None
    files_modified: List[str] = field(default_factory=list)
    commands_executed: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0


class GooseExecutor:
    """
    Executes tasks using Block's Goose AI agent.
    
    Goose is spawned as a subprocess and communicates via stdin/stdout.
    This allows the LangGraph workflow to delegate complex tasks to Goose.
    
    Flow:
        LangGraph Planner → GooseExecutor.execute() → Goose CLI → Result → Critic
    """
    
    def __init__(self, config: Optional[GooseConfig] = None):
        self.config = config or get_settings().goose
        self.goose_path = self._find_goose()
        self._session_dir = Path(tempfile.mkdtemp(prefix="goose_"))
        self._history: List[GooseResult] = []
        
        # Goose profile configuration
        self.profile = "local-coworker"
        self.provider = GooseProvider.OLLAMA
        
        logger.info(f"GooseExecutor initialized, goose_path={self.goose_path}")
    
    def _find_goose(self) -> Optional[str]:
        """Find Goose executable in PATH or common locations."""
        # Check PATH
        result = subprocess.run(
            ["which", "goose"], 
            capture_output=True, 
            text=True
        )
        if result.returncode == 0:
            return result.stdout.strip()
        
        # Check common locations
        common_paths = [
            Path.home() / ".local" / "bin" / "goose",
            Path.home() / "go" / "bin" / "goose",
            Path("/usr/local/bin/goose"),
            Path.home() / ".cargo" / "bin" / "goose",  # If installed via cargo
        ]
        
        for path in common_paths:
            if path.exists():
                return str(path)
        
        logger.warning("Goose not found in PATH. Install with: pipx install goose-ai")
        return None
    
    def is_available(self) -> bool:
        """Check if Goose is available and working."""
        if not self.goose_path:
            return False
        
        try:
            result = subprocess.run(
                [self.goose_path, "--version"],
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Goose availability check failed: {e}")
            return False
    
    def _create_goose_profile(self) -> Path:
        """Create a Goose profile configuration for local-coworker."""
        profile_dir = Path.home() / ".config" / "goose" / "profiles"
        profile_dir.mkdir(parents=True, exist_ok=True)
        
        profile_path = profile_dir / f"{self.profile}.yaml"
        
        profile_config = {
            "provider": self.provider.value,
            "model": "qwen2.5-coder:7b",  # Local model via Ollama
            "ollama": {
                "host": "http://localhost:11434"
            },
            "extensions": {
                "developer": True,
                "computercontroller": True,
            },
            "toolkits": ["developer", "screen", "browser"],
        }
        
        import yaml
        with open(profile_path, "w") as f:
            yaml.dump(profile_config, f)
        
        return profile_path
    
    async def execute(self, task: GooseTask) -> GooseResult:
        """
        Execute a task using Goose.
        
        This is the main entry point called by LangGraph workflow nodes.
        
        Args:
            task: GooseTask with instruction and context
            
        Returns:
            GooseResult with output, files modified, etc.
        """
        import time
        start_time = time.time()
        
        if not self.goose_path:
            return GooseResult(
                task_id=task.task_id,
                success=False,
                output="",
                error="Goose is not installed. Install with: pipx install goose-ai"
            )
        
        logger.info(f"Executing Goose task: {task.task_id}")
        logger.debug(f"Instruction: {task.instruction[:100]}...")
        
        try:
            # Create instruction file for Goose
            instruction_file = self._session_dir / f"{task.task_id}_instruction.txt"
            instruction_file.write_text(task.instruction)
            
            # Build Goose command
            cmd = [
                self.goose_path,
                "run",
                "--profile", self.profile,
                "--text", task.instruction,
            ]
            
            # Add working directory if specified
            working_dir = task.working_dir or str(Path.home())
            
            # Execute Goose
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=working_dir,
                env={**os.environ, "GOOSE_PROFILE": self.profile}
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=task.timeout
                )
            except asyncio.TimeoutError:
                process.kill()
                return GooseResult(
                    task_id=task.task_id,
                    success=False,
                    output="",
                    error=f"Task timed out after {task.timeout} seconds",
                    duration_seconds=time.time() - start_time
                )
            
            output = stdout.decode("utf-8", errors="replace")
            error_output = stderr.decode("utf-8", errors="replace")
            
            success = process.returncode == 0
            
            # Parse output for files modified and commands executed
            files_modified = self._extract_files_modified(output)
            commands_executed = self._extract_commands(output)
            
            result = GooseResult(
                task_id=task.task_id,
                success=success,
                output=output,
                error=error_output if not success else None,
                files_modified=files_modified,
                commands_executed=commands_executed,
                duration_seconds=time.time() - start_time
            )
            
            self._history.append(result)
            
            logger.info(f"Goose task {task.task_id} completed: success={success}")
            return result
            
        except Exception as e:
            logger.error(f"Goose execution error: {e}")
            return GooseResult(
                task_id=task.task_id,
                success=False,
                output="",
                error=str(e),
                duration_seconds=time.time() - start_time
            )
    
    def _extract_files_modified(self, output: str) -> List[str]:
        """Extract list of files modified from Goose output."""
        files = []
        # Goose typically logs file operations
        for line in output.split("\n"):
            if "wrote" in line.lower() or "created" in line.lower():
                # Extract file path - simplified parsing
                parts = line.split()
                for part in parts:
                    if "/" in part or part.endswith((".py", ".txt", ".md", ".json")):
                        files.append(part.strip("'\""))
        return files
    
    def _extract_commands(self, output: str) -> List[str]:
        """Extract shell commands executed from Goose output."""
        commands = []
        in_command_block = False
        current_command = []
        
        for line in output.split("\n"):
            if line.startswith("$ ") or line.startswith(">>> "):
                commands.append(line[2:].strip())
            elif "running:" in line.lower() or "executing:" in line.lower():
                # Extract command after the indicator
                idx = line.lower().find("running:")
                if idx == -1:
                    idx = line.lower().find("executing:")
                if idx != -1:
                    commands.append(line[idx + 9:].strip())
        
        return commands
    
    async def execute_with_approval(
        self, 
        task: GooseTask,
        approval_callback: callable
    ) -> GooseResult:
        """
        Execute task with approval gate for critical actions.
        
        Args:
            task: GooseTask to execute
            approval_callback: Async function to get user approval
            
        Returns:
            GooseResult
        """
        if task.category == ActionCategory.CRITICAL:
            approved = await approval_callback(
                f"Goose wants to execute: {task.instruction[:100]}..."
            )
            if not approved:
                return GooseResult(
                    task_id=task.task_id,
                    success=False,
                    output="",
                    error="User rejected the task"
                )
        
        return await self.execute(task)
    
    def get_history(self) -> List[GooseResult]:
        """Get execution history for this session."""
        return self._history.copy()
    
    def clear_history(self):
        """Clear execution history."""
        self._history.clear()


class GooseToolBridge:
    """
    Bridge between LangGraph Tools and Goose execution.
    
    Maps tool calls from the workflow to Goose tasks.
    This allows seamless integration: LangGraph plans, Goose executes.
    """
    
    def __init__(self, executor: Optional[GooseExecutor] = None):
        self.executor = executor or GooseExecutor()
        self._task_counter = 0
    
    def _next_task_id(self) -> str:
        self._task_counter += 1
        return f"task_{self._task_counter:04d}"
    
    async def execute_tool(
        self,
        tool_name: str,
        action: str,
        params: Dict[str, Any],
        category: ActionCategory = ActionCategory.MODERATE
    ) -> ToolResult:
        """
        Execute a tool action via Goose.
        
        Translates tool+action into a natural language instruction for Goose.
        
        Args:
            tool_name: Name of the tool (filesystem, browser, etc.)
            action: Action to perform
            params: Action parameters
            category: Safety category
            
        Returns:
            ToolResult
        """
        # Build natural language instruction for Goose
        instruction = self._build_instruction(tool_name, action, params)
        
        task = GooseTask(
            task_id=self._next_task_id(),
            instruction=instruction,
            context={"tool": tool_name, "action": action, "params": params},
            category=category
        )
        
        result = await self.executor.execute(task)
        
        return ToolResult(
            success=result.success,
            output=result.output,
            error=result.error,
            metadata={
                "task_id": result.task_id,
                "files_modified": result.files_modified,
                "commands_executed": result.commands_executed,
                "duration": result.duration_seconds
            }
        )
    
    def _build_instruction(
        self, 
        tool_name: str, 
        action: str, 
        params: Dict[str, Any]
    ) -> str:
        """Build natural language instruction for Goose from tool call."""
        
        # Tool-specific instruction templates
        templates = {
            ("filesystem", "read_file"): "Read the file at {path} and show its contents.",
            ("filesystem", "write_file"): "Write the following content to {path}:\n{content}",
            ("filesystem", "create_file"): "Create a new file at {path} with content:\n{content}",
            ("filesystem", "delete_file"): "Delete the file at {path}.",
            ("filesystem", "list_directory"): "List all files and folders in {path}.",
            ("filesystem", "search_files"): "Search for files matching '{pattern}' in {directory}.",
            
            ("browser", "open_url"): "Open the URL {url} in a browser.",
            ("browser", "search"): "Search the web for: {query}",
            ("browser", "get_content"): "Get the text content from the current browser page.",
            ("browser", "click"): "Click on the element: {selector}",
            ("browser", "type_text"): "Type '{text}' into the element: {selector}",
            
            ("shell", "run"): "Run this shell command: {command}",
            ("shell", "run_script"): "Execute this script:\n{script}",
            
            ("email", "compose"): "Compose an email to {to} with subject '{subject}' and body:\n{body}",
            ("email", "compose_draft"): "Create a draft email to {to} with subject '{subject}' and body:\n{body}",
            
            ("document", "create_excel"): "Create an Excel file at {path} with the provided data.",
            ("document", "create_word"): "Create a Word document at {path} with title '{title}'.",
            ("document", "create_csv"): "Create a CSV file at {filename} with the provided data.",
            
            ("search", "web_search"): "Search the web for: {query}",
        }
        
        key = (tool_name, action)
        
        if key in templates:
            try:
                return templates[key].format(**params)
            except KeyError:
                pass
        
        # Fallback: construct generic instruction
        param_str = ", ".join(f"{k}={v}" for k, v in params.items())
        return f"Execute {tool_name}.{action} with parameters: {param_str}"


# Factory function
def create_goose_executor(config: Optional[GooseConfig] = None) -> GooseExecutor:
    """Create and return a GooseExecutor instance."""
    return GooseExecutor(config)


def create_goose_bridge(executor: Optional[GooseExecutor] = None) -> GooseToolBridge:
    """Create and return a GooseToolBridge instance."""
    return GooseToolBridge(executor)


# Convenience function for workflow integration
async def execute_via_goose(
    instruction: str,
    working_dir: Optional[str] = None,
    timeout: int = 300
) -> GooseResult:
    """
    Execute a natural language instruction via Goose.
    
    This is the simplest way to use Goose from the workflow.
    
    Args:
        instruction: Natural language task description
        working_dir: Directory to execute in
        timeout: Timeout in seconds
        
    Returns:
        GooseResult
    """
    executor = GooseExecutor()
    task = GooseTask(
        task_id=f"direct_{id(instruction)}",
        instruction=instruction,
        working_dir=working_dir,
        timeout=timeout
    )
    return await executor.execute(task)
