"""
Configuration Package
=====================
Load and manage configuration settings.
"""

from pathlib import Path
import yaml


def load_yaml_config(filename: str) -> dict:
    """Load a YAML configuration file."""
    config_paths = [
        Path.home() / ".local-coworker" / "config" / filename,
        Path(__file__).parent / filename,
    ]
    
    for path in config_paths:
        if path.exists():
            with open(path) as f:
                return yaml.safe_load(f)
    
    return {}


def get_settings() -> dict:
    """Get the settings configuration."""
    return load_yaml_config("settings.yaml")


def get_prompts() -> dict:
    """Get the prompts configuration."""
    return load_yaml_config("prompts.yaml")
