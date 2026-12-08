"""Exit codes follow the table shared by the Plumb apps: 1 = a check found something, 2 = could not do it."""

import json
from pathlib import Path

import pytest

from plumbgate import cli
from plumbgate.cli import main


def test_a_bad_test_file_exits_2_not_1(tmp_path, capsys):
    bad = tmp_path / "tests.json"
    bad.write_text(json.dumps({"policy": "missing-policy.json", "cases": []}), encoding="utf-8")
    assert main(["test", str(bad)]) == 2
    assert "error" in capsys.readouterr().err.lower()


def test_run_exits_2_when_the_gate_itself_fails(tmp_path, monkeypatch, capsys):
    policy = Path(__file__).resolve().parents[1] / "policies" / "support-refunds.json"

    def boom(*_a, **_k):
        raise RuntimeError("queue is locked")

    monkeypatch.setattr(cli.Gate, "execute", boom)
    argv = ["run", "--policy", str(policy), "--queue", str(tmp_path / "q.json"), "--audit", str(tmp_path / "a.jsonl"),
            "read_order", "--", "python", "-c", "pass"]
    assert main(argv) == 2
    assert "queue is locked" in capsys.readouterr().err
