"""Stdio MCP gateway: `plumbgate mcp-proxy --policy P --queue Q --audit A -- <mcp server command>`.

Sits between an MCP client and a stdio MCP server (newline-delimited JSON-RPC). Default deny:

- ``tools/call``: gated with the tool name as the action and ``arguments`` as the params.
- Passed through ungated: the methods in ``PASSTHROUGH`` (handshake, ping, list methods),
  notifications (``notifications/*`` without an ``id``) and responses to requests the server sent.
- Any other method sent without an ``id`` is dropped (not forwarded, not queued).
- Every other request (``resources/read``, ``prompts/get``, ``completion/complete``, ...) is
  gated with the method name as the action and its ``params`` as the params. A policy that
  has no rule for it denies it, so data a server exposes as resources or prompts is not
  readable until the policy allows it.

- allow: forwarded to the server.
- deny: answered with an ``isError`` tool result; the server never sees the call.
- request_approval: held. The client gets an ``isError`` result with the request id. Once a
  human approves it, sending the *identical* call again consumes the approval and forwards it.

The server receives exactly the arguments the policy evaluated. ``approval_id`` is reserved
by the Gate, so a call whose arguments contain it is refused (approvals are matched by
fingerprint and never travel in tool arguments). If the queue or audit log cannot be used,
the client gets an ``isError`` result and the proxy keeps running.

Fail closed: lines that are not a single well-formed JSON-RPC object (bad JSON, duplicate
keys, batches) are answered with an error and never forwarded, and the server receives the
re-serialized message that was evaluated, never the raw bytes.

shortcut: "executed / success" in the audit log means "forwarded to the server"; the server's
own result is not inspected. Upgrade if tool outcomes must be audited.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from typing import Any, BinaryIO, Callable

from .approvals import ApprovalError, fingerprint
from .gate import ApprovalRequired, Denied, Gate


PASSTHROUGH = frozenset({
    "initialize", "ping", "tools/list", "resources/list", "resources/templates/list", "prompts/list",
})


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate keys")  # parsers disagree on which one wins
    return dict(pairs)


def _tool_error(msg: dict[str, Any], text: str) -> dict[str, Any] | None:
    if "id" not in msg:
        return None  # a notification gets no reply; it is simply not forwarded
    if msg.get("method") != "tools/call":  # other gated methods have no tool-result shape
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32001, "message": text}}
    return {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": text}], "isError": True}}


def _forward_raw(msg: dict[str, Any], forward: Callable[[bytes], None]) -> None:
    forward(json.dumps(msg, separators=(",", ":")).encode("utf-8") + b"\n")


def handle_line(gate: Gate, line: bytes, forward: Callable[[bytes], None]) -> dict[str, Any] | None:
    """Process one client line. Calls ``forward`` if the message may reach the server;
    otherwise returns the reply for the client (or None when there is nothing to send)."""
    try:
        msg = json.loads(line.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
        if not isinstance(msg, dict):
            raise ValueError("not a single JSON-RPC object")
    except (ValueError, RecursionError) as e:  # RecursionError: nesting too deep to parse
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": f"PlumbGate: message rejected, not forwarded ({e})"}}

    forwarded = False
    method = msg.get("method")
    tool_call = method == "tools/call"
    meta: dict[str, Any] = {}  # per-request _meta (progressToken): forwarded, never evaluated or bound

    def send(**evaluated: Any) -> None:
        nonlocal forwarded
        if tool_call:
            msg["params"]["arguments"] = evaluated  # the server gets exactly what the policy evaluated
        elif evaluated or "params" in msg:
            msg["params"] = {**evaluated, **meta}
        _forward_raw(msg, forward)
        forwarded = True

    if method is None and "id" in msg and ("result" in msg or "error" in msg):
        _forward_raw(msg, forward)  # a response to a request the server sent (sampling, roots, elicitation)
        return None
    if not isinstance(method, str):
        return {"jsonrpc": "2.0", "id": msg.get("id"),
                "error": {"code": -32600, "message": "PlumbGate: message rejected, not forwarded (no method)"}}
    if method in PASSTHROUGH or (method.startswith("notifications/") and "id" not in msg):
        _forward_raw(msg, forward)
        return None
    if "id" not in msg:
        # A gated method sent as a notification gets no reply, so it could only run unseen or sit in
        # the reviewer's queue with nobody waiting: dropped, never forwarded, never queued.
        try:
            gate.audit.record("blocked", action=str(method), decision="deny", policy=gate.policy.name,
                              reason="request without an id (notification) is not forwarded")
        except OSError:
            pass
        return None

    if tool_call:
        call = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        name, arguments = call.get("name"), call.get("arguments", {})
    else:
        name, arguments = method, msg.get("params", {})
        if isinstance(arguments, dict) and "_meta" in arguments:
            arguments = dict(arguments)
            meta = {"_meta": arguments.pop("_meta")}
    if isinstance(arguments, dict) and "approval_id" in arguments:
        # The Gate reads `approval_id` as its own approval reference and would not show it to the
        # policy. The proxy matches approvals by fingerprint, so the name never needs to travel.
        reason = "arguments must not contain 'approval_id' (reserved by PlumbGate)"
        try:
            gate.audit.record("blocked", action=str(name), decision="deny", policy=gate.policy.name, reason=reason)
        except OSError:
            pass  # still refused below
        return _tool_error(msg, f"PlumbGate: {reason}. Not executed.")
    approval_id = None
    try:
        wanted = fingerprint(name, arguments)
        for request in gate.queue.list():
            if request.fingerprint == wanted and request.status == "approved":
                approval_id = request.id
                break
            if request.fingerprint == wanted and request.status == "pending":
                return _tool_error(msg, f"PlumbGate: still waiting for human approval (request {request.id}). Not executed.")
    except ApprovalError:
        pass  # malformed arguments or unreadable queue: the gate decides below

    try:
        gate.execute(send, name, arguments, approval_id=approval_id)
        return None
    except (ApprovalError, OSError) as e:  # queue busy/corrupt, audit log unwritable, server pipe gone
        if forwarded:
            return None  # already sent; the server's own reply is the answer
        return _tool_error(msg, f"PlumbGate: cannot enforce policy ({e}). Not executed.")
    except ApprovalRequired as e:
        return _tool_error(msg, f"PlumbGate: held for human approval (request {e.request_id}). Not executed. "
                                "After it is approved, send the identical call again.")
    except Denied as e:
        return _tool_error(msg, f"PlumbGate: {e}. Not executed.")


def run_proxy(
    gate: Gate,
    command: list[str],
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
) -> int:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert child.stdin is not None and child.stdout is not None
    out_lock = threading.Lock()

    def to_client(data: bytes) -> None:
        with out_lock:
            stdout.write(data)
            stdout.flush()

    def pump() -> None:
        for line in child.stdout:  # type: ignore[union-attr]
            to_client(line)

    def to_server(data: bytes) -> None:
        child.stdin.write(data)  # type: ignore[union-attr]
        child.stdin.flush()  # type: ignore[union-attr]

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    try:
        for line in stdin:
            if not line.strip():
                continue
            try:
                reply = handle_line(gate, line, to_server)
                data = None if reply is None else json.dumps(reply, separators=(",", ":"))
            except RecursionError:  # nested too deep to re-serialize: never forwarded, proxy keeps running
                data = json.dumps({"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32600, "message": "PlumbGate: message rejected, not forwarded (nested too deep)"}})
            if data is not None:
                to_client(data.encode("utf-8") + b"\n")
    except OSError:
        pass  # the server exited (BrokenPipeError, or EINVAL on Windows)
    finally:
        try:
            child.stdin.close()
        except OSError:
            pass
    try:
        code = child.wait(timeout=5)
    except subprocess.TimeoutExpired:  # a server that ignores EOF must not hang the client's shutdown
        child.terminate()
        try:
            code = child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            code = child.wait()
    reader.join(timeout=5)
    return code
