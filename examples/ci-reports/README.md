# CI reports

`plumbgate test` writes reports for CI: JUnit XML (one `<testcase>` per policy test case), Markdown
(for a job summary or a pull-request comment), a self-contained HTML page, and JSON. This example
runs the support-refunds tests together with `failing.tests.json`, which expects a refund to be
allowed although the policy holds it, so you can see what a failure looks like.

## Run

```sh
plumbgate test examples/support-refunds/support-refunds.tests.json examples/ci-reports/failing.tests.json --format junit --format md --format html --format json --out examples/ci-reports/out
```

Expected: `8/9 passed`, exit `1`, and four files in `examples/ci-reports/out/`: `junit.xml`,
`report.md`, `report.html`, `report.json`. One format with `--out` writes one file:
`--format junit --out junit.xml`. See [docs/REPORTS.md](../../docs/REPORTS.md).
