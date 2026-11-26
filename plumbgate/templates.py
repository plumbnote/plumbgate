"""Built-in starter policies (stdlib only). Every template is a valid default-deny policy."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Template:
    id: str
    title: str
    description: str
    policy: dict[str, Any]
    cases: list[dict[str, Any]]

    def policy_copy(self) -> dict[str, Any]:
        return copy.deepcopy(self.policy)

    def cases_copy(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.cases)


def _rule(action: str, decision: str, reason: str | None = None, match: dict | None = None) -> dict:
    rule: dict[str, Any] = {"action": action, "decision": decision}
    if reason:
        rule["reason"] = reason
    if match:
        rule["match"] = match
    return rule


_TEMPLATES = (
    Template(
        id="support-refunds",
        title="Support Refunds",
        description=(
            "A customer-support agent may look orders up, needs a human to approve refunds, "
            "and can never delete orders."
        ),
        policy={
            "name": "support-refunds",
            "default": "deny",
            "rules": [
                _rule("read_order", "allow"),
                _rule("lookup_customer", "allow"),
                _rule("refund_order", "request_approval", "refunds need review"),
                _rule("issue_credit", "request_approval", "credits need review"),
                _rule("delete_order", "deny", "orders are never deleted by agents"),
            ],
        },
        cases=[
            {"action": "read_order", "params": {}, "expect": "allow"},
            {"action": "refund_order", "params": {"order_id": "A1", "amount": 5}, "expect": "request_approval"},
            {"action": "delete_order", "params": {}, "expect": "deny"},
            {"action": "unlisted_action", "params": {}, "expect": "deny"},
        ],
    ),
    Template(
        id="infra-guardrails",
        title="Infra Guardrails",
        description=(
            "An ops agent may read logs and metrics, needs approval to restart, scale, or deploy, "
            "and may never destroy data or infrastructure."
        ),
        policy={
            "name": "infra-guardrails",
            "default": "deny",
            "rules": [
                _rule("read_logs", "allow"),
                _rule("get_metrics", "allow"),
                _rule("deploy", "request_approval", "production deploys need review", {"env": "production"}),
                _rule("deploy", "allow", "staging deploys are routine", {"env": "staging"}),
                _rule("restart_service", "request_approval", "restarts can cause downtime"),
                _rule("scale_service", "request_approval", "scaling changes cost"),
                _rule("drop_table", "deny", "destructive database change"),
                _rule("delete_database", "deny", "destructive database change"),
                _rule("terminate_instance", "deny", "destroys infrastructure"),
            ],
        },
        cases=[
            {"action": "read_logs", "params": {}, "expect": "allow"},
            {"action": "deploy", "params": {"env": "staging"}, "expect": "allow"},
            {"action": "deploy", "params": {"env": "production"}, "expect": "request_approval"},
            {"action": "deploy", "params": {"env": "dev"}, "expect": "deny"},
            {"action": "drop_table", "params": {"table": "users"}, "expect": "deny"},
        ],
    ),
    Template(
        id="data-export",
        title="Data Export",
        description=(
            "A data agent may read reports and export aggregates freely; exporting customer or "
            "personal data needs approval, and bulk PII dumps are denied."
        ),
        policy={
            "name": "data-export",
            "default": "deny",
            "rules": [
                _rule("read_report", "allow"),
                _rule("export_csv", "allow", "aggregate data only", {"scope": "aggregate"}),
                _rule("export_csv", "request_approval", "row-level export needs review", {"scope": "rows"}),
                _rule("export_customer_data", "request_approval", "personal data needs review"),
                _rule("export_pii_dump", "deny", "bulk personal data dumps are not allowed"),
                _rule("delete_export", "deny"),
            ],
        },
        cases=[
            {"action": "read_report", "params": {}, "expect": "allow"},
            {"action": "export_csv", "params": {"scope": "aggregate"}, "expect": "allow"},
            {"action": "export_csv", "params": {"scope": "rows"}, "expect": "request_approval"},
            {"action": "export_pii_dump", "params": {}, "expect": "deny"},
            {"action": "export_csv", "params": {}, "expect": "deny"},
        ],
    ),
)


def list_templates() -> list[Template]:
    return list(_TEMPLATES)


def get_template(template_id: str) -> Template:
    for template in _TEMPLATES:
        if template.id == template_id:
            return template
    raise KeyError(f"unknown template: {template_id}")
