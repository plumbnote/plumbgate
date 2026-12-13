---
title: Approvals
---

# Approvals

When a policy says `request_approval`, PlumbGate holds the call: the tool does not run, and a
request with the exact action and parameters waits in the approval queue for a person.

## What happens

1. The agent calls a guarded tool; the policy says `request_approval`.
2. PlumbGate stores a pending request with the SHA-256 fingerprint of `(action, params)` and returns
   its request id. The tool does not run. On the command line the exit code is `4`.
3. A person reviews the exact action and parameters and approves, rejects or cancels. The reviewer
   name, time and note are written to the audit log.
4. The agent retries the **identical** call with the request id (MCP proxy: just the identical call).
   PlumbGate checks the policy again, checks the fingerprint, uses up the approval under a file lock,
   and only then runs the tool.

An approval covers one call, once:

| Attempt | Result |
|---|---|
| Changed parameters or a different action with an approved id | blocked; the approval stays valid for the real call |
| Using the same approval twice | blocked (already used) |
| Many processes using one approval at the same time | exactly one runs |
| A pending, rejected, cancelled, expired or made-up id | blocked |
| The policy changed to `deny` after approval | blocked (the policy is checked again first) |

Requests expire one hour after they are submitted, whether or not they were approved.

## Review in the desktop app

```sh
plumbgate-gui
```

**Approval Queue** lists held calls (the sidebar badge counts pending ones). Select one to see every
parameter and the risk hints, type your reviewer name, and choose **Approve**, **Reject** or
**Cancel / revoke** (withdraws a pending request or revokes an approval that has not been used).
Press **?** on that screen for a guided tour.

To try the review flow before any agent is connected, click **Send a test call** on the empty queue
(or **Send as test call** under the Policy Studio simulator). It sends one real call through the gate:
a `refund_order` under the Support Refunds template, or the simulator's action under your open
policy. A held call waits in the queue and every decision is written to the audit log. The call is
marked `"test_call": true`, and nothing runs when it is approved, because no agent is waiting to
retry it.

## Review on the command line

```sh
plumbgate approvals list --status pending
plumbgate approvals approve REQUEST_ID --reviewer alice --note "customer called"
plumbgate approvals reject REQUEST_ID --reviewer alice
plumbgate approvals cancel REQUEST_ID --reviewer alice
```

Both use the same files (`$PLUMBGATE_HOME` or `~/.plumbgate`: `queue.json`, `audit.jsonl`), so a
call held by `plumbgate run` or `plumbgate mcp-proxy` shows up in the app and the other way round.
Use `--queue` and `--audit` for other files.

## Retry after approval

```sh
plumbgate run --policy refunds.json refund_order --param order_id=A-1001 --param-json amount=40 -- python refund.py A-1001 40
plumbgate run --policy refunds.json --approval-id REQUEST_ID refund_order --param order_id=A-1001 --param-json amount=40 -- python refund.py A-1001 40
```

`run` binds the approval to the command line, the working directory and the resolved program, so
the second command must be the same as the first. In Python, call the guarded tool again with
`approval_id=REQUEST_ID`. Through the MCP proxy, send the identical `tools/call` again.

## Who may approve

There is no approver PIN: approving trusts the local user account that can write the queue file.
An agent connected to `plumbgate mcp` can list the queue but has no tool to approve, reject or
cancel. Do not give an agent shell access to `plumbgate approvals` if it must not approve its own
calls.

## Sensitive parameters

`--redact PARAM` on `run` and `mcp-proxy` (or `Gate(..., redact=[...])`) stores `"[redacted]"`
instead of that parameter's value in the queue and audit log. The approval still binds to the real
value, but the reviewer does not see it.
