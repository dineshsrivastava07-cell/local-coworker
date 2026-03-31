"""
Local Coworker - Tools Layer
FileSystem operations tool
"""

import os
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

from core.models import ToolType, ActionCategory
from core.config import get_settings
from tools.base import BaseTool, register_tool

logger = logging.getLogger(__name__)


@register_tool
class FileSystemTool(BaseTool):
    """
    Tool for local file system operations
    
    Actions:
    - read_file: Read file contents
    - write_file: Write content to file
    - create_file: Create a new file
    - delete_file: Delete a file
    - list_directory: List directory contents
    - move_file: Move or rename a file
    - copy_file: Copy a file
    - file_info: Get file metadata
    - search_files: Search for files by pattern
    """
    
    name = "filesystem"
    description = "File system operations: read, write, create, delete, move, copy files"
    tool_type = ToolType.FILESYSTEM
    default_category = ActionCategory.SAFE
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        # Default working directory
        self.base_dir = Path.home()
    
    def _register_actions(self):
        self._actions = {
            "read_file": self.read_file,
            "write_file": self.write_file,
            "create_file": self.create_file,
            "delete_file": self.delete_file,
            "list_directory": self.list_directory,
            "move_file": self.move_file,
            "copy_file": self.copy_file,
            "file_info": self.file_info,
            "search_files": self.search_files,
            "create_directory": self.create_directory,
            "delete_directory": self.delete_directory,
        }
    
    def _resolve_path(self, path: str) -> Path:
        """Resolve path relative to base directory"""
        p = Path(path)
        if not p.is_absolute():
            p = self.base_dir / p
        return p.resolve()
    
    def _check_allowed_path(self, path: Path) -> bool:
        """Check if path is allowed (not system path)"""
        system_paths = ['/etc', '/usr', '/bin', '/sbin', '/var', '/boot', '/sys', '/proc']
        path_str = str(path)
        
        for sys_path in system_paths:
            if path_str.startswith(sys_path):
                logger.warning(f"Access to system path denied: {path}")
                return False
        return True
    
    def _check_extension(self, path: Path) -> bool:
        """Check if file extension is allowed"""
        ext = path.suffix.lower()
        if ext and ext not in self.settings.safety.allowed_file_extensions:
            # Allow extensionless files and unknown but safe extensions
            if ext in ['.exe', '.dll', '.so', '.dylib', '.sh']:
                logger.warning(f"Blocked file extension: {ext}")
                return False
        return True
    
    # ========================================================================
    # File Operations
    # ========================================================================
    
    def read_file(
        self,
        path: str,
        encoding: str = "utf-8",
        max_size: int = 10 * 1024 * 1024,  # 10MB default
    ) -> Dict[str, Any]:
        """
        Read file contents
        
        Args:
            path: File path
            encoding: Text encoding
            max_size: Maximum file size to read
        
        Returns:
            Dict with content and metadata
        """
        file_path = self._resolve_path(path)
        
        if not self._check_allowed_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        
        if not file_path.is_file():
            raise ValueError(f"Not a file: {path}")
        
        size = file_path.stat().st_size
        if size > max_size:
            raise ValueError(f"File too large: {size} bytes (max {max_size})")
        
        try:
            content = file_path.read_text(encoding=encoding)
            return {
                "content": content,
                "path": str(file_path),
                "size": size,
                "encoding": encoding,
            }
        except UnicodeDecodeError:
            # Try reading as binary
            content = file_path.read_bytes()
            return {
                "content": content.hex()[:1000] + "...",
                "path": str(file_path),
                "size": size,
                "encoding": "binary",
                "note": "File is binary, showing hex preview"
            }
    
    def write_file(
        self,
        path: str,
        content: str,
        encoding: str = "utf-8",
        mode: str = "write",  # write, append, preview
        create_dirs: bool = False,
    ) -> Dict[str, Any]:
        """
        Write content to file
        
        Args:
            path: File path
            content: Content to write
            encoding: Text encoding
            mode: write (overwrite), append, or preview
            create_dirs: Create parent directories if needed
        
        Returns:
            Dict with operation result
        """
        file_path = self._resolve_path(path)
        
        if not self._check_allowed_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not self._check_extension(file_path):
            raise ValueError(f"File extension not allowed: {file_path.suffix}")
        
        # Preview mode - show what would be written
        if mode == "preview":
            return {
                "action": "preview",
                "path": str(file_path),
                "content_preview": content[:500] + ("..." if len(content) > 500 else ""),
                "size": len(content),
            }
        
        # Create directories if needed
        if create_dirs:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write or append
        write_mode = "a" if mode == "append" else "w"
        file_path.write_text(content, encoding=encoding)
        
        logger.info(f"Wrote {len(content)} bytes to {file_path}")
        
        return {
            "action": mode,
            "path": str(file_path),
            "size": len(content),
            "success": True,
        }
    
    def create_file(
        self,
        path: str,
        content: str = "",
        encoding: str = "utf-8",
    ) -> Dict[str, Any]:
        """Create a new file"""
        file_path = self._resolve_path(path)
        
        if file_path.exists():
            raise FileExistsError(f"File already exists: {path}")
        
        return self.write_file(path, content, encoding, mode="write", create_dirs=True)
    
    def delete_file(self, path: str) -> Dict[str, Any]:
        """Delete a file"""
        file_path = self._resolve_path(path)
        
        if not self._check_allowed_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        
        if not file_path.is_file():
            raise ValueError(f"Not a file: {path}")
        
        file_path.unlink()
        logger.info(f"Deleted file: {file_path}")
        
        return {
            "action": "delete",
            "path": str(file_path),
            "success": True,
        }
    
    def move_file(self, source: str, destination: str) -> Dict[str, Any]:
        """Move or rename a file"""
        src_path = self._resolve_path(source)
        dst_path = self._resolve_path(destination)
        
        if not self._check_allowed_path(src_path) or not self._check_allowed_path(dst_path):
            raise PermissionError("Access denied")
        
        if not src_path.exists():
            raise FileNotFoundError(f"Source not found: {source}")
        
        shutil.move(str(src_path), str(dst_path))
        logger.info(f"Moved {src_path} to {dst_path}")
        
        return {
            "action": "move",
            "source": str(src_path),
            "destination": str(dst_path),
            "success": True,
        }
    
    def copy_file(self, source: str, destination: str) -> Dict[str, Any]:
        """Copy a file"""
        src_path = self._resolve_path(source)
        dst_path = self._resolve_path(destination)
        
        if not self._check_allowed_path(src_path) or not self._check_allowed_path(dst_path):
            raise PermissionError("Access denied")
        
        if not src_path.exists():
            raise FileNotFoundError(f"Source not found: {source}")
        
        shutil.copy2(str(src_path), str(dst_path))
        logger.info(f"Copied {src_path} to {dst_path}")
        
        return {
            "action": "copy",
            "source": str(src_path),
            "destination": str(dst_path),
            "success": True,
        }
    
    # ========================================================================
    # Directory Operations
    # ========================================================================
    
    def list_directory(
        self,
        path: str = ".",
        pattern: str = "*",
        recursive: bool = False,
        include_hidden: bool = False,
        max_items: int = 100,
    ) -> Dict[str, Any]:
        """
        List directory contents
        
        Args:
            path: Directory path
            pattern: Glob pattern for filtering
            recursive: Include subdirectories
            include_hidden: Include hidden files
            max_items: Maximum items to return
        
        Returns:
            Dict with file and directory lists
        """
        dir_path = self._resolve_path(path)
        
        if not self._check_allowed_path(dir_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {path}")
        
        if not dir_path.is_dir():
            raise ValueError(f"Not a directory: {path}")
        
        files = []
        directories = []
        count = 0
        
        glob_method = dir_path.rglob if recursive else dir_path.glob
        
        for item in glob_method(pattern):
            if count >= max_items:
                break
            
            if not include_hidden and item.name.startswith("."):
                continue
            
            info = {
                "name": item.name,
                "path": str(item),
                "relative_path": str(item.relative_to(dir_path)),
            }
            
            if item.is_file():
                stat = item.stat()
                info.update({
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
                files.append(info)
            elif item.is_dir():
                directories.append(info)
            
            count += 1
        
        return {
            "path": str(dir_path),
            "files": files,
            "directories": directories,
            "total_files": len(files),
            "total_directories": len(directories),
            "truncated": count >= max_items,
        }
    
    def create_directory(self, path: str, parents: bool = True) -> Dict[str, Any]:
        """Create a directory"""
        dir_path = self._resolve_path(path)
        
        if not self._check_allowed_path(dir_path):
            raise PermissionError(f"Access denied: {path}")
        
        dir_path.mkdir(parents=parents, exist_ok=True)
        logger.info(f"Created directory: {dir_path}")
        
        return {
            "action": "create_directory",
            "path": str(dir_path),
            "success": True,
        }
    
    def delete_directory(
        self,
        path: str,
        recursive: bool = False,
    ) -> Dict[str, Any]:
        """Delete a directory"""
        dir_path = self._resolve_path(path)
        
        if not self._check_allowed_path(dir_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {path}")
        
        if not dir_path.is_dir():
            raise ValueError(f"Not a directory: {path}")
        
        if recursive:
            shutil.rmtree(str(dir_path))
        else:
            dir_path.rmdir()  # Only works for empty directories
        
        logger.info(f"Deleted directory: {dir_path}")
        
        return {
            "action": "delete_directory",
            "path": str(dir_path),
            "recursive": recursive,
            "success": True,
        }
    
    # ========================================================================
    # Utility Operations
    # ========================================================================
    
    def file_info(self, path: str) -> Dict[str, Any]:
        """Get file metadata"""
        file_path = self._resolve_path(path)
        
        if not self._check_allowed_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        
        stat = file_path.stat()
        
        return {
            "path": str(file_path),
            "name": file_path.name,
            "extension": file_path.suffix,
            "is_file": file_path.is_file(),
            "is_directory": file_path.is_dir(),
            "is_symlink": file_path.is_symlink(),
            "size": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "accessed": datetime.fromtimestamp(stat.st_atime).isoformat(),
        }
    
    def search_files(
        self,
        directory: str = ".",
        pattern: str = "*",
        content_pattern: Optional[str] = None,
        max_results: int = 50,
    ) -> Dict[str, Any]:
        """
        Search for files by name pattern and optionally content
        
        Args:
            directory: Directory to search
            pattern: Filename glob pattern
            content_pattern: Text to search in file contents
            max_results: Maximum results to return
        
        Returns:
            Dict with matching files
        """
        dir_path = self._resolve_path(directory)
        
        if not self._check_allowed_path(dir_path):
            raise PermissionError(f"Access denied: {directory}")
        
        results = []
        
        for file_path in dir_path.rglob(pattern):
            if len(results) >= max_results:
                break
            
            if not file_path.is_file():
                continue
            
            match_info = {
                "path": str(file_path),
                "name": file_path.name,
                "size": file_path.stat().st_size,
            }
            
            # Content search
            if content_pattern:
                try:
                    content = file_path.read_text(errors="ignore")
                    if content_pattern.lower() in content.lower():
                        # Find matching lines
                        lines = content.split('\n')
                        matches = [
                            (i + 1, line.strip())
                            for i, line in enumerate(lines)
                            if content_pattern.lower() in line.lower()
                        ][:5]  # First 5 matches
                        match_info["content_matches"] = matches
                        results.append(match_info)
                except Exception:
                    pass
            else:
                results.append(match_info)
        
        return {
            "directory": str(dir_path),
            "pattern": pattern,
            "content_pattern": content_pattern,
            "results": results,
            "total": len(results),
            "truncated": len(results) >= max_results,
        }
