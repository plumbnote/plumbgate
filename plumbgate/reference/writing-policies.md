---
title: Writing policies
---

# Writing policies

A PlumbGate policy is a JSON file that decides, for every tool call an agent makes, one of three
things before anything runs: `allow`, `deny`, or `request_approval` (held until a person approves
that exact call). The decision depends only on the policy, the action name and the parameter
values; no model is consulted.

The JSON Schema is `plumbgate/reference/policy.schema.json` in the package, also served by the MCP
server as `plumbgate://schema/policy`.

## The shape

```json
{
  "name": "support-refunds",
  "default": "deny",
  "rules": [
    {"action": "read_order", "decision": "allow",
     "params": {"order_id": {"type": "string", "pattern": "A-[0-9]{4}", "required": false}}},
    {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review",
     "params": {
       "order_id": {"type": "string", "pattern": "A-[0-9]{4}"},
       "amount":   {"type": "number", "min": 0.01, "max": 500},
       "currency": {"enum": ["EUR", "USD"], "required": false}
     }}
  ]
}
```

- `name`: a non-empty string, recorded with every decision.
- `default`: must be `"deny"`. A call no rule decides is denied with the reason
  `no rule for action (default deny)`. Any other value is refused when the policy loads.
- `rules`: checked top to bottom; the **first** rule whose `action` (and `match`, if it has one)
  fits the call decides.

## Rules

| Key | Required | Meaning |
|---|---|---|
| `action` | yes | The exact tool name |
| `decision` | yes | `allow`, `request_approval` or `deny` |
| `reason` | no | Shown to the agent and the reviewer, and written to the audit log |
| `match` | no | Parameter name → exact JSON value. The rule applies only when every one is equal (`true` never equals `1`) |
| `params` | no | Constraints for each parameter (below) |

Two rules with the same `action` and the same `match` are refused when the policy loads.

## Parameter constraints

```json
"params": {
  "order_id": {"type": "string", "pattern": "A-[0-9]{4}"},
  "amount":   {"type": "number", "min": 0.01, "max": 500},
  "note":     {"type": "string", "max_length": 200, "required": false},
  "currency": {"enum": ["EUR", "USD"], "required": false}
}
```

`type` (`string`, `integer`, `number`, `boolean`), `enum`, `min`, `max`, `max_length`, `pattern`
(the whole value must match) and `required` (default `true`).

When the rule that decides has `params`, a call with a missing, unexpected or out-of-range
parameter is **denied**. It never falls through to a later rule, so a typo cannot reach a more
permissive rule.

## How to write one

1. **Start from nothing allowed.** Default deny already covers every tool you forgot.
2. **Allow only what is safe to run unattended**: reads, searches, drafts. Give every `allow` rule a
   `params` schema; `plumbgate lint` warns about one that has none, because it allows any arguments.
3. **Hold what spends money, sends messages or changes data** with `request_approval` and a
   `reason` the reviewer will understand. Constrain its parameters too: an approval then covers a
   call that was already in range.
4. **Deny explicitly what must never happen** (`delete_order`), with a reason. It is denied anyway,
   but the reason tells the agent why and the rule documents the intent.
5. **Use `match` for special cases** and put them *before* the general rule for the same action:
   the first match wins.

## Check it

```sh
plumbgate lint support-refunds.json
plumbgate check --policy support-refunds.json refund_order --param order_id=A-1001 --param-json amount=40 --explain
```

`lint` reports allow rules without `params` and rules an earlier rule always beats (exit `1` when
it finds any). `check --explain` prints the rule that decided and why; its exit code is the decision
(`0` allow, `4` held, `1` deny).

## Pin it with tests

A test file names its policy (relative to the test file) and lists cases:

```json
{
  "policy": "support-refunds.json",
  "cases": [
    {"action": "read_order", "expect": "allow"},
    {"action": "refund_order", "params": {"order_id": "A-1001", "amount": 40}, "expect": "request_approval"},
    {"action": "refund_order", "params": {"order_id": "A-1001", "amount": 9000}, "expect": "deny"},
    {"action": "nuke", "expect": "deny"}
  ]
}
```

```sh
plumbgate test support-refunds.tests.json
```

Exit `1` if any case fails, `2` if the test or policy file is broken. Reports for CI:
`--format junit --out junit.xml` (see [Reports](REPORTS.md)).

## Before you change a policy

Replay real calls against the old and new versions:

```sh
plumbgate diff old.json new.json --calls calls.jsonl
plumbgate simulate --policy new.json calls.jsonl --fail-on deny
```

Both only evaluate: nothing runs, nothing is queued or audited. A call log is JSON Lines with one
`{"action": ..., "params": {...}}` per line (`tool`/`arguments` and `name`/`args` work too).

## In the desktop app

**Policy Studio** edits the same files: a rule table, a JSON tab, a live validation list, a call
simulator, test cases and batch replay of a call log. Press **?** there for a guided tour, or run
`plumbgate guide policy`.

## Examples

- [examples/support-refunds](https://github.com/plumbnote/plumbgate/tree/main/examples/support-refunds)
- [examples/policy-diff](https://github.com/plumbnote/plumbgate/tree/main/examples/policy-diff)
- Built-in templates: `support-refunds`, `infra-guardrails`, `data-export` (Policy Studio, or the MCP
  resource `plumbgate://examples/{id}`).
