"""
Tools Layer - Shell Command Tool
Provides safe shell command execution capabilities.
"""
import asyncio
import logging
import os
import shlex
from typing import Optional
from pathlib import Path

from core.models import ActionCategory
from tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)


# Commands that are always blocked
BLOCKED_COMMANDS = {
    "rm -rf /",
    "rm -rf /*",
    "rm -rf ~",
    ":(){ :|:& };:",  # Fork bomb
    "dd if=/dev/random",
    "mkfs",
    "chmod -R 777 /",
    "chown -R",
    "> /dev/sda",
    "mv / /dev/null",
}

# Command prefixes that require approval
DANGEROUS_PREFIXES = [
    "sudo",
    "rm -rf",
    "rm -r",
    "chmod",
    "chown",
    "kill",
    "pkill",
    "killall",
    "shutdown",
    "reboot",
    "halt",
    "init",
    "systemctl",
    "launchctl",
]

# Safe commands that can run without approval
SAFE_COMMANDS = [
    "ls", "pwd", "cd", "cat", "head", "tail", "grep", "find",
    "echo", "date", "whoami", "which", "where", "type",
    "wc", "sort", "uniq", "cut", "awk", "sed",
    "python --version", "pip list", "node --version",
    "git status", "git log", "git branch", "git diff",
    "df", "du", "free", "top", "ps",
]


class ShellTool(BaseTool):
    """
    Tool for executing shell commands.
    Provides safety checks and categorization.
    """
    
    name = "shell"
    description = "Execute shell commands on the system"
    
    def __init__(
        self,
        working_dir: Optional[str] = None,
        timeout: float = 30.0,
        max_output_size: int = 10000
    ):
        """
        Initialize the shell tool.
        
        Args:
            working_dir: Default working directory
            timeout: Command timeout in seconds
            max_output_size: Maximum output size in characters
        """
        super().__init__()
        self.working_dir = Path(working_dir).expanduser() if working_dir else Path.home()
        self.timeout = timeout
        self.max_output_size = max_output_size
        
        # Register actions
        self.register_action("run", self.run_command)
        self.register_action("run_script", self.run_script)
        self.register_action("get_env", self.get_env)
        self.register_action("set_working_dir", self.set_working_dir)
        self.register_action("get_working_dir", self.get_working_dir)
    
    def _classify_command(self, command: str) -> ActionCategory:
        """Classify a command's risk level."""
        command_lower = command.lower().strip()
        
        # Check blocked commands
        for blocked in BLOCKED_COMMANDS:
            if blocked in command_lower:
                return ActionCategory.BLOCKED
        
        # Check dangerous prefixes
        for prefix in DANGEROUS_PREFIXES:
            if command_lower.startswith(prefix):
                return ActionCategory.CRITICAL
        
        # Check if it's a safe command
        for safe in SAFE_COMMANDS:
            if command_lower.startswith(safe.split()[0]):
                return ActionCategory.SAFE
        
        # Default to moderate for unknown commands
        return ActionCategory.MODERATE
    
    def get_action_category(self, action: str, params: dict) -> ActionCategory:
        """Get the category for an action."""
        if action == "run":
            command = params.get("command", "")
            return self._classify_command(command)
        elif action == "run_script":
            return ActionCategory.CRITICAL  # Scripts are always critical
        else:
            return ActionCategory.SAFE
    
    async def run_command(
        self,
        command: str,
        working_dir: Optional[str] = None,
        timeout: Optional[float] = None,
        env: Optional[dict] = None
    ) -> ToolResult:
        """
        Run a shell command.
        
        Args:
            command: Command to run
            working_dir: Working directory (uses default if not specified)
            timeout: Timeout in seconds (uses default if not specified)
            env: Additional environment variables
            
        Returns:
            ToolResult
        """
        # Check if command is blocked
        category = self._classify_command(command)
        if category == ActionCategory.BLOCKED:
            return ToolResult(
                success=False,
                error=f"Command blocked for safety: {command[:50]}"
            )
        
        work_dir = Path(working_dir).expanduser() if working_dir else self.working_dir
        cmd_timeout = timeout or self.timeout
        
        # Prepare environment
        cmd_env = os.environ.copy()
        if env:
            cmd_env.update(env)
        
        logger.info(f"Running command: {command[:100]}")
        
        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(work_dir),
                env=cmd_env
            )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=cmd_timeout
            )
            
            # Decode and truncate output
            stdout_text = stdout.decode("utf-8", errors="replace")
            stderr_text = stderr.decode("utf-8", errors="replace")
            
            if len(stdout_text) > self.max_output_size:
                stdout_text = stdout_text[:self.max_output_size] + "\n... (truncated)"
            if len(stderr_text) > self.max_output_size:
                stderr_text = stderr_text[:self.max_output_size] + "\n... (truncated)"
            
            if process.returncode == 0:
                return ToolResult(
                    success=True,
                    output=stdout_text or "(no output)",
                    metadata={
                        "return_code": process.returncode,
                        "stderr": stderr_text if stderr_text else None
                    }
                )
            else:
                return ToolResult(
                    success=False,
                    output=stdout_text,
                    error=stderr_text or f"Command failed with code {process.returncode}",
                    metadata={"return_code": process.returncode}
                )
                
        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                error=f"Command timed out after {cmd_timeout}s"
            )
        except Exception as e:
            logger.error(f"Command error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def run_script(
        self,
        script: str,
        interpreter: str = "bash",
        working_dir: Optional[str] = None,
        timeout: Optional[float] = None
    ) -> ToolResult:
        """
        Run a script with a specified interpreter.
        
        Args:
            script: Script content
            interpreter: Interpreter to use (bash, python, etc.)
            working_dir: Working directory
            timeout: Timeout in seconds
            
        Returns:
            ToolResult
        """
        import tempfile
        
        work_dir = Path(working_dir).expanduser() if working_dir else self.working_dir
        cmd_timeout = timeout or self.timeout * 2  # Scripts get more time
        
        # Determine file extension
        extensions = {
            "bash": ".sh",
            "sh": ".sh",
            "python": ".py",
            "python3": ".py",
            "node": ".js",
            "ruby": ".rb",
            "perl": ".pl",
        }
        ext = extensions.get(interpreter, ".sh")
        
        try:
            # Create temporary script file
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=ext,
                delete=False
            ) as f:
                f.write(script)
                script_path = f.name
            
            # Make executable if shell script
            if ext == ".sh":
                os.chmod(script_path, 0o755)
            
            # Build command
            if interpreter in ["bash", "sh"]:
                command = f"{interpreter} {script_path}"
            elif interpreter in ["python", "python3"]:
                command = f"{interpreter} {script_path}"
            else:
                command = f"{interpreter} {script_path}"
            
            # Run the script
            result = await self.run_command(
                command,
                working_dir=str(work_dir),
                timeout=cmd_timeout
            )
            
            # Clean up
            try:
                os.unlink(script_path)
            except:
                pass
            
            return result
            
        except Exception as e:
            logger.error(f"Script error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def get_env(self, name: Optional[str] = None) -> ToolResult:
        """
        Get environment variable(s).
        
        Args:
            name: Variable name, or None to get all
            
        Returns:
            ToolResult
        """
        try:
            if name:
                value = os.environ.get(name)
                if value:
                    return ToolResult(success=True, output=value)
                else:
                    return ToolResult(
                        success=False,
                        error=f"Environment variable '{name}' not found"
                    )
            else:
                # Return all environment variables (filtered)
                safe_vars = {
                    k: v for k, v in os.environ.items()
                    if not any(s in k.lower() for s in ["key", "secret", "password", "token"])
                }
                return ToolResult(
                    success=True,
                    output="\n".join(f"{k}={v}" for k, v in sorted(safe_vars.items()))
                )
        except Exception as e:
            return ToolResult(success=False, error=str(e))
    
    async def set_working_dir(self, path: str) -> ToolResult:
        """
        Set the working directory.
        
        Args:
            path: New working directory path
            
        Returns:
            ToolResult
        """
        try:
            new_dir = Path(path).expanduser().resolve()
            
            if not new_dir.exists():
                return ToolResult(
                    success=False,
                    error=f"Directory does not exist: {new_dir}"
                )
            
            if not new_dir.is_dir():
                return ToolResult(
                    success=False,
                    error=f"Not a directory: {new_dir}"
                )
            
            self.working_dir = new_dir
            return ToolResult(
                success=True,
                output=f"Working directory set to: {new_dir}"
            )
            
        except Exception as e:
            return ToolResult(success=False, error=str(e))
    
    async def get_working_dir(self) -> ToolResult:
        """Get the current working directory."""
        return ToolResult(success=True, output=str(self.working_dir))
