---
title: Quickstart
---

# Quickstart

From nothing to a policy that holds a risky call for a human, in about five minutes. Every command
here is checked by `tests/test_docs_commands.py`.

## 1. Install

PlumbGate needs Python 3.11 or newer.

```sh
pip install "plumbgate[gui]"
```

Leave out `[gui]` if you only need the command line (it then has no dependencies). Check it:

```sh
plumbgate --version
```

Other ways to install (one-line installers, pipx, the Windows exe) are in the
[README](https://github.com/plumbnote/plumbgate#install).

## 2. See it work

```sh
plumbgate demo
```

The demo runs a simulated support agent through the real engine: a read is allowed, a refund is held
until a simulated reviewer approves it and then runs exactly once, and a delete, an unknown tool, an
over-limit refund and a prompt injection are blocked. It ends with `Demo passed` and exit code `0`.

## 3. Write a policy

Save this as `refunds.json`:

```json
{
  "name": "refunds",
  "default": "deny",
  "rules": [
    {"action": "read_order", "decision": "allow",
     "params": {"order_id": {"type": "string", "pattern": "A-[0-9]{4}"}}},
    {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review",
     "params": {"order_id": {"type": "string", "pattern": "A-[0-9]{4}"},
                "amount": {"type": "number", "min": 0.01, "max": 500}}}
  ]
}
```

Anything not listed is denied. Lint it:

```sh
plumbgate lint refunds.json
```

## 4. Ask what it decides

```sh
plumbgate check --policy refunds.json refund_order --param order_id=A-1001 --param-json amount=40 --explain
```

The exit code is the decision: `0` allow, `4` held for approval, `1` deny. `--param` values are
always strings; use `--param-json` for numbers and booleans.

## 5. Pin the decisions with tests

Save this as `refunds.tests.json` next to the policy:

```json
{
  "policy": "refunds.json",
  "cases": [
    {"action": "read_order", "params": {"order_id": "A-1001"}, "expect": "allow"},
    {"action": "refund_order", "params": {"order_id": "A-1001", "amount": 40}, "expect": "request_approval"},
    {"action": "refund_order", "params": {"order_id": "A-1001", "amount": 9000}, "expect": "deny"},
    {"action": "delete_order", "expect": "deny"}
  ]
}
```

```sh
plumbgate test refunds.tests.json
plumbgate test refunds.tests.json --format junit --out junit.xml
```

In CI, use the [GitHub Action](GITHUB_ACTION.md) or the [reports](REPORTS.md) directly.

## 6. Enforce it

Wrap a command: it runs only if the policy allows it.

```sh
plumbgate run --policy refunds.json read_order --param order_id=A-1001 -- python -c "print('read A-1001')"
```

A held call prints its request id and exits `4`. Review it in the desktop app (`plumbgate-gui`,
**Approval Queue**) or on the command line:

```sh
plumbgate approvals list --status pending
plumbgate approvals approve REQUEST_ID --reviewer alice
```

Then run the identical command again with `--approval-id REQUEST_ID`. It runs once. More in
[Approvals](APPROVALS.md).

## 7. Connect your agent

```sh
plumbgate mcp setup
```

lists every supported client; [Connect your agent](CONNECT_YOUR_AGENT.md) explains each one.

## Need help?

- `plumbgate guide` prints step-by-step tours of each screen; in the desktop app press **?**.
- [Troubleshooting](TROUBLESHOOTING.md) covers the common errors.
