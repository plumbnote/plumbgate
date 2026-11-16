# PlumbGate

![PlumbGate — Gate an agent’s next action](assets/logo.png)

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

Add an action to the ticket and rerun it. An action absent from the policy gets a deny decision. The preview evaluates the policy locally. Live enforcement and approval collection are planned.

[Edit the sample input](demo/fixture.json) · [Inspect the demo source](demo/run.py)

## Roadmap

The repository currently contains the standalone preview. Planned milestones follow in implementation order.

- [ ] **Policy files and decision tests** — Load named policies and test how they handle unfamiliar actions.
- [ ] **Approval queue** — Bind each approval to one request and record who reviewed it.
- [ ] **Agent integration** — Enforce decisions at a supported tool boundary and export an audit record.

Built by [Plumbnote](https://plumbnote.com).
