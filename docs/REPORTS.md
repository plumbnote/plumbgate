---
title: Reports
---

# Reports

`plumbgate test` writes its results as text (default), JSON, JUnit XML, Markdown or HTML.

```sh
plumbgate test refunds.tests.json --format junit --out junit.xml
plumbgate test refunds.tests.json --format md
plumbgate test a.tests.json b.tests.json --format junit --format md --format html --format json --out reports
```

- `--format` can be given several times: `text`, `json`, `junit`, `md`, `html`.
- One format without `--out` prints the report to standard output (and nothing else), so it can be
  piped or redirected.
- One format with `--out FILE` writes that file and still prints the text results.
- Several formats need `--out DIR`; the directory gets `report.txt`, `report.json`, `junit.xml`,
  `report.md` and `report.html` (only the ones you asked for).
- Several test files are allowed; each becomes one suite.

The exit code does not depend on the format: `0` all passed, `1` a case failed, `2` a test or policy
file is broken (and then no report is written).

## JUnit

One `<testsuite>` per test file and **one `<testcase>` per policy test case**, named
`<n>: <action> <params> expect=<decision>`, with `classname` set to the test file's name. A failing
case has a `<failure>` with the expected and actual decision. Most CI systems (GitHub, GitLab,
Jenkins, Azure DevOps) show it as a test result.

## Markdown

A heading with the pass count and one table per test file. The GitHub Action puts it in the job
summary and in the pull-request comment.

## HTML

A single self-contained page (no scripts, no external files) with the same tables. Attach it as a
build artifact.

## JSON

```json
{"tool": "plumbgate", "version": "…", "passed": false, "total": 9, "failures": 1,
 "suites": [{"file": "a.tests.json", "cases": [{"name": "1: read_order {} expect=allow",
   "action": "read_order", "params": null, "expect": "allow", "actual": "allow", "passed": true}]}]}
```

Runnable example: [examples/ci-reports](https://github.com/plumbnote/plumbgate/tree/main/examples/ci-reports).
