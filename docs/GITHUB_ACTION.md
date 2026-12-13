---
title: GitHub Action
---

# GitHub Action

`plumbnote/plumbgate` is also a GitHub Action. It installs PlumbGate from PyPI, lints your
policies, runs their tests, optionally checks single calls, writes JUnit / Markdown / HTML / JSON
reports, adds the results to the job summary and comments on the pull request.

```yaml
name: Policies
on: [pull_request]
permissions:
  contents: read
  pull-requests: write   # only for the comment
jobs:
  policies:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: plumbnote/plumbgate@main
        with:
          policies: policies/*.json
          tests: policies/*.tests.json
          check-policy: policies/support.json
          checks: |
            read_order --param order_id=A-1001
```

> The reports need a PlumbGate release newer than 1.2.0 on PyPI (1.2.0 has no `test --format`). Until
> that release, use `package: .` in a checkout of this repository, or pin the action to a release tag
> once one exists. The action stops with a clear error when the installed version cannot write reports.

## Inputs

| Input | Default | |
|---|---|---|
| `policies` | | Policy files to lint (space- or newline-separated, globs work) |
| `tests` | | Test files to run; one report suite per file, one JUnit test case per policy test case |
| `check-policy` | | Policy for `checks` |
| `checks` | | One call per line, as `plumbgate check` arguments (`ACTION --param k=v --param-json n=1`); values cannot contain spaces |
| `package` | `plumbgate` | What pip installs: `plumbgate==X.Y.Z` to pin, `.` for the checked-out repository |
| `python-version` | `3.12` | 3.11 or newer |
| `out` | `plumbgate-report` | Report directory: `junit.xml`, `report.md`, `report.html`, `report.json`, `summary.md` |
| `summary` | `true` | Add the results to the job summary |
| `comment` | `auto` | `auto` (pull request events), `true` or `false`; one comment, updated on each run |
| `github-token` | `github.token` | Token for the comment |
| `upload` | `true` | Upload the report directory as an artifact |
| `artifact-name` | `plumbgate-report` | Artifact name; also keeps several PlumbGate comments on one PR apart |
| `fail` | `true` | Fail the step on findings. Input errors (exit 2, 3) always fail |

## Outputs and exit codes

`exit-code` is PlumbGate's own exit code, not collapsed to 0/1:

| Code | Meaning |
|---|---|
| `0` | Lint clean, all tests passed, every check allowed |
| `1` | A lint warning, a failed test, or a check that was denied |
| `4` | A check was **held for approval** |
| `2` | Bad input: a missing or invalid policy or test file, a check without `check-policy` |
| `3` | Runtime error |

With several results the most serious wins, in the order 3, 2, 4, 1. When `fail` is `true` the step
fails **with that exit code**, so a held call fails with `4`. Also `passed` (`"true"` for 0) and
`report-dir`.

On pull requests from forks the token is read-only; the comment step then prints a warning and the
job continues.

This repository runs the action on itself in `.github/workflows/action.yml`, including a check that
a held call ends with exit code 4.
