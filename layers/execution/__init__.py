"""
Execution Layer
===============
Provides execution capabilities via Goose AI agent.

Flow: LangGraph → GooseExecutor → Goose CLI → Result → Critic

Primary executor: GooseExecutor (delegates to Block's Goose)
Fallback: DesktopController (PyAutoGUI for simple automation)
"""

from layers.execution.goose import (
    GooseExecutor,
    GooseTask,
    GooseResult,
    GooseToolBridge,
    GooseProvider,
    create_goose_executor,
    create_goose_bridge,
    execute_via_goose,
)
from layers.execution.desktop import (
    DesktopResult,
    DesktopController,
    DesktopAutomation
)

__all__ = [
    # Primary - Goose (the EXECUTION engine)
    "GooseExecutor",
    "GooseTask",
    "GooseResult",
    "GooseToolBridge",
    "GooseProvider",
    "create_goose_executor",
    "create_goose_bridge",
    "execute_via_goose",
    # Fallback - PyAutoGUI
    "DesktopResult",
    "DesktopController",
    "DesktopAutomation",
]
