"""Tool-boundary enforcement gate."""
from __future__ import annotations

import json
import sys
from typing import Any, Callable

from .approvals import ApprovalError, ApprovalQueue, redacted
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

    def __init__(self, policy: Policy, queue: ApprovalQueue, audit: AuditLog, redact: Any = ()) -> None:
        """``redact``: parameter names whose values are never written to the audit log or the
        queue file (stored as "[redacted]"). Approvals still bind to the real values."""
        self.policy = policy
        self.queue = queue
        self.audit = audit
        self.redact = frozenset([redact] if isinstance(redact, str) else redact)

    def check(self, action: str, params: dict[str, Any] | None = None) -> Decision:
        """Evaluate and audit the decision without running anything."""
        decision = self.policy.evaluate(action, params)
        self.audit.record("decision", **decision.to_dict())
        return decision

    def wrap(self, tool_fn: Callable[..., Any], action: str) -> Callable[..., Any]:
        """Wrap a tool function with policy enforcement. The wrapper takes ``approval_id=`` as a keyword."""
        def wrapped(*, approval_id: str | None = None, **kwargs: Any) -> Any:
            return self.execute(tool_fn, action, kwargs, approval_id=approval_id)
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
        bind: dict[str, Any] | None = None,
    ) -> Any:
        """Enforce the policy, then run ``tool_fn(**params)`` only if it permits the call.

        The decision comes from the policy alone. Nothing in ``params`` (including text
        written by a model) can change it. A ``request_approval`` call runs only with an
        ``approval_id`` that a human approved for exactly this action and these params;
        the approval is consumed *before* the tool runs, so it can never run twice. If the
        process dies in between, the approval is spent and the call must be requested again.

        ``bind`` adds fields the policy does not evaluate but that the approval, the queue entry
        and the audit log are bound to, and that ``tool_fn`` receives (``plumbgate run`` binds the
        command line as ``argv``). ``approval_id`` is reserved: params that contain it are denied.

        If the tool ran but its ``executed`` audit entry cannot be written, the result is still
        returned (with a warning on stderr), so a caller never retries a side effect that happened.
        """
        problem = _malformed(action, params)
        if not problem and "approval_id" in params:
            problem = "'approval_id' is reserved by PlumbGate; pass it as the approval_id argument"
        if not problem and bind:
            overlap = sorted(set(bind) & set(params))
            problem = f"bound field(s) {overlap} clash with params" if overlap else _malformed(action, bind)
        if problem:
            decision = Decision(str(action), "deny", f"malformed call: {problem}", self.policy.name, None)
            self.audit.record("decision", **decision.to_dict())
            self.audit.record("blocked", action=str(action), decision="deny", policy=self.policy.name, reason=decision.reason)
            raise Denied(decision)
        assert isinstance(params, dict)
        evaluated = dict(params)
        params = {**evaluated, **bind} if bind else evaluated  # what is approved, audited and run
        shown = redacted(params, self.redact)  # what is written to disk

        decision = self.policy.evaluate(action, evaluated)
        self.audit.record("decision", **decision.to_dict())

        if decision.decision == "deny":
            self.audit.record("blocked", action=action, decision="deny", policy=self.policy.name, params=shown, reason=decision.reason)
            raise Denied(decision)

        request_id = None
        if decision.decision == "request_approval":
            if approval_id is None:
                request = self.queue.submit(action, params, self.policy.name, reason=decision.reason, redact=self.redact)
                self.audit.record("approval_requested", action=action, policy=self.policy.name, params=shown, request_id=request.id)
                raise ApprovalRequired(request.id)
            try:
                if not isinstance(approval_id, str):
                    raise ApprovalError("approval id must be a string")
                self.queue.consume(approval_id, action, params)
            except ApprovalError as e:
                self.audit.record("blocked", action=action, decision="request_approval", policy=self.policy.name, params=shown, request_id=str(approval_id), reason=str(e))
                raise Denied(decision) from e
            request_id = approval_id
            self.audit.record("approval_consumed", action=action, policy=self.policy.name, params=shown, request_id=request_id)
        elif decision.decision != "allow":  # unknown decision value: fail closed
            self.audit.record("blocked", action=action, decision="deny", policy=self.policy.name, params=shown, reason=f"unknown decision {decision.decision!r}")
            raise Denied(decision)

        extra = {"request_id": request_id} if request_id else {}
        fields = dict(action=action, decision=decision.decision, policy=self.policy.name, params=shown, **extra)
        try:
            result = tool_fn(**params)
        except BaseException as e:  # Ctrl-C too: the approval is spent and the tool may have half-run
            outcome = "error" if isinstance(e, Exception) else "interrupted"
            self._record_executed(fields, outcome=outcome, reason=str(e) or type(e).__name__)
            raise
        self._record_executed(fields, outcome="success")
        return result

    def _record_executed(self, fields: dict[str, Any], **outcome: Any) -> None:
        """The tool already ran: an audit failure must not surface as an error a caller would retry."""
        try:
            self.audit.record("executed", **fields, **outcome)
        except OSError as e:  # includes LockTimeout
            print(f"plumbgate: WARNING: {fields['action']} ran but its audit entry was not written ({e})",
                  file=sys.stderr)


MAX_PARAM_DEPTH = 100


def _malformed(action: Any, params: Any) -> str | None:
    """Reject calls that cannot be evaluated, fingerprinted and audited unambiguously."""
    if not isinstance(action, str) or not action:
        return "action must be a non-empty string"
    if not isinstance(params, dict):
        return "params must be an object"
    if not all(isinstance(k, str) for k in params):
        return "parameter names must be strings"
    # Checked without recursion: deeper data makes json/hashing raise RecursionError mid-call.
    stack = [(params, 1)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_PARAM_DEPTH:
            return f"params are nested deeper than {MAX_PARAM_DEPTH} levels"
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, (list, tuple)):
            stack.extend((v, depth + 1) for v in value)
    try:
        json.dumps(params, allow_nan=False)
    except (TypeError, ValueError) as e:
        return f"params are not valid JSON data ({e})"
    return None
