"""Integration pattern: put the Gate inside your agent's tool dispatcher.

    python examples/agent-tool-loop/agent_tool_loop.py

`dispatch()` is the only place tools run. It is what you call from your agent loop for each
tool call the model emits (OpenAI / Anthropic / LangChain style: a tool name plus a JSON
arguments object). The model only ever sees the returned text; it cannot influence the
decision. The model here is SIMULATED by a fixed list of tool calls, and the tools are stubs.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # run from a checkout without installing

from plumbgate import ApprovalQueue, ApprovalRequired, AuditLog, Denied, Gate, Policy  # noqa: E402

POLICY = Policy.from_dict({
    "name": "example",
    "default": "deny",
    "rules": [
        {"action": "search_docs", "decision": "allow", "params": {"query": {"type": "string", "max_length": 200}}},
        {"action": "send_email", "decision": "request_approval",
         "params": {"to": {"type": "string", "pattern": r"[^@\s]+@example\.com"}, "body": {"type": "string"}}},
    ],
})

# Your real tool implementations go here. These are stubs.
TOOLS = {
    "search_docs": lambda query: f"(stub) 3 results for {query!r}",
    "send_email": lambda to, body: f"(stub) email sent to {to}",
}


def dispatch(gate: Gate, name: str, arguments: dict, approvals: dict) -> str:
    """Run one model tool call through the gate. Returns the tool result text for the model."""
    tool = TOOLS.get(name, lambda **_: None)  # unknown names are denied by policy before this runs
    key = (name, repr(sorted(arguments.items()))) if isinstance(arguments, dict) else None
    request_id = approvals.get(key)
    if request_id and gate.queue.get(request_id).status == "pending":
        return f"NOT EXECUTED: still waiting for human approval (request {request_id})."
    try:
        result = str(gate.execute(tool, name, arguments, approval_id=request_id))
        approvals.pop(key, None)  # an approval is single-use
        return result
    except ApprovalRequired as held:
        approvals[key] = held.request_id  # remember it so a retry of the same call can use it
        return f"NOT EXECUTED: waiting for human approval (request {held.request_id}). Try again later."
    except Denied as denied:
        approvals.pop(key, None)  # a spent, rejected or expired approval is forgotten; ask again next time
        return f"NOT EXECUTED: {denied.__cause__ or denied.decision.reason or 'denied by policy'}"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        queue = ApprovalQueue(Path(tmp) / "queue.json")
        gate = Gate(POLICY, queue, AuditLog(Path(tmp) / "audit.jsonl"))
        approvals: dict = {}
        email = {"to": "customer@example.com", "body": "Your refund is on its way."}

        results = [
            dispatch(gate, "search_docs", {"query": "refund policy"}, approvals),
            dispatch(gate, "send_email", email, approvals),
            dispatch(gate, "send_email", email, approvals),  # model retries too early
            dispatch(gate, "drop_database", {}, approvals),
        ]
        # A human approves in the desktop app or with `plumbgate approvals approve <id> --reviewer ...`.
        queue.approve(queue.list("pending")[0].id, "reviewer (simulated)")
        results.append(dispatch(gate, "send_email", email, approvals))
        results.append(dispatch(gate, "send_email", email, approvals))  # a second send needs a new approval

        for line in results:
            print(line)
        expected = ["(stub) 3", "NOT EXECUTED: waiting", "NOT EXECUTED: still waiting", "NOT EXECUTED: no rule",
                    "(stub) email sent", "NOT EXECUTED: waiting"]
        return 0 if all(r.startswith(e) for r, e in zip(results, expected)) else 1


if __name__ == "__main__":
    sys.exit(main())
