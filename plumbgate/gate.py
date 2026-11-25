"""Tool-boundary enforcement gate."""
from __future__ import annotations

from typing import Any, Callable

from .approvals import ApprovalError, ApprovalQueue
from .audit import AuditLog
from .policy import Decision, Policy


class Denied(Exception):
    """Raised when an action is denied by policy."""
    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        super().__init__(f"{decision.action} denied: {decision.reason}")


class ApprovalRequired(Exception):
    """Raised when an action requires approval."""
    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        super().__init__(f"approval required: {request_id}")


class Gate:
    """Enforces policy decisions at tool boundaries."""

    def __init__(self, policy: Policy, queue: ApprovalQueue, audit: AuditLog) -> None:
        self.policy = policy
        self.queue = queue
        self.audit = audit

    def check(self, action: str, params: dict[str, Any] | None = None) -> Decision:
        """Dry-run: evaluate action without side effects (except audit)."""
        params = params or {}
        decision = self.policy.evaluate(action, params)
        self.audit.record("decision", **decision.to_dict())
        return decision

    def wrap(self, tool_fn: Callable[..., Any], action: str) -> Callable[..., Any]:
        """Wrap a tool function with policy enforcement."""
        def wrapped(**kwargs: Any) -> Any:
            return self._execute(tool_fn, action, kwargs)
        return wrapped

    def guard(self, action: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: @gate.guard('action_name')"""
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            return self.wrap(fn, action)
        return decorator

    def _execute(self, tool_fn: Callable[..., Any], action: str, params: dict[str, Any]) -> Any:
        decision = self.policy.evaluate(action, params)
        self.audit.record("decision", **decision.to_dict())

        if decision.decision == "allow":
            try:
                result = tool_fn(**params)
                self.audit.record("executed", action=action, decision="allow", policy=self.policy.name, params=params, outcome="success")
                return result
            except Exception as e:
                self.audit.record("executed", action=action, decision="allow", policy=self.policy.name, params=params, outcome="error", reason=str(e))
                raise

        elif decision.decision == "deny":
            self.audit.record("blocked", action=action, decision="deny", policy=self.policy.name, params=params, reason=decision.reason)
            raise Denied(decision)

        elif decision.decision == "request_approval":
            approval_id = params.pop("approval_id", None)
            if approval_id is None:
                # Submit new approval request
                request = self.queue.submit(action, params, self.policy.name)
                self.audit.record("approval_requested", action=action, policy=self.policy.name, params=params, request_id=request.id)
                raise ApprovalRequired(request.id)

            # Try to consume existing approval
            try:
                self.queue.consume(approval_id, action, params)
                self.audit.record("approval_approved", action=action, policy=self.policy.name, params=params, request_id=approval_id)
                try:
                    result = tool_fn(**params)
                    self.audit.record("executed", action=action, decision="request_approval", policy=self.policy.name, params=params, request_id=approval_id, outcome="success")
                    return result
                except Exception as e:
                    self.audit.record("executed", action=action, decision="request_approval", policy=self.policy.name, params=params, request_id=approval_id, outcome="error", reason=str(e))
                    raise
            except ApprovalError as e:
                self.audit.record("blocked", action=action, decision="request_approval", policy=self.policy.name, params=params, request_id=approval_id, reason=str(e))
                raise Denied(decision) from e

        # Should never reach here
        raise RuntimeError(f"unknown decision: {decision.decision}")