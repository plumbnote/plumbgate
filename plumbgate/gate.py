"""Tool-boundary enforcement gate."""
from __future__ import annotations

import json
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
        """Evaluate and audit the decision without running anything."""
        decision = self.policy.evaluate(action, params)
        self.audit.record("decision", **decision.to_dict())
        return decision

    def wrap(self, tool_fn: Callable[..., Any], action: str) -> Callable[..., Any]:
        """Wrap a tool function with policy enforcement."""
        def wrapped(**kwargs: Any) -> Any:
            return self.execute(tool_fn, action, kwargs)
        return wrapped

    def guard(self, action: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: @gate.guard('action_name')"""
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            return self.wrap(fn, action)
        return decorator

    def execute(
        self,
        tool_fn: Callable[..., Any],
        action: str,
        params: dict[str, Any] | None = None,
        approval_id: str | None = None,
    ) -> Any:
        """Enforce the policy, then run ``tool_fn(**params)`` only if it permits the call.

        The decision comes from the policy alone. Nothing in ``params`` (including text
        written by a model) can change it. A ``request_approval`` call runs only with an
        ``approval_id`` that a human approved for exactly this action and these params;
        the approval is consumed *before* the tool runs, so it can never run twice. If the
        process dies in between, the approval is spent and the call must be requested again.
        """
        params = dict(params) if isinstance(params, dict) else params
        if isinstance(params, dict) and approval_id is None:
            approval_id = params.pop("approval_id", None)

        problem = _malformed(action, params)
        if problem:
            decision = Decision(str(action), "deny", f"malformed call: {problem}", self.policy.name, None)
            self.audit.record("decision", **decision.to_dict())
            self.audit.record("blocked", action=str(action), decision="deny", policy=self.policy.name, reason=decision.reason)
            raise Denied(decision)
        assert isinstance(params, dict)

        decision = self.policy.evaluate(action, params)
        self.audit.record("decision", **decision.to_dict())

        if decision.decision == "deny":
            self.audit.record("blocked", action=action, decision="deny", policy=self.policy.name, params=params, reason=decision.reason)
            raise Denied(decision)

        request_id = None
        if decision.decision == "request_approval":
            if approval_id is None:
                request = self.queue.submit(action, params, self.policy.name)
                self.audit.record("approval_requested", action=action, policy=self.policy.name, params=params, request_id=request.id)
                raise ApprovalRequired(request.id)
            try:
                if not isinstance(approval_id, str):
                    raise ApprovalError("approval id must be a string")
                self.queue.consume(approval_id, action, params)
            except ApprovalError as e:
                self.audit.record("blocked", action=action, decision="request_approval", policy=self.policy.name, params=params, request_id=str(approval_id), reason=str(e))
                raise Denied(decision) from e
            request_id = approval_id
            self.audit.record("approval_consumed", action=action, policy=self.policy.name, params=params, request_id=request_id)
        elif decision.decision != "allow":  # unknown decision value: fail closed
            self.audit.record("blocked", action=action, decision="deny", policy=self.policy.name, params=params, reason=f"unknown decision {decision.decision!r}")
            raise Denied(decision)

        extra = {"request_id": request_id} if request_id else {}
        try:
            result = tool_fn(**params)
        except Exception as e:
            self.audit.record("executed", action=action, decision=decision.decision, policy=self.policy.name, params=params, outcome="error", reason=str(e), **extra)
            raise
        self.audit.record("executed", action=action, decision=decision.decision, policy=self.policy.name, params=params, outcome="success", **extra)
        return result

    _execute = execute  # kept for callers of the pre-1.2 private name


def _malformed(action: Any, params: Any) -> str | None:
    """Reject calls that cannot be evaluated, fingerprinted and audited unambiguously."""
    if not isinstance(action, str) or not action:
        return "action must be a non-empty string"
    if not isinstance(params, dict):
        return "params must be an object"
    if not all(isinstance(k, str) for k in params):
        return "parameter names must be strings"
    try:
        json.dumps(params, allow_nan=False)
    except (TypeError, ValueError) as e:
        return f"params are not valid JSON data ({e})"
    return None
