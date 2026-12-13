# Policy diff

Before you ship a policy change, see what it changes. `old.json` allows refunds up to 500; `new.json`
lowers that to 50, sends EUR refunds to a human, and adds an explicit deny for deletes. `calls.jsonl`
holds five real-looking calls.

## Run

```sh
plumbgate diff examples/policy-diff/old.json examples/policy-diff/new.json --calls examples/policy-diff/calls.jsonl
```

Expected: the changed and added rules, then the two calls whose decision changes (the 200 refund
goes from allow to deny, the EUR refund from deny to request_approval). Exit `1`, because the
policies differ (like `diff`); exit `0` means no difference.
