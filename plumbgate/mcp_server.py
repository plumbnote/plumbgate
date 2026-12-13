"""`plumbgate mcp`: a stdio MCP server (newline-delimited JSON-RPC 2.0, stdlib only).

Read-only tools for an agent: check a call against a policy, list pending approvals, verify the
audit log, read the reference. Resources serve the policy schema, the guides and the built-in
example policies; prompts walk an agent through writing a policy or reviewing the queue. There is deliberately no tool that approves, rejects or cancels a request: an agent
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

INSTRUCTIONS = (
    "PlumbGate decides whether an agent's tool call is allowed, denied or held for a human (request_approval). "
    "Policies are default-deny JSON: read the plumbgate://schema/policy resource and plumbgate://docs/writing-policies "
    "(or call get_reference if your client has no resources). Before a risky call, ask check_call what the policy "
    "decides. A held call waits for a human: list_pending_approvals shows the queue, and you must never try to "
    "approve your own calls. Nothing here runs a tool, queues a call or writes the audit log."
)

_REFERENCE = Path(__file__).resolve().parent / "reference"
# topic -> (resource uri, file, mime type, title)
REFERENCE_FILES: dict[str, tuple[str, Path, str, str]] = {
    "policy-schema": ("plumbgate://schema/policy", _REFERENCE / "policy.schema.json", "application/schema+json",
                      "PlumbGate policy JSON Schema"),
    "writing-policies": ("plumbgate://docs/writing-policies", _REFERENCE / "writing-policies.md", "text/markdown",
                         "Writing PlumbGate policies"),
    "approvals": ("plumbgate://docs/approvals", _REFERENCE / "approvals.md", "text/markdown",
                  "Approvals: how held calls are reviewed"),
    "skill": ("plumbgate://docs/skill", Path(__file__).resolve().parent / "skill" / "SKILL.md", "text/markdown",
              "PlumbGate agent skill"),
}
EXAMPLE_PREFIX = "plumbgate://examples/"


def _example(template_id: str) -> str:
    from .templates import get_template

    try:
        template = get_template(template_id)
    except KeyError:
        raise ValueError(f"no example named '{template_id}'; see resources/list") from None
    return json.dumps({"description": template.description, "policy": template.policy_copy(),
                       "tests": {"policy": f"{template.id}.json", "cases": template.cases_copy()}}, indent=2)


def reference(topic: str, example: str | None = None) -> tuple[str, str]:
    """(mime type, text) for a reference topic: one reader for resources and get_reference."""
    if topic == "example":
        if not example:
            from .templates import list_templates

            names = ", ".join(t.id for t in list_templates())
            raise ValueError(f"pass 'example' with one of: {names}")
        return "application/json", _example(example)
    _, path, mime, _ = REFERENCE_FILES[topic]
    text = path.read_text(encoding="utf-8")
    if path.parent == _REFERENCE and text.startswith("---\n"):  # the docs site's front matter
        text = text.split("\n---\n", 1)[1].lstrip("\n")
    return mime, text


def get_reference(args: dict[str, Any]) -> str:
    if args["topic"] not in (*REFERENCE_FILES, "example"):
        raise ValueError(f"topic must be one of {', '.join([*REFERENCE_FILES, 'example'])}")
    return reference(args["topic"], args.get("example"))[1]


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
    "get_reference": (get_reference, {
        "description": "Read PlumbGate reference text: the policy JSON Schema, the policy-writing guide, the approvals "
                       "guide, the agent skill, or a built-in example policy with its tests. Same content as the "
                       "plumbgate:// resources, for clients that only support tools.",
        "inputSchema": _schema({
            "topic": {"type": "string", "enum": ["policy-schema", "writing-policies", "approvals", "skill", "example"],
                      "description": "What to read"},
            "example": {"type": "string", "description": "Example id for topic 'example' (e.g. support-refunds)"},
        }, ["topic"]),
    }),
}

PROMPTS: dict[str, dict[str, Any]] = {
    "write_policy": {
        "title": "Write a policy for my agent",
        "description": "Turn a description of an agent and its tools into a default-deny PlumbGate policy with tests.",
        "arguments": [{"name": "agent", "description": "What the agent does, its tools, and what needs a human or "
                                                       "must never happen", "required": True}],
        "text": "Write a PlumbGate policy for this agent:\n\n{agent}\n\nSteps:\n"
                "1. Read the resource plumbgate://schema/policy and plumbgate://docs/writing-policies (or call "
                "get_reference), and look at an example such as plumbgate://examples/support-refunds.\n"
                "2. Write the policy JSON: default \"deny\"; allow only read-only or low-risk actions, each with a "
                "params schema; request_approval for anything that spends money, sends messages or changes data; "
                "deny for what must never happen.\n"
                "3. Write a tests file ({{\"policy\": \"<file>.json\", \"cases\": [...]}}) with one case per rule "
                "plus an unlisted action that must be denied.\n"
                "4. Check two or three calls with check_call and fix the policy until every decision is what you "
                "intended. Then tell me to run: plumbgate lint <policy> and plumbgate test <tests>.",
    },
    "review_pending_approvals": {
        "title": "Summarise the approval queue",
        "description": "List calls waiting for a human and explain each one so the reviewer can decide quickly.",
        "arguments": [],
        "text": "Call list_pending_approvals. For each pending request, explain in one or two plain sentences what "
                "the call would do, which parameters matter, and what could go wrong. Do not approve, reject or "
                "re-run anything: a human decides in the PlumbGate app or with `plumbgate approvals approve <id> "
                "--reviewer <name>`.",
    },
    "explain_decision": {
        "title": "Explain a policy decision",
        "description": "Say why a policy allows, denies or holds a specific call, and how to change that.",
        "arguments": [{"name": "policy", "description": "Path to the policy file", "required": True},
                      {"name": "call", "description": "The action and its params, e.g. refund_order "
                                                      "{\"order_id\": \"A-1001\", \"amount\": 40}", "required": True}],
        "text": "Call check_call with policy {policy} for this call: {call}. Explain which rule decided and why, in "
                "plain language. If the decision looks wrong, propose the smallest rule change and a test case "
                "that pins the intended decision.",
    },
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
        if "enum" in schema["properties"][key] and value not in schema["properties"][key]["enum"]:
            return f"argument '{key}' must be one of {', '.join(schema['properties'][key]['enum'])}"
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


def _resources() -> list[dict[str, Any]]:
    from .templates import list_templates

    docs = [{"uri": uri, "name": topic, "title": title, "mimeType": mime}
            for topic, (uri, _, mime, title) in REFERENCE_FILES.items()]
    return docs + [{"uri": EXAMPLE_PREFIX + t.id, "name": t.id, "title": f"Example policy: {t.title}",
                    "description": t.description, "mimeType": "application/json"} for t in list_templates()]


def _read_resource(msg: dict[str, Any]) -> dict[str, Any]:
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    uri = params.get("uri")
    topic = next((t for t, (u, *_rest) in REFERENCE_FILES.items() if u == uri), None)
    try:
        if topic:
            mime, text = reference(topic)
        elif isinstance(uri, str) and uri.startswith(EXAMPLE_PREFIX):
            mime, text = reference("example", uri[len(EXAMPLE_PREFIX):])
        else:
            return _error(msg["id"], -32002, f"resource not found: {uri}")
    except ValueError as e:
        return _error(msg["id"], -32002, f"resource not found: {e}")
    return _result(msg["id"], {"contents": [{"uri": uri, "mimeType": mime, "text": text}]})


def _get_prompt(msg: dict[str, Any]) -> dict[str, Any]:
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    prompt = PROMPTS.get(params.get("name"))  # type: ignore[arg-type]
    if prompt is None:
        return _error(msg["id"], -32602, f"unknown prompt: {params.get('name')}")
    args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    values = {}
    for arg in prompt["arguments"]:
        value = args.get(arg["name"])
        if not isinstance(value, str) or not value.strip():
            return _error(msg["id"], -32602, f"missing required argument '{arg['name']}'")
        values[arg["name"]] = value
    return _result(msg["id"], {"description": prompt["description"], "messages": [
        {"role": "user", "content": {"type": "text", "text": prompt["text"].format(**values)}}]})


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
            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            "serverInfo": {"name": "plumbgate", "title": "PlumbGate", "version": __version__},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": [{"name": name, **spec} for name, (_, spec) in TOOLS.items()]})
    if method == "tools/call":
        return _call_tool(msg)
    if method == "resources/list":
        return _result(id_, {"resources": _resources()})
    if method == "resources/templates/list":
        return _result(id_, {"resourceTemplates": [{"uriTemplate": EXAMPLE_PREFIX + "{id}", "name": "example",
                                                    "title": "Example policy with its tests",
                                                    "mimeType": "application/json"}]})
    if method == "resources/read":
        return _read_resource(msg)
    if method == "prompts/list":
        return _result(id_, {"prompts": [{"name": name, "title": p["title"], "description": p["description"],
                                          "arguments": p["arguments"]} for name, p in PROMPTS.items()]})
    if method == "prompts/get":
        return _get_prompt(msg)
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
