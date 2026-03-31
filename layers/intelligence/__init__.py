"""
Local Coworker - Intelligence Layer
LLM integration with Ollama
"""

from layers.intelligence.ollama import (
    OllamaClient,
    get_ollama_client,
    shutdown_ollama_client,
)
from layers.intelligence.prompts import (
    build_system_prompt,
    build_chat_messages,
    format_tool_result,
    SYSTEM_PROMPT_MAIN,
    SYSTEM_PROMPT_PLANNER,
    SYSTEM_PROMPT_EXECUTOR,
    SYSTEM_PROMPT_CRITIC,
    SYSTEM_PROMPT_ROUTER,
    TOOL_DESCRIPTIONS,
)

__all__ = [
    "OllamaClient",
    "get_ollama_client",
    "shutdown_ollama_client",
    "build_system_prompt",
    "build_chat_messages",
    "format_tool_result",
    "SYSTEM_PROMPT_MAIN",
    "SYSTEM_PROMPT_PLANNER",
    "SYSTEM_PROMPT_EXECUTOR",
    "SYSTEM_PROMPT_CRITIC",
    "SYSTEM_PROMPT_ROUTER",
    "TOOL_DESCRIPTIONS",
]
