"""
Local Coworker - Safety Layer
Lightweight security controls for the trusted desktop agent
"""

from safety.classifier import (
    ActionClassifier,
    get_classifier,
)
from safety.gate import (
    ApprovalGate,
    SafeDefaultsEnforcer,
    get_approval_gate,
    get_safe_defaults,
)

__all__ = [
    "ActionClassifier",
    "get_classifier",
    "ApprovalGate",
    "SafeDefaultsEnforcer",
    "get_approval_gate",
    "get_safe_defaults",
]
