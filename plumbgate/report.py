"""Policy test reports: JSON, JUnit XML, Markdown and HTML (`plumbgate test --format/--out`).

One suite per test file and one JUnit <testcase> per policy test case. Stdlib only.
"""
from __future__ import annotations

import html
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .policy import CaseResult

FORMATS = ("text", "json", "junit", "md", "html")
# File names used when several formats go to one --out directory.
FILE_NAMES = {"text": "report.txt", "json": "report.json", "junit": "junit.xml", "md": "report.md", "html": "report.html"}

Suite = tuple[str, Sequence[CaseResult]]  # (test file as given, its results)


def case_name(index: int, case: CaseResult) -> str:
    params = json.dumps(case.params, sort_keys=True) if case.params else "{}"
    return f"{index + 1}: {case.action} {params} expect={case.expect}"


def _totals(suites: Sequence[Suite]) -> tuple[int, int]:
    total = sum(len(results) for _, results in suites)
    return total, total - sum(r.passed for _, results in suites for r in results)


def to_text(suites: Sequence[Suite]) -> str:
    lines: list[str] = []
    for path, results in suites:
        if len(suites) > 1:
            lines.append(f"== {path}")
        lines += [f"{'PASS' if r.passed else 'FAIL'}  {r.action}  expect={r.expect}  actual={r.actual}" for r in results]
    total, failed = _totals(suites)
    return "\n".join([*lines, "", f"{total - failed}/{total} passed"]) + "\n"


def to_json(suites: Sequence[Suite]) -> str:
    total, failed = _totals(suites)
    data: dict[str, Any] = {
        "tool": "plumbgate", "version": __version__, "passed": failed == 0, "total": total, "failures": failed,
        "suites": [{"file": path, "cases": [{"name": case_name(i, r), **r.to_dict()} for i, r in enumerate(results)]}
                   for path, results in suites],
    }
    return json.dumps(data, indent=2) + "\n"


def to_junit(suites: Sequence[Suite]) -> str:
    total, failed = _totals(suites)
    root = ET.Element("testsuites", name="plumbgate", tests=str(total), failures=str(failed))
    for path, results in suites:
        suite = ET.SubElement(root, "testsuite", name=path, tests=str(len(results)),
                              failures=str(sum(not r.passed for r in results)), errors="0", skipped="0")
        for i, r in enumerate(results):
            case = ET.SubElement(suite, "testcase", classname=Path(path).stem, name=case_name(i, r))
            if not r.passed:
                failure = ET.SubElement(case, "failure", message=f"expected {r.expect}, got {r.actual}",
                                        type="DecisionMismatch")
                failure.text = f"action={r.action} params={json.dumps(r.params, sort_keys=True)} expect={r.expect} actual={r.actual}"
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def _md_cell(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def to_markdown(suites: Sequence[Suite]) -> str:
    total, failed = _totals(suites)
    verdict = "all passed" if failed == 0 else f"{failed} failed"
    lines = [f"## PlumbGate policy tests: {total - failed}/{total} passed ({verdict})", ""]
    for path, results in suites:
        lines += [f"### `{_md_cell(path)}`", "", "| Result | Action | Params | Expected | Actual |", "|---|---|---|---|---|"]
        for r in results:
            params = json.dumps(r.params, sort_keys=True) if r.params else ""
            lines.append(f"| {'PASS' if r.passed else '**FAIL**'} | `{_md_cell(r.action)}` | {_md_cell(params)} "
                         f"| {r.expect} | {r.actual} |")
        lines.append("")
    lines.append(f"<sub>plumbgate {__version__} · simulation only: no tool was run</sub>")
    return "\n".join(lines) + "\n"


def to_html(suites: Sequence[Suite]) -> str:
    total, failed = _totals(suites)
    e = html.escape
    parts = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>PlumbGate policy tests: {total - failed}/{total} passed</title>",
        "<style>body{font:15px/1.5 system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem}"
        "table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border-bottom:1px solid #ccc;padding:6px;text-align:left}"
        "code{font-family:ui-monospace,Consolas,monospace}.pass{color:#11734b}.fail{color:#b3261e;font-weight:700}</style>",
        "</head><body>",
        f"<h1>PlumbGate policy tests: {total - failed}/{total} passed</h1>",
    ]
    for path, results in suites:
        parts.append(f"<h2><code>{e(path)}</code></h2><table><thead><tr><th>Result</th><th>Action</th>"
                     "<th>Params</th><th>Expected</th><th>Actual</th></tr></thead><tbody>")
        for r in results:
            params = json.dumps(r.params, sort_keys=True) if r.params else ""
            cls, word = ("pass", "PASS") if r.passed else ("fail", "FAIL")
            parts.append(f'<tr><td class="{cls}">{word}</td><td><code>{e(r.action)}</code></td>'
                         f"<td><code>{e(params)}</code></td><td>{e(r.expect)}</td><td>{e(r.actual)}</td></tr>")
        parts.append("</tbody></table>")
    parts.append(f"<p><small>plumbgate {e(__version__)} · simulation only: no tool was run</small></p></body></html>")
    return "\n".join(parts) + "\n"


RENDERERS = {"text": to_text, "json": to_json, "junit": to_junit, "md": to_markdown, "html": to_html}


def render(fmt: str, suites: Sequence[Suite]) -> str:
    return RENDERERS[fmt](suites)


def write(formats: Sequence[str], suites: Sequence[Suite], out: str | Path) -> list[Path]:
    """One format: `out` is the file. Several: `out` is a directory that gets FILE_NAMES."""
    out = Path(out)
    if len(formats) == 1 and not out.is_dir():
        targets = [(formats[0], out)]
    else:
        out.mkdir(parents=True, exist_ok=True)
        targets = [(fmt, out / FILE_NAMES[fmt]) for fmt in formats]
    for fmt, target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(fmt, suites), encoding="utf-8", newline="\n")
    return [target for _, target in targets]
