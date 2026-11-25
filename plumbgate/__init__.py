"""PlumbGate — Approval policy for agent tool calls."""
from __future__ import annotations

from .approvals import ApprovalError, ApprovalQueue, Request
from .audit import AuditLog
from .gate import ApprovalRequired, Denied, Gate
from .policy import (
    ALLOW,
    DENY,
    REQUEST_APPROVAL,
    CaseResult,
    Decision,
    Policy,
    PolicyError,
    run_tests,
)

__all__ = [
    "Policy",
    "load_policy",
    "Decision",
    "ApprovalQueue",
    "AuditLog",
    "Gate",
    "ApprovalRequired",
    "Denied",
    "PolicyError",
    "ApprovalError",
    "Request",
    "CaseResult",
    "run_tests",
    "ALLOW",
    "DENY",
    "REQUEST_APPROVAL",
]


def load_policy(path: str | Path) -> Policy:
    """Load a policy from a JSON file."""
    return Policy.load(path)