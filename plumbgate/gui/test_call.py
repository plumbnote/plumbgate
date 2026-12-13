"""Send one real call through the gate, so a reviewer can try the Approval Queue from the app.

The call goes through ``Gate.execute`` with the real queue and audit log, exactly like an agent's
call: the policy decides, a ``request_approval`` call is queued and audited, a denied one is
audited as blocked. The "tool" behind it does nothing, and the call carries ``test_call: true``
(bound, so the policy never sees it) so reviewers can tell it from an agent's request.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from plumbgate.gate import ApprovalRequired, Denied, Gate
from plumbgate.policy import Policy
from plumbgate.templates import get_template

TEST_FIELD = "test_call"
# The queue's own example: the Support Refunds template holds a refund for a reviewer.
EXAMPLE_TEMPLATE = "support-refunds"
EXAMPLE_ACTION = "refund_order"
EXAMPLE_PARAMS = {"order_id": "TEST-1001", "amount": 40}


@dataclass(frozen=True)
class TestCallResult:
    decision: str
    reason: str
    request_id: str | None = None

    def summary(self) -> str:
        if self.decision == "request_approval":
            return (f"Test call sent through the gate and held for approval: it is waiting in the "
                    f"Approval Queue (request {self.request_id}).")
        if self.decision == "deny":
            return f"Test call sent through the gate and denied: {self.reason}. See the Audit Trail."
        return "Test call sent through the gate and allowed; its test tool did nothing. See the Audit Trail."


def _noop(**_params: Any) -> None:
    return None


def send_test_call(ctx, policy: Policy, action: str, params: dict[str, Any]) -> TestCallResult:
    """Run ``action(params)`` through a real Gate on ``ctx``'s queue and audit log."""
    gate = Gate(policy, ctx.make_queue(), ctx.make_audit())
    try:
        gate.execute(_noop, action, params, bind={TEST_FIELD: True})
    except ApprovalRequired as held:
        return TestCallResult("request_approval", "needs a reviewer", held.request_id)
    except Denied as denied:
        return TestCallResult("deny", denied.decision.reason)
    return TestCallResult("allow", "allowed by policy")


def send_example_call(ctx) -> TestCallResult:
    """The empty queue's button: a refund under the Support Refunds template, which needs approval."""
    policy = Policy.from_dict(get_template(EXAMPLE_TEMPLATE).policy_copy(), source=f"template:{EXAMPLE_TEMPLATE}")
    return send_test_call(ctx, policy, EXAMPLE_ACTION, dict(EXAMPLE_PARAMS))
