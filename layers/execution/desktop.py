"""
Execution Layer - Desktop Automation
Provides desktop automation capabilities using pyautogui and subprocess.
Note: For more advanced automation, consider integrating Goose or similar tools.
"""
import asyncio
import subprocess
import logging
import platform
import os
from typing import Optional, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class DesktopResult:
    """Result of a desktop operation."""
    success: bool
    output: Optional[str] = None
    error: Optional[str] = None
    screenshot_path: Optional[str] = None
    metadata: Optional[dict] = None


class DesktopController:
    """
    Desktop automation controller.
    Provides low-level desktop interaction capabilities.
    """
    
    def __init__(
        self,
        screenshots_dir: str = "~/.local-coworker/screenshots",
        enable_gui: bool = True
    ):
        """
        Initialize the desktop controller.
        
        Args:
            screenshots_dir: Directory to save screenshots
            enable_gui: Whether to enable GUI automation
        """
        self.screenshots_dir = Path(screenshots_dir).expanduser()
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        
        self.enable_gui = enable_gui
        self.platform = platform.system().lower()
        
        # Lazy load pyautogui
        self._pyautogui = None
        
        logger.info(f"DesktopController initialized on {self.platform}")
    
    @property
    def pyautogui(self):
        """Lazy load pyautogui."""
        if self._pyautogui is None and self.enable_gui:
            try:
                import pyautogui
                pyautogui.FAILSAFE = True
                pyautogui.PAUSE = 0.5
                self._pyautogui = pyautogui
            except ImportError:
                logger.warning("pyautogui not installed, GUI automation disabled")
                self.enable_gui = False
        return self._pyautogui
    
    # =========================================================================
    # Application Control
    # =========================================================================
    
    async def open_application(self, app_name: str) -> DesktopResult:
        """
        Open an application.
        
        Args:
            app_name: Name or path of the application
            
        Returns:
            DesktopResult
        """
        logger.info(f"Opening application: {app_name}")
        
        try:
            if self.platform == "darwin":  # macOS
                process = await asyncio.create_subprocess_exec(
                    "open", "-a", app_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            elif self.platform == "windows":
                process = await asyncio.create_subprocess_shell(
                    f'start "" "{app_name}"',
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            else:  # Linux
                process = await asyncio.create_subprocess_exec(
                    app_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=10.0
            )
            
            if process.returncode == 0:
                return DesktopResult(
                    success=True,
                    output=f"Opened {app_name}"
                )
            else:
                return DesktopResult(
                    success=False,
                    error=stderr.decode() if stderr else f"Failed to open {app_name}"
                )
                
        except asyncio.TimeoutError:
            return DesktopResult(success=True, output=f"Opened {app_name} (background)")
        except Exception as e:
            logger.error(f"Failed to open {app_name}: {e}")
            return DesktopResult(success=False, error=str(e))
    
    async def close_application(self, app_name: str) -> DesktopResult:
        """Close an application."""
        logger.info(f"Closing application: {app_name}")
        
        try:
            if self.platform == "darwin":
                cmd = f'osascript -e \'quit app "{app_name}"\''
            elif self.platform == "windows":
                cmd = f'taskkill /IM "{app_name}.exe" /F'
            else:
                cmd = f'pkill -f "{app_name}"'
            
            process = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            await process.communicate()
            
            return DesktopResult(success=True, output=f"Closed {app_name}")
            
        except Exception as e:
            logger.error(f"Failed to close {app_name}: {e}")
            return DesktopResult(success=False, error=str(e))
    
    # =========================================================================
    # Screen Operations
    # =========================================================================
    
    async def take_screenshot(
        self,
        region: Optional[tuple[int, int, int, int]] = None,
        filename: Optional[str] = None
    ) -> DesktopResult:
        """
        Take a screenshot.
        
        Args:
            region: Optional (x, y, width, height) region
            filename: Optional filename (auto-generated if not provided)
            
        Returns:
            DesktopResult with screenshot path
        """
        if not self.pyautogui:
            return DesktopResult(
                success=False,
                error="GUI automation not available"
            )
        
        try:
            if filename is None:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"screenshot_{timestamp}.png"
            
            filepath = self.screenshots_dir / filename
            
            if region:
                screenshot = self.pyautogui.screenshot(region=region)
            else:
                screenshot = self.pyautogui.screenshot()
            
            screenshot.save(str(filepath))
            
            return DesktopResult(
                success=True,
                output="Screenshot captured",
                screenshot_path=str(filepath)
            )
            
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return DesktopResult(success=False, error=str(e))
    
    async def get_screen_size(self) -> tuple[int, int]:
        """Get screen dimensions."""
        if self.pyautogui:
            return self.pyautogui.size()
        return (1920, 1080)  # Default fallback
    
    # =========================================================================
    # Mouse Operations
    # =========================================================================
    
    async def mouse_move(self, x: int, y: int, duration: float = 0.5) -> DesktopResult:
        """Move mouse to coordinates."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            self.pyautogui.moveTo(x, y, duration=duration)
            return DesktopResult(success=True, output=f"Moved to ({x}, {y})")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def mouse_click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        clicks: int = 1
    ) -> DesktopResult:
        """Click at coordinates or current position."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            if x is not None and y is not None:
                self.pyautogui.click(x, y, button=button, clicks=clicks)
            else:
                self.pyautogui.click(button=button, clicks=clicks)
            
            return DesktopResult(success=True, output=f"Clicked ({x or 'current'}, {y or 'current'})")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def mouse_drag(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.5
    ) -> DesktopResult:
        """Drag from one position to another."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            self.pyautogui.moveTo(start_x, start_y)
            self.pyautogui.drag(end_x - start_x, end_y - start_y, duration=duration)
            return DesktopResult(success=True, output=f"Dragged from ({start_x}, {start_y}) to ({end_x}, {end_y})")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    # =========================================================================
    # Keyboard Operations
    # =========================================================================
    
    async def type_text(self, text: str, interval: float = 0.05) -> DesktopResult:
        """Type text."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            self.pyautogui.write(text, interval=interval)
            return DesktopResult(success=True, output=f"Typed: {text[:50]}...")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def press_key(self, key: str) -> DesktopResult:
        """Press a single key."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            self.pyautogui.press(key)
            return DesktopResult(success=True, output=f"Pressed: {key}")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def hotkey(self, *keys: str) -> DesktopResult:
        """Press a hotkey combination."""
        if not self.pyautogui:
            return DesktopResult(success=False, error="GUI automation not available")
        
        try:
            self.pyautogui.hotkey(*keys)
            return DesktopResult(success=True, output=f"Hotkey: {'+'.join(keys)}")
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    # =========================================================================
    # Shell Execution
    # =========================================================================
    
    async def run_shell_command(
        self,
        command: str,
        timeout: float = 30.0,
        shell: bool = True
    ) -> DesktopResult:
        """
        Run a shell command.
        
        Args:
            command: Command to run
            timeout: Timeout in seconds
            shell: Whether to use shell
            
        Returns:
            DesktopResult
        """
        logger.info(f"Running command: {command[:100]}")
        
        try:
            if shell:
                process = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            else:
                process = await asyncio.create_subprocess_exec(
                    *command.split(),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout
            )
            
            output = stdout.decode() if stdout else ""
            error = stderr.decode() if stderr else ""
            
            if process.returncode == 0:
                return DesktopResult(
                    success=True,
                    output=output,
                    metadata={"return_code": process.returncode}
                )
            else:
                return DesktopResult(
                    success=False,
                    output=output,
                    error=error or f"Command failed with code {process.returncode}",
                    metadata={"return_code": process.returncode}
                )
                
        except asyncio.TimeoutError:
            return DesktopResult(
                success=False,
                error=f"Command timed out after {timeout}s"
            )
        except Exception as e:
            logger.error(f"Command failed: {e}")
            return DesktopResult(success=False, error=str(e))
    
    # =========================================================================
    # Clipboard Operations
    # =========================================================================
    
    async def get_clipboard(self) -> DesktopResult:
        """Get clipboard content."""
        try:
            if self.platform == "darwin":
                result = await self.run_shell_command("pbpaste")
            elif self.platform == "windows":
                result = await self.run_shell_command(
                    'powershell -command "Get-Clipboard"'
                )
            else:
                result = await self.run_shell_command("xclip -selection clipboard -o")
            
            return result
            
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def set_clipboard(self, text: str) -> DesktopResult:
        """Set clipboard content."""
        try:
            if self.platform == "darwin":
                process = await asyncio.create_subprocess_exec(
                    "pbcopy",
                    stdin=asyncio.subprocess.PIPE
                )
                await process.communicate(text.encode())
            elif self.platform == "windows":
                await self.run_shell_command(
                    f'powershell -command "Set-Clipboard -Value \'{text}\'"'
                )
            else:
                process = await asyncio.create_subprocess_exec(
                    "xclip", "-selection", "clipboard",
                    stdin=asyncio.subprocess.PIPE
                )
                await process.communicate(text.encode())
            
            return DesktopResult(success=True, output="Clipboard set")
            
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    # =========================================================================
    # System Information
    # =========================================================================
    
    async def get_active_window(self) -> DesktopResult:
        """Get the active window title."""
        try:
            if self.platform == "darwin":
                cmd = '''osascript -e 'tell application "System Events" to get name of first application process whose frontmost is true' '''
                result = await self.run_shell_command(cmd)
            elif self.platform == "windows":
                cmd = 'powershell -command "(Get-Process | Where-Object {$_.MainWindowHandle -eq (Add-Type -AssemblyName user32 | Out-Null; [user32]::GetForegroundWindow())}).MainWindowTitle"'
                result = await self.run_shell_command(cmd)
            else:
                result = await self.run_shell_command("xdotool getactivewindow getwindowname")
            
            return result
            
        except Exception as e:
            return DesktopResult(success=False, error=str(e))
    
    async def list_windows(self) -> DesktopResult:
        """List all open windows."""
        try:
            if self.platform == "darwin":
                cmd = '''osascript -e 'tell application "System Events" to get name of every window of every process whose visible is true' '''
            elif self.platform == "windows":
                cmd = 'powershell -command "Get-Process | Where-Object {$_.MainWindowTitle} | Select-Object -Property MainWindowTitle"'
            else:
                cmd = "wmctrl -l"
            
            result = await self.run_shell_command(cmd)
            return result
            
        except Exception as e:
            return DesktopResult(success=False, error=str(e))


class DesktopAutomation:
    """
    High-level desktop automation interface.
    Wraps DesktopController with task-oriented methods.
    """
    
    def __init__(self, controller: Optional[DesktopController] = None):
        """Initialize with optional controller."""
        self.controller = controller or DesktopController()
    
    async def open_url_in_browser(self, url: str, browser: str = "default") -> DesktopResult:
        """Open a URL in a browser."""
        if browser == "default":
            if self.controller.platform == "darwin":
                cmd = f'open "{url}"'
            elif self.controller.platform == "windows":
                cmd = f'start "{url}"'
            else:
                cmd = f'xdg-open "{url}"'
        else:
            return await self.controller.open_application(browser)
        
        return await self.controller.run_shell_command(cmd)
    
    async def open_file(self, filepath: str) -> DesktopResult:
        """Open a file with default application."""
        if self.controller.platform == "darwin":
            cmd = f'open "{filepath}"'
        elif self.controller.platform == "windows":
            cmd = f'start "" "{filepath}"'
        else:
            cmd = f'xdg-open "{filepath}"'
        
        return await self.controller.run_shell_command(cmd)
    
    async def reveal_in_finder(self, filepath: str) -> DesktopResult:
        """Reveal file in file manager."""
        if self.controller.platform == "darwin":
            cmd = f'open -R "{filepath}"'
        elif self.controller.platform == "windows":
            cmd = f'explorer /select,"{filepath}"'
        else:
            cmd = f'nautilus --select "{filepath}"'
        
        return await self.controller.run_shell_command(cmd)
    
    async def get_system_info(self) -> dict:
        """Get basic system information."""
        info = {
            "platform": platform.system(),
            "platform_version": platform.version(),
            "architecture": platform.machine(),
            "hostname": platform.node(),
            "python_version": platform.python_version()
        }
        
        # Get screen size if available
        try:
            info["screen_size"] = await self.controller.get_screen_size()
        except:
            info["screen_size"] = None
        
        return info
