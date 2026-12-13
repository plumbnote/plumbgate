"""Command-line interface for PlumbGate."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import traceback
from typing import Any

from . import __version__, paths
from .approvals import ApprovalError, ApprovalQueue
from .audit import AuditLog
from .batch import DECISIONS, export_batch_csv, load_tool_calls, simulate_batch
from .diff import diff_policies, format_diff
from .gate import ApprovalRequired, Denied, Gate
from .policy import Policy, PolicyError, run_tests


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not valid JSON data")


def _parse_params(param_list: list[str], json_list: list[str] = ()) -> dict[str, Any]:
    """Parse ``--param k=v`` (always a string) and ``--param-json k=<json>`` (typed) into a dict.

    Values are never guessed: ``--param account=007`` is the string "007", so a string
    ``match`` in a deny rule still matches it.
    """
    params: dict[str, Any] = {}
    for item, typed in [(p, False) for p in param_list] + [(p, True) for p in json_list]:
        if "=" not in item:
            raise ValueError(f"invalid param format (expected k=v): {item}")
        k, v = item.split("=", 1)
        if k in params:
            raise ValueError(f"parameter '{k}' given more than once")
        if typed:
            try:
                params[k] = json.loads(v, parse_constant=_reject_constant)
            except ValueError as e:
                raise ValueError(f"--param-json {k}: {e}") from e
        else:
            params[k] = v
    return params


# Exit codes (README, "Exit codes"): the suite table plus one PlumbGate code, HELD.
EXIT_OK = 0
EXIT_DENIED = 1  # the result is negative: denied, a failed test, a lint warning, a broken chain, a diff
EXIT_USAGE = 2  # bad flags, bad policy / test / queue file, unknown request id
EXIT_RUNTIME = 3  # I/O failure, busy queue, a program that cannot be started, an internal error
EXIT_HELD = 4  # PlumbGate only: held for human approval; approve it, then re-run with --approval-id
EXIT_INTERRUPTED = 130


def _error_code(e: BaseException) -> int:
    """2 for something the user can fix in the input, 3 for the environment."""
    cause = e.__cause__ if isinstance(e, ApprovalError) and e.__cause__ else e
    if isinstance(cause, (FileNotFoundError, IsADirectoryError, NotADirectoryError)):
        return EXIT_USAGE  # a path the user gave does not exist
    return EXIT_RUNTIME if isinstance(cause, OSError) else EXIT_USAGE  # OSError includes LockTimeout


SIMULATION_NOTE = "[SIMULATION] policy evaluated only: no tool was run, nothing was queued or audited"


def _simulation_note() -> None:
    print(SIMULATION_NOTE, file=sys.stderr)


def _load_policy(path: str) -> Policy:
    """Policy.load with a message that names the file when it is not JSON."""
    try:
        return Policy.load(path)
    except ValueError as e:  # JSONDecodeError, UnicodeDecodeError
        raise PolicyError(f"{path}: not valid JSON ({e})") from e


def _type_hint(decision: Any, string_params: list[str]) -> None:
    """A --param value is always a string; say how to pass a number or boolean when that is why it failed."""
    if decision.decision != "deny" or not decision.reason.startswith("invalid parameters"):
        return
    for item in string_params:
        name = item.split("=", 1)[0]
        if f"parameter '{name}' must be" in decision.reason and "string" not in decision.reason:
            print(f"hint: --param {name}=... is always a string; use --param-json {item} for a number, "
                  "boolean or list", file=sys.stderr)


def cmd_check(args: argparse.Namespace) -> int:
    """Check an action against a policy."""
    policy = _load_policy(args.policy)
    params = _parse_params(args.param, args.param_json)
    decision, trace, warnings = policy.explain(args.action, params)
    print(f"{args.action:<16} {decision.decision}  ({decision.reason})")
    if args.explain:
        print(f"policy {policy.name}: {sum(r['action'] == args.action for r in policy.rules)} "
              f"rule(s) for '{args.action}', first match wins")
        for line in trace:
            print(f"  {line}")
        for warning in warnings:
            print(f"warning: {warning}")
    _type_hint(decision, args.param)
    _simulation_note()
    if decision.decision == "allow":
        return EXIT_OK
    return EXIT_HELD if decision.decision == "request_approval" else EXIT_DENIED


def cmd_test(args: argparse.Namespace) -> int:
    """Run decision tests from a test file."""
    try:
        results = run_tests(args.testfile)
    except PolicyError as e:
        print(f"Test file error: {e}", file=sys.stderr)
        return 2
    except ValueError as e:  # JSONDecodeError, UnicodeDecodeError
        print(f"Test file error: {args.testfile}: not valid JSON ({e})", file=sys.stderr)
        return 2

    all_passed = True
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        if not r.passed:
            all_passed = False
        print(f"{status}  {r.action}  expect={r.expect}  actual={r.actual}")

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    print(f"\n{passed}/{total} passed")
    _simulation_note()
    return 0 if all_passed else 1


def cmd_lint(args: argparse.Namespace) -> int:
    """Report unreachable / conflicting rules. Exit 1 if any."""
    warnings = _load_policy(args.policy).lint()
    for warning in warnings:
        print(warning)
    if not warnings:
        print("no conflicts: every rule is reachable")
    return 1 if warnings else 0


def cmd_approvals(args: argparse.Namespace) -> int:
    """Manage approval queue."""
    queue = ApprovalQueue(args.queue or paths.queue_path())
    audit_file = args.audit or (paths.audit_path() if args.queue is None else None)

    if args.approvals_cmd == "list":
        requests = queue.list(args.status, strict=True)  # a corrupt file is an error, not "no requests"
        if not requests:
            print("no requests")
            return 0
        for r in requests:
            print(
                f"{r.id}  {r.status:<10}  {r.action}  {r.params}  "
                f"policy={r.policy or '-'}  reason={r.reason or '-'}  expires_at={r.expires_at or '-'}"
            )
        return 0

    review = getattr(queue, args.approvals_cmd)  # approve | reject | cancel
    try:
        request = review(args.id, args.reviewer, args.note, audit=AuditLog(audit_file) if audit_file else None)
    except (ApprovalError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return _error_code(e)
    print(f"{request.status} {args.id}")
    return 0


_CMD_META = set('"%&|<>^!\r\n')


def _batch_file_problem(exe: str, args: list[str]) -> str | None:
    """Windows starts .bat/.cmd files through cmd.exe, which re-parses the command line: an argument
    like `a"&calc` would run a second command the reviewer approved as data. Refuse those."""
    if os.name != "nt" or not exe.lower().endswith((".bat", ".cmd")):
        return None
    for value in [exe, *args]:
        if _CMD_META & set(value):
            return (f"refusing to start a batch file with the argument {value!r}: cmd.exe would interpret "
                    "one of \" % & | < > ^ ! or a line break in it")
    return None


def cmd_run(args: argparse.Namespace) -> int:
    """Run a command with policy enforcement."""
    policy = _load_policy(args.policy)
    queue = ApprovalQueue(args.queue)
    audit = AuditLog(args.audit)
    gate = Gate(policy, queue, audit, redact=args.redact)

    params = _parse_params(args.param, args.param_json)

    def tool_fn(argv: list[str], exe: str, **_params: Any) -> subprocess.CompletedProcess:
        # Runs the bound argv with argv[0] replaced by the bound program path: on Windows `which` finds
        # `npm` -> npm.cmd or a .cmd in the working directory, which CreateProcess cannot start by name.
        return subprocess.run([exe, *argv[1:]], capture_output=False)

    # The command line, the working directory and the program argv[0] resolves to are bound into
    # the request: the same argv run from another directory or PATH is another command.
    exe = shutil.which(args.command[0])
    if not exe:
        # Never let the OS do its own (unbound) lookup, and never queue a command that cannot start.
        print(f"error: command not found: {args.command[0]}; command NOT run", file=sys.stderr)
        return EXIT_RUNTIME
    exe = os.path.abspath(exe)
    unsafe = _batch_file_problem(exe, args.command[1:])
    if unsafe:
        print(f"error: {unsafe}; command NOT run", file=sys.stderr)
        return EXIT_USAGE
    bind = {"argv": list(args.command), "cwd": os.getcwd(), "exe": exe}
    try:
        result = gate.execute(tool_fn, args.action, params, approval_id=args.approval_id, bind=bind)
    except ApprovalRequired as e:
        print(e.request_id)
        print(f"[ENFORCED] {args.action}: held for approval; command NOT run. "
              f"Approve it, then re-run with --approval-id {e.request_id}", file=sys.stderr)
        return EXIT_HELD
    except Denied as e:
        cause = f" ({e.__cause__})" if e.__cause__ else ""
        print(f"[ENFORCED] {e}{cause}; command NOT run", file=sys.stderr)
        _type_hint(e.decision, args.param)
        return EXIT_DENIED
    except OSError as e:  # the program could not be started, or the queue / audit log failed
        print(f"error: {e}", file=sys.stderr)
        return EXIT_RUNTIME
    # The command ran: pass its own code through. A signal death (negative on POSIX) becomes 128+N.
    return 128 - result.returncode if result.returncode < 0 else result.returncode


def cmd_audit_verify(args: argparse.Namespace) -> int:
    """Verify the audit log hash chain. Exit 1 on any problem."""
    result = AuditLog(args.audit).verify(allow_legacy=args.allow_legacy)
    for problem in result.problems:
        print(f"PROBLEM  {problem}")
    print(f"{result.entries} entries, {result.chained} chained, {result.legacy} without hash (unverifiable)")
    print(f"head {result.head}")
    print("audit log OK: hash chain intact" if result.ok else "audit log FAILED verification")
    return 0 if result.ok else 1


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import main as demo_main

    return demo_main(args.dir)


def cmd_mcp_proxy(args: argparse.Namespace) -> int:
    from .mcp_proxy import run_proxy

    gate = Gate(_load_policy(args.policy), ApprovalQueue(args.queue), AuditLog(args.audit), redact=args.redact)
    print(f"plumbgate mcp-proxy: policy {args.policy}, queue {args.queue}, audit {args.audit}", file=sys.stderr)
    try:
        return run_proxy(gate, args.command)
    except OSError as e:  # the server command could not be started
        print(f"error: cannot start the MCP server: {e}", file=sys.stderr)
        return EXIT_RUNTIME


def cmd_audit(args: argparse.Namespace) -> int:
    """Export audit log."""
    audit = AuditLog(args.audit)
    malformed = audit.export(fmt=args.format, out=args.out)
    if malformed:
        print(f"Warning: {malformed} malformed lines skipped", file=sys.stderr)
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    """Replay a JSONL tool-call log against a policy. Nothing is executed or audited."""
    policy = _load_policy(args.policy)
    calls, skipped = load_tool_calls(args.calls)
    if not calls:  # otherwise --fail-on would pass on an empty or unreadable log
        for line, reason in skipped:
            print(f"skipped line {line}: {reason}", file=sys.stderr)
        print(f"error: {args.calls}: no tool calls to simulate", file=sys.stderr)
        return EXIT_USAGE
    result = simulate_batch(policy, calls, skipped)
    print(f"{'action':<24} {'allow':>7} {'approval':>9} {'deny':>6}")
    for action, counts in sorted(result.by_action().items()):
        print(f"{action:<24} {counts['allow']:>7} {counts['request_approval']:>9} {counts['deny']:>6}")
    totals = result.counts
    print(f"{'TOTAL':<24} {totals['allow']:>7} {totals['request_approval']:>9} {totals['deny']:>6}")
    for line, reason in result.skipped:
        print(f"skipped line {line}: {reason}", file=sys.stderr)
    _simulation_note()
    if args.csv:
        export_batch_csv(result, args.csv)
    # --fail-on deny fails on deny only; --fail-on request_approval also fails on deny.
    failing = DECISIONS[DECISIONS.index(args.fail_on):] if args.fail_on else ()
    return 1 if any(totals[d] for d in failing) else 0


def cmd_diff(args: argparse.Namespace) -> int:
    """Show how NEW differs from OLD; exit 1 if anything differs (like diff)."""
    calls = load_tool_calls(args.calls)[0] if args.calls else None
    result = diff_policies(_load_policy(args.old), _load_policy(args.new), calls)
    print(format_diff(result))
    _simulation_note()
    return 1 if result.changed else 0


def _data_args(parser: argparse.ArgumentParser) -> None:
    """--queue / --audit default to the files the desktop app watches ($PLUMBGATE_HOME or ~/.plumbgate)."""
    parser.add_argument("--queue", default=str(paths.queue_path()), help="Queue file (default: %(default)s)")
    parser.add_argument("--audit", default=str(paths.audit_path()), help="Audit log (default: %(default)s)")
    parser.add_argument("--redact", action="append", default=[], metavar="PARAM",
                        help="Never write this parameter's value to the audit log or queue (repeatable)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="plumbgate",
        description="PlumbGate: deterministic policy and human approval for agent tool calls.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""commands:
  enforcement (runs or blocks something real): run, mcp-proxy, approvals
  simulation (evaluates only, no side effects): check, test, simulate, diff, lint

examples:
  plumbgate demo                                        try it, no setup
  plumbgate check --policy pol.json refund_order --param-json amount=40 --explain
  plumbgate run --policy pol.json refund_order --param-json amount=40 -- ./refund.sh 40
  plumbgate approvals list --status pending
  plumbgate approvals approve <id> --reviewer alice

exit codes:
  0 success; 1 denied, or a check found something (lint warnings, failed tests,
  broken audit chain, a diff, a simulate --fail-on hit); 2 usage or input error
  (bad flags, bad policy / test / queue file, unknown request); 3 runtime error
  (I/O, busy queue, program cannot start, internal error); 4 held for approval
  (PlumbGate only); 130 interrupted. `run` returns the wrapped command's own
  code when it ran.

Set PLUMB_DEBUG=1 or pass --debug for tracebacks.""",
    )
    parser.add_argument("--version", action="version", version=f"plumbgate {__version__}")
    parser.add_argument("--debug", action="store_true", help="Show tracebacks for errors (or set PLUMB_DEBUG=1)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # check
    p_check = subparsers.add_parser("check", help="[simulation] Check action against policy")
    p_check.add_argument("--policy", required=True, help="Policy file path")
    p_check.add_argument("action", help="Action name")
    p_check.add_argument("--param", action="append", default=[], help="String parameter k=v, never type-converted (repeatable)")
    p_check.add_argument("--param-json", action="append", default=[], metavar="K=JSON",
                       help="Typed parameter, value parsed as JSON: amount=40, ok=true, ids='[1,2]' (repeatable)")
    p_check.add_argument("--explain", action="store_true",
                         help="Show which rule decides and why, and warn when an allow rule is unconstrained")
    p_check.set_defaults(func=cmd_check)

    # test
    p_test = subparsers.add_parser("test", help="[simulation] Run decision (regression) tests")
    p_test.add_argument("testfile", help="Test file path")
    p_test.set_defaults(func=cmd_test)

    p_lint = subparsers.add_parser("lint", help="[simulation] Find conflicting / unreachable rules")
    p_lint.add_argument("policy", help="Policy file path")
    p_lint.set_defaults(func=cmd_lint)

    p_demo = subparsers.add_parser("demo", help="Run the end-to-end demo (real engine, simulated agent and tools)")
    p_demo.add_argument("--dir", help="Keep the demo's policy, queue and audit files in this directory")
    p_demo.set_defaults(func=cmd_demo)

    p_mcp = subparsers.add_parser(
        "mcp-proxy", help="[enforcement] Gate tools/call requests to a stdio MCP server (after --)",
        usage="plumbgate mcp-proxy --policy POLICY [options] -- SERVER_COMMAND [ARG ...]")
    p_mcp.add_argument("--policy", required=True, help="Policy file path")
    _data_args(p_mcp)
    p_mcp.set_defaults(func=cmd_mcp_proxy)

    # approvals
    p_appr = subparsers.add_parser("approvals", help="Manage approval queue")
    p_appr.add_argument("--queue", help=f"Queue file (default: {paths.queue_path()})")
    p_appr.add_argument("--audit", help=f"Audit log that records reviews (default: {paths.audit_path()} "
                                        "when --queue is not given either, else none)")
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

    p_cancel = appr_sub.add_parser("cancel", help="Cancel a pending request or revoke an unused approval")
    p_cancel.add_argument("id", help="Request ID")
    p_cancel.add_argument("--reviewer", required=True, help="Who is cancelling")
    p_cancel.add_argument("--note", help="Optional note")
    p_cancel.set_defaults(func=cmd_approvals)

    # run
    p_run = subparsers.add_parser("run", help="[enforcement] Run command only if the policy permits it",
                                  usage="plumbgate run --policy POLICY [options] ACTION -- COMMAND [ARG ...]")
    p_run.add_argument("--policy", required=True, help="Policy file path")
    _data_args(p_run)
    p_run.add_argument("--approval-id", dest="approval_id", help="Existing approval ID to consume")
    p_run.add_argument("action", help="Action name")
    p_run.add_argument("--param", action="append", default=[], help="String parameter k=v, never type-converted (repeatable)")
    p_run.add_argument("--param-json", action="append", default=[], metavar="K=JSON",
                       help="Typed parameter, value parsed as JSON: amount=40, ok=true, ids='[1,2]' (repeatable)")
    p_run.set_defaults(func=cmd_run)

    # audit export
    p_audit = subparsers.add_parser("audit", help="Audit log operations")
    audit_sub = p_audit.add_subparsers(dest="audit_cmd", required=True)
    p_export = audit_sub.add_parser("export", help="Export audit log")
    p_export.add_argument("--audit", default=str(paths.audit_path()), help="Audit log (default: %(default)s)")
    p_export.add_argument("--format", choices=["jsonl", "json", "csv", "md"], default="jsonl")
    p_export.add_argument("--out", help="Output file (default: stdout)")
    p_export.set_defaults(func=cmd_audit)
    p_verify = audit_sub.add_parser("verify", help="Verify the audit log hash chain (tamper evidence)")
    p_verify.add_argument("--audit", default=str(paths.audit_path()), help="Audit log (default: %(default)s)")
    p_verify.add_argument("--allow-legacy", action="store_true",
                          help="Accept unhashed entries at the start of a log begun by a pre-1.2 version")
    p_verify.set_defaults(func=cmd_audit_verify)

    # simulate
    p_sim = subparsers.add_parser("simulate", help="[simulation] Replay a JSONL tool-call log against a policy")
    p_sim.add_argument("--policy", required=True, help="Policy file path")
    p_sim.add_argument("calls", help="JSONL file: one {\"action\": ..., \"params\": {...}} per line")
    p_sim.add_argument("--csv", help="Also write per-call results to this CSV file")
    p_sim.add_argument("--fail-on", choices=["deny", "request_approval"],
                       help="Exit 1 if any call gets this decision (request_approval also counts deny)")
    p_sim.set_defaults(func=cmd_simulate)

    # diff
    p_diff = subparsers.add_parser("diff", help="[simulation] Compare two policies")
    p_diff.add_argument("old", help="Old policy file")
    p_diff.add_argument("new", help="New policy file")
    p_diff.add_argument("--calls", help="JSONL tool-call log: also list calls whose decision changes")
    p_diff.set_defaults(func=cmd_diff)

    argv = list(sys.argv[1:] if argv is None else argv)
    debug = os.environ.get("PLUMB_DEBUG") == "1"
    if argv[:1] == ["--debug"]:  # the only global option that can precede `run -- COMMAND`
        debug, argv = True, argv[1:]
    # `run` takes the external command after a literal `--`; split it off before argparse
    # so that --param options placed before `--` are never swallowed into the command.
    command: list[str] = []
    if argv and argv[0] in ("run", "mcp-proxy") and not {"-h", "--help"} & set(argv[:argv.index("--")] if "--" in argv else argv):
        if "--" not in argv:
            parser.error(f"{argv[0]}: missing '-- COMMAND ...' (put the command after a literal --)")
        sep = argv.index("--")
        argv, command = argv[:sep], argv[sep + 1:]
        if not command:
            parser.error(f"{argv[0]}: COMMAND is empty")

    args = parser.parse_args(argv)
    if args.command in ("run", "mcp-proxy"):
        args.command = command
    debug = debug or args.debug
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_INTERRUPTED
    except (PolicyError, ApprovalError, ValueError, OSError) as e:
        # Nothing ran: a broken policy / queue / input file never falls back to "allow".
        if debug:
            traceback.print_exc()
        if isinstance(e, FileNotFoundError) and e.filename:
            print(f"error: file not found: {e.filename}", file=sys.stderr)
        else:
            print(f"error: {e}", file=sys.stderr)
        return _error_code(e)
    except Exception as e:  # a bug: one line by default, the traceback on request
        if debug:
            traceback.print_exc()
        print(f"error: internal error: {type(e).__name__}: {e} (set PLUMB_DEBUG=1 for a traceback)", file=sys.stderr)
        return EXIT_RUNTIME


if __name__ == "__main__":
    sys.exit(main())