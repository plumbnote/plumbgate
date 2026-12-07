"""PlumbGate — Approval policy for agent tool calls."""
from __future__ import annotations

from pathlib import Path

from .approvals import ApprovalError, ApprovalQueue, Request
from .audit import AuditLog, AuditVerification, export_entries
from .gate import ApprovalRequired, Denied, Gate
from .paths import (
    audit_path,
    default_data_dir,
    ensure_data_dir,
    policies_dir,
    queue_path,
    settings_path,
)
from .policy import (
    ALLOW,
    DENY,
    REQUEST_APPROVAL,
    CaseResult,
    Decision,
    Policy,
    PolicyError,
    ValidationIssue,
    run_cases,
    run_tests,
    validate_policy_dict,
)
from .providers import ProviderInfo, load_provider_metadata
from .risk import Risk, assess

__version__ = "1.2.0"

__all__ = [
    "__version__",
    "Policy",
    "load_policy",
    "Decision",
    "ValidationIssue",
    "validate_policy_dict",
    "ApprovalQueue",
    "AuditLog",
    "export_entries",
    "Gate",
    "ApprovalRequired",
    "Denied",
    "PolicyError",
    "ApprovalError",
    "Request",
    "AuditVerification",
    "CaseResult",
    "run_cases",
    "run_tests",
    "Risk",
    "assess",
    "ProviderInfo",
    "load_provider_metadata",
    "default_data_dir",
    "policies_dir",
    "queue_path",
    "audit_path",
    "settings_path",
    "ensure_data_dir",
    "ALLOW",
    "DENY",
    "REQUEST_APPROVAL",
]


def load_policy(path: str | Path) -> Policy:
    """Load a policy from a JSON file."""
    return Policy.load(path)
