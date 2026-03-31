"""
Local Coworker - Core Configuration
Central configuration management for the entire system
"""

import os
from pathlib import Path
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
import yaml


class OllamaConfig(BaseModel):
    """Ollama LLM configuration"""
    base_url: str = "http://localhost:11434"
    primary_model: str = "qwen2.5-coder:7b"
    fallback_model: str = "llama3.2:3b"
    embedding_model: str = "nomic-embed-text"
    timeout: int = 120
    max_retries: int = 3
    temperature: float = 0.7
    context_window: int = 32768


class ChromaConfig(BaseModel):
    """ChromaDB configuration"""
    persist_directory: str = str(Path.home() / ".local-coworker" / "chroma")
    collection_tasks: str = "tasks"
    collection_documents: str = "documents"
    collection_preferences: str = "preferences"
    collection_context: str = "context"


class SafetyConfig(BaseModel):
    """Safety controls configuration"""
    enable_approval_gate: bool = True
    approval_timeout: int = 300  # seconds
    safe_actions: List[str] = Field(default_factory=lambda: [
        "read_file", "list_directory", "search_web", "open_browser",
        "get_context", "query_memory", "generate_text"
    ])
    moderate_actions: List[str] = Field(default_factory=lambda: [
        "create_file", "write_file", "browser_fill_form", 
        "create_document", "copy_file", "move_file"
    ])
    critical_actions: List[str] = Field(default_factory=lambda: [
        "send_email", "delete_file", "delete_directory",
        "bulk_operation", "external_api_call", "system_command"
    ])
    blocked_actions: List[str] = Field(default_factory=lambda: [
        "execute_unknown_command", "access_system_files",
        "modify_system_settings", "access_blocked_domain"
    ])
    blocked_domains: List[str] = Field(default_factory=lambda: [
        "malware", "phishing", "suspicious"
    ])
    allowed_file_extensions: List[str] = Field(default_factory=lambda: [
        ".txt", ".md", ".json", ".yaml", ".csv", ".xlsx", ".docx",
        ".pptx", ".pdf", ".html", ".py", ".js", ".ts", ".sh"
    ])
    max_retries: int = 1
    auto_draft_mode: bool = True  # Draft instead of send


class ServerConfig(BaseModel):
    """Server configuration"""
    host: str = "127.0.0.1"
    port: int = 8765
    websocket_path: str = "/ws"
    api_prefix: str = "/api/v1"
    cors_origins: List[str] = Field(default_factory=lambda: ["*"])
    debug: bool = False


class GooseConfig(BaseModel):
    """Goose desktop automation configuration"""
    enable: bool = True
    screenshot_dir: str = str(Path.home() / ".local-coworker" / "screenshots")
    browser: str = "chromium"  # chromium, firefox, webkit
    headless: bool = False
    slow_mo: int = 100  # Milliseconds between actions
    timeout: int = 30000  # Action timeout in ms


class Settings(BaseSettings):
    """Main application settings"""
    
    # Application metadata
    app_name: str = "Local Coworker"
    app_version: str = "1.0.0"
    environment: str = "development"
    
    # Directory paths
    base_dir: Path = Path.home() / ".local-coworker"
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".local-coworker" / "data")
    logs_dir: Path = Field(default_factory=lambda: Path.home() / ".local-coworker" / "logs")
    temp_dir: Path = Field(default_factory=lambda: Path.home() / ".local-coworker" / "temp")
    
    # Component configurations
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    chroma: ChromaConfig = Field(default_factory=ChromaConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    goose: GooseConfig = Field(default_factory=GooseConfig)
    
    # Logging
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    class Config:
        env_prefix = "LOCALCOWORKER_"
        env_file = ".env"
        env_nested_delimiter = "__"
        extra = "ignore"
    
    def model_post_init(self, __context: Any) -> None:
        """Ensure directories exist after initialization"""
        for dir_path in [self.base_dir, self.data_dir, self.logs_dir, self.temp_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)
        
        # Ensure Chroma directory exists
        Path(self.chroma.persist_directory).mkdir(parents=True, exist_ok=True)
        
        # Ensure screenshot directory exists
        Path(self.goose.screenshot_dir).mkdir(parents=True, exist_ok=True)


def load_settings(config_path: Optional[str] = None) -> Settings:
    """Load settings from YAML file or defaults"""
    if config_path and Path(config_path).exists():
        with open(config_path, 'r') as f:
            config_data = yaml.safe_load(f)
        return Settings(**config_data)
    
    # Check default config location
    default_config = Path.home() / ".local-coworker" / "config" / "settings.yaml"
    if default_config.exists():
        with open(default_config, 'r') as f:
            config_data = yaml.safe_load(f)
        return Settings(**config_data)
    
    return Settings()


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get global settings instance (singleton)"""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def reset_settings() -> None:
    """Reset settings (useful for testing)"""
    global _settings
    _settings = None
