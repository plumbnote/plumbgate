# PlumbGate

![PlumbGate — Gate an agent's next action](assets/logo.png)

![agent-governance](https://img.shields.io/badge/agent--governance-76E2AD?style=flat-square) ![approval-workflows](https://img.shields.io/badge/approval--workflows-76E2AD?style=flat-square) ![policy-as-code](https://img.shields.io/badge/policy--as--code-76E2AD?style=flat-square)

**An approval policy for agent tool calls.** Which actions can a support agent take while resolving a refund? Follow a single ticket from an order lookup to a refund request. Each action gets a decision before a tool would run.

## See it run

![Animated terminal output from the included PlumbGate demo](assets/preview.gif)

From the repository root, run the preview with Python 3.8 or newer. It uses the standard library and a local fixture.

```sh
python demo/run.py
```

<details>
<summary>Read the demo output</summary>

```text
read_order       allow
refund_order     request approval
delete_order     deny
```

</details>

## Explore the fixture

Allow an order lookup → Hold refunds for review → Deny an unlisted action.

Add an action to the ticket and rerun it. An action absent from the policy gets a deny decision. The preview evaluates the policy locally. Live enforcement and approval collection are implemented.

[Edit the sample input](demo/fixture.json) · [Inspect the demo source](demo/run.py)

## Install & use

No pip install needed — Python 3.8+ standard library only.

```sh
# Check an action against a policy
python -m plumbgate check --policy policies/support-refunds.json read_order
python -m plumbgate check --policy policies/support-refunds.json refund_order
python -m plumbgate check --policy policies/support-refunds.json delete_order

# Run decision tests
python -m plumbgate test policies/support-refunds.tests.json

# Manage approval queue
python -m plumbgate approvals --queue queue.json list
python -m plumbgate approvals --queue queue.json approve <id> --reviewer alice
python -m plumbgate approvals --queue queue.json reject <id> --reviewer bob

# Run a command with policy enforcement
python -m plumbgate run --policy policies/support-refunds.json --queue queue.json --audit audit.log refund_order -- echo "refunded"

# Export audit log
python -m plumbgate audit export --audit audit.log --format json
```

## Policy format

Policies are JSON files with the following structure:

```json
{
  "name": "support-refunds",
  "default": "deny",
  "rules": [
    {"action": "read_order", "decision": "allow"},
    {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
    {"action": "refund_eur", "decision": "allow", "match": {"currency": "EUR"}}
  ]
}
```

- **name**: Policy identifier (string)
- **default**: Must be `"deny"` (default-deny is a hard invariant). If omitted, defaults to `"deny"`.
- **rules**: Array of rule objects. Each rule has:
  - **action**: Action name (string, required, unique)
  - **decision**: One of `"allow"`, `"request_approval"`, `"deny"` (required)
  - **reason**: Optional explanation (string)
  - **match**: Optional dict of param → exact value; rule applies only if ALL params in the evaluated call equal them

Decisions are exactly: `allow`, `request_approval`, `deny`. The legacy spelling `"request approval"` is accepted on load and normalized.

Unlisted actions → `deny` with reason `"no rule for action (default deny)"`.

## CLI commands

### `check` — Evaluate an action

```sh
python -m plumbgate check --policy POLICY ACTION [--param k=v ...]
```

Prints: `ACTION  <decision>  (reason)`

Exit codes:
- `0` — allow
- `3` — request_approval
- `4` — deny

### `test` — Run decision tests

```sh
python -m plumbgate test TESTFILE
```

Test file format:

```json
{
  "policy": "support-refunds.json",
  "cases": [
    {"action": "read_order", "expect": "allow"},
    {"action": "refund_order", "expect": "request_approval"},
    {"action": "delete_order", "expect": "deny"}
  ]
}
```

Prints PASS/FAIL per case and summary. Exit code `1` if any fail.

### `approvals` — Manage approval queue

```sh
# List requests
python -m plumbgate approvals --queue QUEUE.json list [--status pending|approved|rejected|consumed]

# Approve a request
python -m plumbgate approvals --queue QUEUE.json approve ID --reviewer NAME [--note "..."]

# Reject a request
python -m plumbgate approvals --queue QUEUE.json reject ID --reviewer NAME [--note "..."]
```

Optional `--audit AUDIT.log` logs the approval/rejection event.

### `run` — Enforce policy around a command

```sh
python -m plumbgate run --policy POLICY --queue QUEUE --audit AUDIT [--approval-id ID] ACTION [--param k=v ...] -- COMMAND [ARGS...]
```

- `allow` → runs command, passes through exit code
- `request_approval` → creates pending request, prints its ID, exits `3`
- `--approval-id ID` → verifies+consumes approval then runs command
- `deny` → exits `4`

### `audit export` — Export audit log

```sh
python -m plumbgate audit export --audit AUDIT.log [--format jsonl|json|csv] [--out FILE]
```

Formats:
- `jsonl` — JSON Lines (default)
- `json` — JSON array
- `csv` — Fixed columns: `ts,event,action,decision,policy,request_id,reviewer,outcome,reason,params`

## Library usage

```python
from plumbgate import Policy, ApprovalQueue, AuditLog, Gate

policy = Policy.load("policies/support-refunds.json")
queue = ApprovalQueue("queue.json")
audit = AuditLog("audit.log")
gate = Gate(policy, queue, audit)

# Dry run
decision = gate.check("refund_order", {"order_id": "123", "amount": 50})

# Wrap a tool function
@gate.guard("refund_order")
def refund_tool(order_id: str, amount: int):
    # Actually process refund
    return {"status": "refunded", "order_id": order_id}

# Call it — will raise ApprovalRequired on first call
try:
    refund_tool(order_id="123", amount=50)
except ApprovalRequired as e:
    print(f"Needs approval: {e.request_id}")

# After approval, call with approval_id
refund_tool(order_id="123", amount=50, approval_id=e.request_id)
```

### Exception types

- `ApprovalRequired(request_id)` — Action needs approval; `request_id` is the pending request ID.
- `Denied(decision)` — Action denied; `decision` is the `Decision` object.

## Approval workflow

1. Agent calls tool → `request_approval` decision
2. `Gate` submits request to queue, raises `ApprovalRequired(request_id)`
3. Human reviews → `approve` or `reject` via CLI or library
4. Agent retries with `approval_id=request_id` → `Gate` verifies fingerprint matches, consumes approval, executes tool
5. Each approval is **single-use** and **bound to exact action+params** (via SHA256 fingerprint)

## Audit log

Append-only JSON Lines. Events recorded:
- `decision` — Policy evaluation result
- `approval_requested` — New approval request created
- `approval_approved` / `approval_rejected` — Human review
- `executed` — Tool executed (outcome: `success` or `error`)
- `blocked` — Tool blocked (deny or failed approval)

Export to JSONL, JSON, or CSV.

> **Note**: Params are logged as given. Callers should not pass secrets (API keys, tokens) in params.

## Testing

Run all tests:

```sh
python -m unittest discover -s tests -v
```

Tests use `unittest`, `tempfile`, no network, deterministic on Windows.

## Roadmap

- [x] **Policy files and decision tests** — Load named policies and test how they handle unfamiliar actions.
- [x] **Approval queue** — Bind each approval to one request and record who reviewed it.
- [x] **Agent integration** — Enforce decisions at a supported tool boundary and export an audit record.

Built by [Plumbnote](https://plumbnote.com).