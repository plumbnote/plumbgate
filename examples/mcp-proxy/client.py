"""Drive `plumbgate mcp-proxy` in front of orders_server.py like an MCP client would.

    python examples/mcp-proxy/client.py

Starts the real proxy (queue and audit log in a temporary folder), sends tool calls, approves the
held refund as a SIMULATED reviewer with `plumbgate approvals approve`, then sends the refund again.
Checks every answer and exits 1 if one is not what the policy says.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="plumbgate-mcp-proxy-"))
    queue, audit = tmp / "queue.json", tmp / "audit.jsonl"
    data = ["--queue", str(queue), "--audit", str(audit)]
    proxy = subprocess.Popen(
        [sys.executable, "-m", "plumbgate", "mcp-proxy", "--policy", str(HERE / "policy.json"), *data,
         "--", sys.executable, str(HERE / "orders_server.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    ids = iter(range(1, 100))

    def send(method: str, params: dict) -> dict:
        proxy.stdin.write(json.dumps({"jsonrpc": "2.0", "id": next(ids), "method": method, "params": params}) + "\n")
        proxy.stdin.flush()
        return json.loads(proxy.stdout.readline())["result"]

    def call(name: str, arguments: dict) -> tuple[bool, str]:
        result = send("tools/call", {"name": name, "arguments": arguments})
        return result.get("isError", False), result["content"][0]["text"]

    failures = 0

    def expect(label: str, ok: bool, text: str) -> None:
        nonlocal failures
        failures += not ok
        print(f"[{'ok ' if ok else 'BAD'}] {label}\n       {text}")

    send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "example", "version": "1"}})
    error, text = call("read_order", {"order_id": "A-1001"})
    expect("read_order is allowed and reaches the server", not error and "orders server ran" in text, text)
    refund = {"order_id": "A-1001", "amount": 40}
    error, text = call("refund_order", refund)
    held = re.search(r"request ([0-9a-f]{32})", text)
    expect("refund_order is held for a human", error and held is not None, text)
    error, text = call("delete_order", {"order_id": "A-1001"})
    expect("delete_order is denied and never reaches the server", error and "never delete" in text, text)
    if held:
        subprocess.run([sys.executable, "-m", "plumbgate", "approvals", *data, "approve", held.group(1),
                        "--reviewer", "dana (simulated)"], check=True, stdout=subprocess.DEVNULL)
        print(f"      dana (simulated reviewer) approved {held.group(1)}")
        error, text = call("refund_order", refund)
        expect("the identical refund now runs once", not error and "orders server ran refund_order" in text, text)
        error, text = call("refund_order", refund)
        expect("sending it again is held again (the approval was used)", error, text)
    proxy.stdin.close()
    proxy.wait(timeout=10)
    print(f"\naudit log: {audit}")
    print("example passed" if not failures else f"example FAILED: {failures} unexpected answer(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
