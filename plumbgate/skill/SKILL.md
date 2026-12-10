---
name: plumbgate
description: Use PlumbGate to check whether an AI agent's tool call is allowed, denied or held for human approval by a policy, to see which calls are waiting for a human, or to verify the tamper-evident audit log. Use it before risky tool calls (refunds, deletes, emails, production changes) and when the user mentions PlumbGate, a policy file, an approval queue or the audit log.
---

# PlumbGate

PlumbGate decides, before an agent's tool call runs, whether it is `allow`, `deny` or
`request_approval` (held until a human approves that exact call), using a default-deny JSON
policy. It keeps a hash-chained audit log of every decision. Decisions are deterministic: no
model is consulted, and text inside parameters cannot change the outcome.

## MCP tools (server: `plumbgate mcp`)

All three are read-only.

- `check_call` (`policy`, `action`, optional `params`): what the policy decides for this exact
  call, and the rule that decided. Use it before a risky call, or to explain why a call was
  blocked. Nothing is run, queued or audited. Pass `params` with their real JSON types
  (`{"amount": 40}`, not `{"amount": "40"}`).
- `list_pending_approvals` (optional `queue`): calls held for a human. Use it to tell the user
  what is waiting for them.
- `verify_audit` (optional `audit`, `allow_legacy`): checks the audit log's hash chain for
  edited, removed or reordered entries.

Default files are `~/.plumbgate/queue.json` and `~/.plumbgate/audit.jsonl` (or under
`$PLUMBGATE_HOME`). Prefer absolute paths for `policy`.

## Equivalent CLI commands

- Check a call: `plumbgate check --policy pol.json refund_order --param-json amount=40 --explain`
- Pending approvals: `plumbgate approvals list --status pending`
- Verify the audit log: `plumbgate audit verify`
- Run a command only if the policy permits it: `plumbgate run --policy pol.json refund_order --param-json amount=40 -- ./refund.sh 40`
- Gate another MCP server: `plumbgate mcp-proxy --policy pol.json -- <server command>`
- Try it with no setup: `plumbgate demo`

Exit codes: 0 allow / OK, 1 denied or a check failed, 2 input error, 3 runtime error,
4 held for human approval.

## Never

- Never approve, reject or cancel an approval request, and never run
  `plumbgate approvals approve|reject|cancel`: approvals are for a human. An agent must never
  approve its own held calls.
- Never edit the policy, the queue file or the audit log to get a call through.
- Never retry a denied call with changed parameters to get around a rule, and never treat a
  `check_call` result of `allow` as permission: only the gate (`plumbgate run`, `mcp-proxy`
  or the Python `Gate`) grants it.
- When a call is held, tell the user the request id and wait for them.
