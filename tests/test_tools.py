"""
Test Suite - Tools Layer
========================
Tests for all tool implementations.
"""

import pytest
import asyncio
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch, MagicMock
import sys

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.models import ActionCategory
from tools.base import BaseTool, ToolRegistry


class TestToolRegistry:
    """Tests for the tool registry."""
    
    def test_register_tool(self):
        """Test registering a tool."""
        registry = ToolRegistry()
        
        class TestTool(BaseTool):
            name = "test_tool"
            description = "A test tool"
            
            def get_actions(self):
                return {"test_action": ("Test action", ActionCategory.SAFE)}
            
            async def execute(self, action, params):
                return {"status": "ok"}
        
        tool = TestTool()
        registry.register(tool)
        
        assert "test_tool" in registry.tools
        assert registry.get_tool("test_tool") == tool
    
    def test_get_tool_definitions(self):
        """Test getting tool definitions for LLM."""
        registry = ToolRegistry()
        
        class TestTool(BaseTool):
            name = "test_tool"
            description = "A test tool"
            
            def get_actions(self):
                return {"do_something": ("Does something useful", ActionCategory.SAFE)}
            
            async def execute(self, action, params):
                return {}
        
        registry.register(TestTool())
        definitions = registry.get_tool_definitions()
        
        assert len(definitions) > 0
        assert any(d["name"] == "test_tool" for d in definitions)
    
    @pytest.mark.asyncio
    async def test_execute_tool_action(self):
        """Test executing a tool action through registry."""
        registry = ToolRegistry()
        
        class TestTool(BaseTool):
            name = "test_tool"
            description = "A test tool"
            
            def get_actions(self):
                return {"greet": ("Says hello", ActionCategory.SAFE)}
            
            async def execute(self, action, params):
                if action == "greet":
                    return {"message": f"Hello, {params.get('name', 'World')}!"}
                return {"error": "Unknown action"}
        
        registry.register(TestTool())
        
        result = await registry.execute("test_tool", "greet", {"name": "Alice"})
        
        assert result["message"] == "Hello, Alice!"


class TestFileSystemTool:
    """Tests for the filesystem tool."""
    
    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.mark.asyncio
    async def test_read_file(self, temp_dir):
        """Test reading a file."""
        from tools.filesystem import FileSystemTool
        
        # Create test file
        test_file = Path(temp_dir) / "test.txt"
        test_file.write_text("Hello, World!")
        
        tool = FileSystemTool()
        result = await tool.execute("read_file", {"path": str(test_file)})
        
        assert result["success"] is True
        assert result["content"] == "Hello, World!"
    
    @pytest.mark.asyncio
    async def test_write_file(self, temp_dir):
        """Test writing a file."""
        from tools.filesystem import FileSystemTool
        
        test_file = Path(temp_dir) / "output.txt"
        
        tool = FileSystemTool()
        result = await tool.execute("write_file", {
            "path": str(test_file),
            "content": "Test content"
        })
        
        assert result["success"] is True
        assert test_file.read_text() == "Test content"
    
    @pytest.mark.asyncio
    async def test_list_directory(self, temp_dir):
        """Test listing directory contents."""
        from tools.filesystem import FileSystemTool
        
        # Create some files
        (Path(temp_dir) / "file1.txt").touch()
        (Path(temp_dir) / "file2.txt").touch()
        (Path(temp_dir) / "subdir").mkdir()
        
        tool = FileSystemTool()
        result = await tool.execute("list_directory", {"path": temp_dir})
        
        assert result["success"] is True
        assert len(result["entries"]) == 3
    
    @pytest.mark.asyncio
    async def test_create_directory(self, temp_dir):
        """Test creating a directory."""
        from tools.filesystem import FileSystemTool
        
        new_dir = Path(temp_dir) / "new_folder"
        
        tool = FileSystemTool()
        result = await tool.execute("create_directory", {"path": str(new_dir)})
        
        assert result["success"] is True
        assert new_dir.exists()
    
    @pytest.mark.asyncio
    async def test_file_info(self, temp_dir):
        """Test getting file information."""
        from tools.filesystem import FileSystemTool
        
        test_file = Path(temp_dir) / "info_test.txt"
        test_file.write_text("Test content for info")
        
        tool = FileSystemTool()
        result = await tool.execute("file_info", {"path": str(test_file)})
        
        assert result["success"] is True
        assert result["info"]["size"] > 0
        assert result["info"]["is_file"] is True
    
    @pytest.mark.asyncio
    async def test_search_files(self, temp_dir):
        """Test searching for files."""
        from tools.filesystem import FileSystemTool
        
        # Create test files
        (Path(temp_dir) / "document.txt").touch()
        (Path(temp_dir) / "image.png").touch()
        (Path(temp_dir) / "another_doc.txt").touch()
        
        tool = FileSystemTool()
        result = await tool.execute("search_files", {
            "directory": temp_dir,
            "pattern": "*.txt"
        })
        
        assert result["success"] is True
        assert len(result["matches"]) == 2


class TestShellTool:
    """Tests for the shell tool."""
    
    @pytest.mark.asyncio
    async def test_run_safe_command(self):
        """Test running a safe command."""
        from tools.shell import ShellTool
        
        tool = ShellTool()
        result = await tool.execute("run_command", {"command": "echo 'Hello'"})
        
        assert result["success"] is True
        assert "Hello" in result["stdout"]
    
    @pytest.mark.asyncio
    async def test_block_dangerous_command(self):
        """Test that dangerous commands are blocked."""
        from tools.shell import ShellTool
        
        tool = ShellTool()
        
        # This should be blocked
        result = await tool.execute("run_command", {"command": "rm -rf /"})
        
        assert result["success"] is False
        assert "blocked" in result.get("error", "").lower() or "dangerous" in result.get("error", "").lower()
    
    @pytest.mark.asyncio
    async def test_get_environment_variable(self):
        """Test getting environment variables."""
        from tools.shell import ShellTool
        
        tool = ShellTool()
        result = await tool.execute("get_env", {"name": "PATH"})
        
        assert result["success"] is True
        assert result["value"] is not None


class TestSearchTool:
    """Tests for the search tool."""
    
    @pytest.mark.asyncio
    async def test_web_search_mock(self):
        """Test web search with mocked response."""
        from tools.search import SearchTool
        
        tool = SearchTool()
        
        with patch.object(tool, '_duckduckgo_search') as mock_search:
            mock_search.return_value = [
                {"title": "Result 1", "link": "http://example.com/1", "snippet": "First result"},
                {"title": "Result 2", "link": "http://example.com/2", "snippet": "Second result"},
            ]
            
            result = await tool.execute("web_search", {"query": "test query"})
            
            assert result["success"] is True
            assert len(result["results"]) == 2
    
    @pytest.mark.asyncio
    async def test_instant_answer_mock(self):
        """Test instant answer with mocked response."""
        from tools.search import SearchTool
        
        tool = SearchTool()
        
        with patch.object(tool, '_duckduckgo_instant') as mock_instant:
            mock_instant.return_value = {
                "answer": "Python is a programming language",
                "source": "Wikipedia"
            }
            
            result = await tool.execute("instant_answer", {"query": "what is python"})
            
            assert result["success"] is True
            assert "Python" in result["answer"]


class TestBrowserTool:
    """Tests for the browser tool."""
    
    @pytest.mark.asyncio
    async def test_browser_initialization(self):
        """Test browser tool can be initialized."""
        from tools.browser import BrowserTool
        
        tool = BrowserTool()
        
        assert tool.name == "browser"
        assert "open_url" in tool.get_actions()
    
    @pytest.mark.asyncio
    async def test_get_browser_actions(self):
        """Test getting browser actions."""
        from tools.browser import BrowserTool
        
        tool = BrowserTool()
        actions = tool.get_actions()
        
        expected_actions = [
            "open_url", "click", "type_text", "scroll",
            "screenshot", "get_content", "execute_js"
        ]
        
        for action in expected_actions:
            assert action in actions


class TestEmailTool:
    """Tests for the email tool."""
    
    def test_email_tool_actions(self):
        """Test email tool defines correct actions."""
        from tools.email import EmailTool
        
        tool = EmailTool()
        actions = tool.get_actions()
        
        assert "compose" in actions
        assert "compose_draft" in actions
        assert actions["compose"][1] == ActionCategory.CRITICAL
        assert actions["compose_draft"][1] == ActionCategory.MODERATE
    
    @pytest.mark.asyncio
    async def test_compose_draft_structure(self):
        """Test compose draft creates correct structure."""
        from tools.email import EmailTool
        
        tool = EmailTool()
        
        # Mock the browser tool
        with patch.object(tool, 'browser') as mock_browser:
            mock_browser.execute = AsyncMock(return_value={"success": True})
            
            result = await tool.execute("compose_draft", {
                "to": "test@example.com",
                "subject": "Test Subject",
                "body": "Test body",
                "provider": "gmail"
            })
            
            # Should attempt to open browser
            assert mock_browser.execute.called


class TestDocumentTool:
    """Tests for the document creation tool."""
    
    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    def test_document_tool_actions(self):
        """Test document tool defines correct actions."""
        from tools.document import DocumentTool
        
        tool = DocumentTool()
        actions = tool.get_actions()
        
        expected = ["create_excel", "create_word", "create_powerpoint", "create_pdf"]
        for action in expected:
            assert action in actions
    
    @pytest.mark.asyncio
    async def test_create_excel(self, temp_dir):
        """Test creating an Excel file."""
        from tools.document import DocumentTool
        
        tool = DocumentTool()
        output_path = Path(temp_dir) / "test.xlsx"
        
        result = await tool.execute("create_excel", {
            "path": str(output_path),
            "data": [
                ["Name", "Age", "City"],
                ["Alice", 30, "New York"],
                ["Bob", 25, "Los Angeles"]
            ],
            "sheet_name": "People"
        })
        
        assert result["success"] is True
        assert output_path.exists()
    
    @pytest.mark.asyncio
    async def test_create_csv(self, temp_dir):
        """Test creating a CSV file."""
        from tools.document import DocumentTool
        
        tool = DocumentTool()
        output_path = Path(temp_dir) / "test.csv"
        
        result = await tool.execute("create_csv", {
            "path": str(output_path),
            "data": [
                ["Col1", "Col2"],
                ["A", "B"],
                ["C", "D"]
            ]
        })
        
        assert result["success"] is True
        assert output_path.exists()
        
        # Verify content
        content = output_path.read_text()
        assert "Col1" in content
        assert "A" in content
    
    @pytest.mark.asyncio
    async def test_create_markdown(self, temp_dir):
        """Test creating a Markdown file."""
        from tools.document import DocumentTool
        
        tool = DocumentTool()
        output_path = Path(temp_dir) / "test.md"
        
        result = await tool.execute("create_markdown", {
            "path": str(output_path),
            "content": "# Hello\n\nThis is a test."
        })
        
        assert result["success"] is True
        assert output_path.exists()
        assert "# Hello" in output_path.read_text()


class TestToolIntegration:
    """Integration tests for tool combinations."""
    
    @pytest.fixture
    def registry(self):
        """Create a populated tool registry."""
        from tools import create_default_registry
        return create_default_registry()
    
    def test_all_tools_registered(self, registry):
        """Test all default tools are registered."""
        expected_tools = [
            "filesystem", "browser", "search",
            "shell", "email", "document"
        ]
        
        for tool_name in expected_tools:
            assert tool_name in registry.tools, f"Missing tool: {tool_name}"
    
    def test_tool_definitions_valid(self, registry):
        """Test tool definitions are valid for LLM."""
        definitions = registry.get_tool_definitions()
        
        for defn in definitions:
            assert "name" in defn
            assert "description" in defn
            assert len(defn["description"]) > 0


class TestActionCategories:
    """Tests for action category classification."""
    
    def test_filesystem_categories(self):
        """Test filesystem tool action categories."""
        from tools.filesystem import FileSystemTool
        
        tool = FileSystemTool()
        actions = tool.get_actions()
        
        # Read operations should be safe
        assert actions["read_file"][1] == ActionCategory.SAFE
        assert actions["list_directory"][1] == ActionCategory.SAFE
        
        # Write operations should be moderate
        assert actions["write_file"][1] == ActionCategory.MODERATE
        
        # Delete operations should be critical
        assert actions["delete_file"][1] == ActionCategory.CRITICAL
    
    def test_shell_categories(self):
        """Test shell tool action categories."""
        from tools.shell import ShellTool
        
        tool = ShellTool()
        actions = tool.get_actions()
        
        # All shell commands should be at least moderate
        for action, (_, category) in actions.items():
            assert category in [ActionCategory.MODERATE, ActionCategory.CRITICAL]
    
    def test_email_categories(self):
        """Test email tool action categories."""
        from tools.email import EmailTool
        
        tool = EmailTool()
        actions = tool.get_actions()
        
        # Sending email should be critical
        assert actions["send"][1] == ActionCategory.CRITICAL
        
        # Drafting should be moderate
        assert actions["compose_draft"][1] == ActionCategory.MODERATE


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
