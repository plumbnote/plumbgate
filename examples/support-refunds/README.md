# Support refunds

A customer-support agent may read orders, needs a human to approve refunds up to 500, and is
denied everything else (default deny). This is the policy the rest of the docs use.

| File | |
|---|---|
| `support-refunds.json` | The policy: `read_order` allowed with a constrained `order_id`; `refund_order` held for approval with type and range checks on every parameter |
| `support-refunds.tests.json` | Seven decision tests: each pins the decision for one call |
| `calls.jsonl` | A tool-call log in the three shapes `simulate` accepts (`action`/`params`, `tool`/`arguments`, `name`/`args`) |

## Run

```sh
plumbgate lint examples/support-refunds/support-refunds.json
plumbgate test examples/support-refunds/support-refunds.tests.json
plumbgate check --policy examples/support-refunds/support-refunds.json refund_order --param order_id=A-1001 --param-json amount=40 --explain
plumbgate simulate --policy examples/support-refunds/support-refunds.json examples/support-refunds/calls.jsonl
```

Expected: lint and test exit `0` (7/7 passed); `check` prints the deciding rule and exits `4`
(held for approval); `simulate` prints a table per action and exits `0`. Nothing runs and nothing is
queued or audited: these are simulation commands.
