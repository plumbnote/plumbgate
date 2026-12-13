"""`plumbgate mcp`: a stdio MCP server (newline-delimited JSON-RPC 2.0, stdlib only).

Read-only tools for an agent: check a call against a policy, list pending approvals, verify the
audit log. There is deliberately no tool that approves, rejects or cancels a request: an agent
must never approve its own held calls. Nothing but JSON-RPC is written to stdout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, BinaryIO, Callable

from . import __version__, paths
from .approvals import ApprovalError, ApprovalQueue
from .audit import AuditLog
from .cli import SIMULATION_NOTE, check_lines, request_line, verify_lines
from .mcp_proxy import _no_duplicate_keys, _tool_error
from .policy import PolicyError, load_named

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")  # newest first


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def _existing(value: str, what: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"{what} not found: {path}")
    return path


def _optional(args: dict[str, Any], key: str, default: Path, what: str) -> Path | None:
    """The file the user named (must exist), else the default file (None when it does not exist yet)."""
    if key in args:
        return _existing(args[key], what)
    return default if default.is_file() else None


def check_call(args: dict[str, Any]) -> str:
    policy = load_named(_existing(args["policy"], "policy file"))
    decision, lines = check_lines(policy, args["action"], args.get("params", {}), explain=True)
    return "\n".join([f"decision: {decision.decision}", *lines, SIMULATION_NOTE])


def list_pending_approvals(args: dict[str, Any]) -> str:
    path = _optional(args, "queue", paths.queue_path(), "queue file")
    requests = ApprovalQueue(path).list("pending", strict=True) if path else []
    if not requests:
        return "no pending requests"
    return "\n".join([*map(request_line, requests),
                      "A human reviews these in the PlumbGate app or CLI. Never approve your own calls."])


def verify_audit(args: dict[str, Any]) -> str:
    path = _optional(args, "audit", paths.audit_path(), "audit log")
    if path is None:
        return f"no audit log at {paths.audit_path()} yet: nothing to verify"
    return "\n".join(verify_lines(AuditLog(path).verify(allow_legacy=args.get("allow_legacy", False))))


TOOLS: dict[str, tuple[Callable[[dict[str, Any]], str], dict[str, Any]]] = {
    "check_call": (check_call, {
        "description": "Before calling a tool, ask what a PlumbGate policy decides for that exact call: allow, deny "
                       "or request_approval (held for a human), with the rule that decided. Evaluates only: nothing "
                       "is run, queued or audited.",
        "inputSchema": _schema({
            "policy": {"type": "string", "description": "Path to the policy JSON file (absolute is safest)"},
            "action": {"type": "string", "description": "Tool / action name, e.g. refund_order"},
            "params": {"type": "object", "description": "The call's arguments, with their JSON types"},
        }, ["policy", "action"]),
    }),
    "list_pending_approvals": (list_pending_approvals, {
        "description": "List calls held for human approval in the PlumbGate queue (read-only). Use it to tell the "
                       "user what is waiting; only a human can approve.",
        "inputSchema": _schema({
            "queue": {"type": "string", "description": "Queue file (default: ~/.plumbgate/queue.json or $PLUMBGATE_HOME)"},
        }, []),
    }),
    "verify_audit": (verify_audit, {
        "description": "Check the PlumbGate audit log's hash chain for edited, removed or reordered entries "
                       "(read-only).",
        "inputSchema": _schema({
            "audit": {"type": "string", "description": "Audit log (default: ~/.plumbgate/audit.jsonl or $PLUMBGATE_HOME)"},
            "allow_legacy": {"type": "boolean", "description": "Accept unhashed entries at the start of a pre-1.2 log"},
        }, []),
    }),
}

_TYPES = {"string": str, "object": dict, "boolean": bool}


def _arguments_problem(args: Any, schema: dict[str, Any]) -> str | None:
    if not isinstance(args, dict):
        return "arguments must be an object"
    for key in schema["required"]:
        if key not in args:
            return f"missing required argument '{key}'"
    for key, value in args.items():
        if key not in schema["properties"]:
            return f"unknown argument '{key}'"
        if not isinstance(value, _TYPES[schema["properties"][key]["type"]]):
            return f"argument '{key}' must be a {schema['properties'][key]['type']}"
    return None


def _result(id_: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _error(id_: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _call_tool(msg: dict[str, Any]) -> dict[str, Any]:
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    name = params.get("name")
    if name not in TOOLS:
        return _error(msg["id"], -32602, f"unknown tool: {name}")
    fn, spec = TOOLS[name]
    args = params.get("arguments", {})
    problem = _arguments_problem(args, spec["inputSchema"])
    if problem:
        return _tool_error(msg, f"error: {problem}")
    try:
        return _result(msg["id"], {"content": [{"type": "text", "text": fn(args)}], "isError": False})
    except (PolicyError, ApprovalError, ValueError, OSError) as e:
        return _tool_error(msg, f"error: {e}")
    except Exception as e:  # a bug must not take the server down
        return _tool_error(msg, f"error: internal error: {type(e).__name__}: {e}")


def handle(line: bytes) -> dict[str, Any] | None:
    """The reply to one client line, or None (notifications get no reply)."""
    try:
        msg = json.loads(line.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (ValueError, RecursionError) as e:
        return _error(None, -32700, f"parse error: {e}")
    if not isinstance(msg, dict) or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "invalid request")
    if "id" not in msg:
        return None
    method, id_ = msg["method"], msg["id"]
    if method == "initialize":
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        asked = params.get("protocolVersion")
        return _result(id_, {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "plumbgate", "version": __version__},
        })
    if method == "ping":
        return _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": [{"name": name, **spec} for name, (_, spec) in TOOLS.items()]})
    if method == "tools/call":
        return _call_tool(msg)
    return _error(id_, -32601, f"method not found: {method}")


def run_server(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None) -> int:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    print(f"plumbgate mcp {__version__}: serving on stdio", file=sys.stderr)
    for line in stdin:
        if not line.strip():
            continue
        reply = handle(line)
        if reply is not None:
            stdout.write(json.dumps(reply, separators=(",", ":")).encode("utf-8") + b"\n")
            stdout.flush()
    return 0
