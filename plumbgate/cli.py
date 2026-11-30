"""Command-line interface for PlumbGate."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .approvals import ApprovalError, ApprovalQueue
from .audit import AuditLog
from .batch import DECISIONS, export_batch_csv, load_tool_calls, simulate_batch
from .diff import diff_policies, format_diff
from .gate import ApprovalRequired, Denied, Gate
from .policy import CaseResult, Policy, PolicyError, run_tests


def _parse_params(param_list: list[str]) -> dict[str, Any]:
    """Parse --param k=v arguments into a dict, inferring types."""
    params = {}
    for item in param_list:
        if "=" not in item:
            raise ValueError(f"invalid param format (expected k=v): {item}")
        k, v = item.split("=", 1)
        # Try to infer type
        if v.lower() == "true":
            params[k] = True
        elif v.lower() == "false":
            params[k] = False
        elif v.lower() == "null" or v == "":
            params[k] = None
        else:
            try:
                if "." in v:
                    params[k] = float(v)
                else:
                    params[k] = int(v)
            except ValueError:
                params[k] = v
    return params


def cmd_check(args: argparse.Namespace) -> int:
    """Check an action against a policy."""
    policy = Policy.load(args.policy)
    params = _parse_params(args.param)
    decision = policy.evaluate(args.action, params)
    print(f"{args.action:<16} {decision.decision}  ({decision.reason})")
    if decision.decision == "allow":
        return 0
    elif decision.decision == "request_approval":
        return 3
    else:
        return 4


def cmd_test(args: argparse.Namespace) -> int:
    """Run decision tests from a test file."""
    try:
        results = run_tests(args.testfile)
    except PolicyError as e:
        print(f"Test file error: {e}", file=sys.stderr)
        return 1

    all_passed = True
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        if not r.passed:
            all_passed = False
        print(f"{status}  {r.action}  expect={r.expect}  actual={r.actual}")

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    print(f"\n{passed}/{total} passed")
    return 0 if all_passed else 1


def cmd_approvals(args: argparse.Namespace) -> int:
    """Manage approval queue."""
    queue = ApprovalQueue(args.queue)

    if args.approvals_cmd == "list":
        requests = queue.list(args.status)
        if not requests:
            print("no requests")
            return 0
        for r in requests:
            print(f"{r.id}  {r.status:<10}  {r.action}  {r.params}  requested_by={r.requested_by or '-'}")
        return 0

    elif args.approvals_cmd == "approve":
        try:
            queue.approve(args.id, args.reviewer, args.note)
            print(f"approved {args.id}")
            if args.audit:
                audit = AuditLog(args.audit)
                audit.record("approval_approved", request_id=args.id, reviewer=args.reviewer, note=args.note)
            return 0
        except (ApprovalError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1

    elif args.approvals_cmd == "reject":
        try:
            queue.reject(args.id, args.reviewer, args.note)
            print(f"rejected {args.id}")
            if args.audit:
                audit = AuditLog(args.audit)
                audit.record("approval_rejected", request_id=args.id, reviewer=args.reviewer, note=args.note)
            return 0
        except (ApprovalError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1

    return 2


def cmd_run(args: argparse.Namespace) -> int:
    """Run a command with policy enforcement."""
    policy = Policy.load(args.policy)
    queue = ApprovalQueue(args.queue)
    audit = AuditLog(args.audit)
    gate = Gate(policy, queue, audit)

    params = _parse_params(args.param)

    approval_id = getattr(args, "approval_id", None)
    if approval_id:
        params["approval_id"] = approval_id

    # Create a tool function that runs the command
    def tool_fn(**kwargs: Any) -> subprocess.CompletedProcess:
        # Remove approval_id if present (consumed by gate)
        kwargs.pop("approval_id", None)
        result = subprocess.run(
            args.command,
            capture_output=False,  # Pass through stdout/stderr
        )
        return result

    try:
        result = gate._execute(tool_fn, args.action, params)
        return result.returncode
    except ApprovalRequired as e:
        print(e.request_id)
        return 3
    except Denied as e:
        return 4
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def cmd_audit(args: argparse.Namespace) -> int:
    """Export audit log."""
    audit = AuditLog(args.audit)
    malformed = audit.export(fmt=args.format, out=args.out)
    if malformed:
        print(f"Warning: {malformed} malformed lines skipped", file=sys.stderr)
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    """Replay a JSONL tool-call log against a policy. Nothing is executed or audited."""
    policy = Policy.load(args.policy)
    calls, skipped = load_tool_calls(args.calls)
    result = simulate_batch(policy, calls, skipped)
    print(f"{'action':<24} {'allow':>7} {'approval':>9} {'deny':>6}")
    for action, counts in sorted(result.by_action().items()):
        print(f"{action:<24} {counts['allow']:>7} {counts['request_approval']:>9} {counts['deny']:>6}")
    totals = result.counts
    print(f"{'TOTAL':<24} {totals['allow']:>7} {totals['request_approval']:>9} {totals['deny']:>6}")
    for line, reason in result.skipped:
        print(f"skipped line {line}: {reason}", file=sys.stderr)
    if args.csv:
        export_batch_csv(result, args.csv)
    # --fail-on deny fails on deny only; --fail-on request_approval also fails on deny.
    failing = DECISIONS[DECISIONS.index(args.fail_on):] if args.fail_on else ()
    return 1 if any(totals[d] for d in failing) else 0


def cmd_diff(args: argparse.Namespace) -> int:
    """Show how NEW differs from OLD; exit 1 if anything differs (like diff)."""
    calls = load_tool_calls(args.calls)[0] if args.calls else None
    result = diff_policies(Policy.load(args.old), Policy.load(args.new), calls)
    print(format_diff(result))
    return 1 if result.changed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="plumbgate", description="PlumbGate CLI")
    parser.add_argument("--version", action="version", version=f"plumbgate {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # check
    p_check = subparsers.add_parser("check", help="Check action against policy")
    p_check.add_argument("--policy", required=True, help="Policy file path")
    p_check.add_argument("action", help="Action name")
    p_check.add_argument("--param", action="append", default=[], help="Parameters as k=v (repeatable)")
    p_check.set_defaults(func=cmd_check)

    # test
    p_test = subparsers.add_parser("test", help="Run decision tests")
    p_test.add_argument("testfile", help="Test file path")
    p_test.set_defaults(func=cmd_test)

    # approvals
    p_appr = subparsers.add_parser("approvals", help="Manage approval queue")
    p_appr.add_argument("--queue", required=True, help="Queue file path")
    p_appr.add_argument("--audit", help="Optional audit log to record events")
    appr_sub = p_appr.add_subparsers(dest="approvals_cmd", required=True)

    p_list = appr_sub.add_parser("list", help="List requests")
    p_list.add_argument("--status", help="Filter by status")
    p_list.set_defaults(func=cmd_approvals)

    p_approve = appr_sub.add_parser("approve", help="Approve a request")
    p_approve.add_argument("id", help="Request ID")
    p_approve.add_argument("--reviewer", required=True, help="Reviewer name")
    p_approve.add_argument("--note", help="Optional note")
    p_approve.set_defaults(func=cmd_approvals)

    p_reject = appr_sub.add_parser("reject", help="Reject a request")
    p_reject.add_argument("id", help="Request ID")
    p_reject.add_argument("--reviewer", required=True, help="Reviewer name")
    p_reject.add_argument("--note", help="Optional note")
    p_reject.set_defaults(func=cmd_approvals)

    # run
    p_run = subparsers.add_parser("run", help="Run command with policy enforcement")
    p_run.add_argument("--policy", required=True, help="Policy file path")
    p_run.add_argument("--queue", required=True, help="Queue file path")
    p_run.add_argument("--audit", required=True, help="Audit log file path")
    p_run.add_argument("--approval-id", dest="approval_id", help="Existing approval ID to consume")
    p_run.add_argument("action", help="Action name")
    p_run.add_argument("--param", action="append", default=[], help="Parameters as k=v (repeatable)")
    p_run.set_defaults(func=cmd_run)

    # audit export
    p_audit = subparsers.add_parser("audit", help="Audit log operations")
    audit_sub = p_audit.add_subparsers(dest="audit_cmd", required=True)
    p_export = audit_sub.add_parser("export", help="Export audit log")
    p_export.add_argument("--audit", required=True, help="Audit log file path")
    p_export.add_argument("--format", choices=["jsonl", "json", "csv", "md"], default="jsonl")
    p_export.add_argument("--out", help="Output file (default: stdout)")
    p_export.set_defaults(func=cmd_audit)

    # simulate
    p_sim = subparsers.add_parser("simulate", help="Replay a JSONL tool-call log against a policy (dry run)")
    p_sim.add_argument("--policy", required=True, help="Policy file path")
    p_sim.add_argument("calls", help="JSONL file: one {\"action\": ..., \"params\": {...}} per line")
    p_sim.add_argument("--csv", help="Also write per-call results to this CSV file")
    p_sim.add_argument("--fail-on", choices=["deny", "request_approval"],
                       help="Exit 1 if any call gets this decision (request_approval also counts deny)")
    p_sim.set_defaults(func=cmd_simulate)

    # diff
    p_diff = subparsers.add_parser("diff", help="Compare two policies")
    p_diff.add_argument("old", help="Old policy file")
    p_diff.add_argument("new", help="New policy file")
    p_diff.add_argument("--calls", help="JSONL tool-call log: also list calls whose decision changes")
    p_diff.set_defaults(func=cmd_diff)

    argv = list(sys.argv[1:] if argv is None else argv)
    # `run` takes the external command after a literal `--`; split it off before argparse
    # so that --param options placed before `--` are never swallowed into the command.
    command: list[str] = []
    if argv and argv[0] == "run":
        if "--" not in argv:
            parser.error("run: missing '-- COMMAND ...' (put the command after a literal --)")
        sep = argv.index("--")
        argv, command = argv[:sep], argv[sep + 1:]
        if not command:
            parser.error("run: COMMAND is empty")

    args = parser.parse_args(argv)
    if args.command == "run":
        args.command = command
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())