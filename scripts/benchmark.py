"""Measure how long PlumbGate takes to decide, gate and serve calls on this machine.

    python scripts/benchmark.py [--out docs/benchmark/RESULT.json]

Everything runs locally against examples/support-refunds/support-refunds.json; files go to a
temporary folder; nothing touches the network. Prints a Markdown table and, with --out, writes the
raw numbers and the machine description as JSON. docs/BENCHMARK.md quotes a run of this script.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plumbgate import ApprovalQueue, AuditLog, Gate, Policy, __version__  # noqa: E402
from plumbgate.batch import parse_tool_calls, simulate_batch  # noqa: E402

POLICY = ROOT / "examples" / "support-refunds" / "support-refunds.json"
CALLS = [  # allow, request_approval, deny (params), deny (default)
    ("read_order", {"order_id": "A-1001"}),
    ("refund_order", {"order_id": "A-1001", "amount": 40}),
    ("refund_order", {"order_id": "A-1001", "amount": 9000}),
    ("delete_order", {"order_id": "A-1001"}),
]


def per_call_us(fn, n: int, repeats: int = 5) -> dict:
    """Median and best of `repeats` runs of n calls, in microseconds per call."""
    runs = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn(n)
        runs.append((time.perf_counter() - start) / n * 1e6)
    return {"n": n, "repeats": repeats, "median_us": round(statistics.median(runs), 2), "best_us": round(min(runs), 2)}


def bench_evaluate(n: int) -> dict:
    policy = Policy.load(POLICY)

    def run(k: int) -> None:
        for i in range(k):
            action, params = CALLS[i % 4]
            policy.evaluate(action, params)

    return per_call_us(run, n)


def bench_gate(n: int, tmp: Path) -> dict:
    """Gate.execute for an allowed call: policy check, audit entries flushed and fsynced, tool run."""
    def run(k: int) -> None:
        folder = Path(tempfile.mkdtemp(dir=tmp))
        gate = Gate(Policy.load(POLICY), ApprovalQueue(folder / "queue.json"), AuditLog(folder / "audit.jsonl"))
        for _ in range(k):
            gate.execute(lambda **_: None, "read_order", {"order_id": "A-1001"})

    return per_call_us(run, n, repeats=3)


def bench_simulate(n: int) -> dict:
    lines = "\n".join(json.dumps({"action": a, "params": p}) for a, p in (CALLS * (n // 4 + 1))[:n])
    policy = Policy.load(POLICY)
    start = time.perf_counter()
    calls, skipped = parse_tool_calls(lines)
    simulate_batch(policy, calls, skipped)
    seconds = time.perf_counter() - start
    return {"n": n, "seconds": round(seconds, 3), "calls_per_second": round(n / seconds)}


def bench_process(argv: list[str], runs: int) -> dict:
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        subprocess.run(argv, cwd=ROOT, capture_output=True, check=True)
        times.append((time.perf_counter() - start) * 1000)
    return {"runs": runs, "median_ms": round(statistics.median(times), 1), "best_ms": round(min(times), 1)}


def bench_cli(runs: int) -> dict:
    """Wall time of one `python -m plumbgate check` process (interpreter start-up included)."""
    return bench_process([sys.executable, "-m", "plumbgate", "check", "--policy", str(POLICY), "read_order",
                          "--param", "order_id=A-1001"], runs)


def bench_mcp(n: int) -> dict:
    """Round trip of `check_call` over stdio to `plumbgate mcp`, one request at a time."""
    proc = subprocess.Popen([sys.executable, "-m", "plumbgate", "mcp"], cwd=ROOT, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def ask(i: int) -> None:
        action, params = CALLS[i % 4]
        msg = {"jsonrpc": "2.0", "id": i, "method": "tools/call",
               "params": {"name": "check_call", "arguments": {"policy": str(POLICY), "action": action, "params": params}}}
        proc.stdin.write(json.dumps(msg).encode() + b"\n")
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        assert reply["id"] == i and not reply["result"]["isError"], reply

    ask(0)  # warm up
    times = []
    for i in range(1, n + 1):
        start = time.perf_counter()
        ask(i)
        times.append((time.perf_counter() - start) * 1000)
    proc.stdin.close()
    proc.wait(timeout=10)
    return {"n": n, "median_ms": round(statistics.median(times), 3), "p95_ms": round(sorted(times)[int(n * 0.95) - 1], 3)}


def machine() -> dict:
    return {"os": platform.platform(), "machine": platform.machine(), "processor": platform.processor(),
            "cpus": os.cpu_count(), "python": platform.python_version(), "implementation": platform.python_implementation(),
            "plumbgate": __version__}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="Also write the results as JSON here")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        results = {
            "machine": machine(),
            "date": time.strftime("%Y-%m-%d"),
            "evaluate": bench_evaluate(100_000),
            "gate_allowed_call": bench_gate(300, Path(tmp)),
            "simulate": bench_simulate(100_000),
            "python_startup": bench_process([sys.executable, "-c", "pass"], 20),
            "cli_check": bench_cli(20),
            "mcp_check_call": bench_mcp(500),
        }
    r = results
    print(f"Machine: {r['machine']['os']}, {r['machine']['processor'] or r['machine']['machine']}, "
          f"{r['machine']['cpus']} logical CPUs, {r['machine']['implementation']} {r['machine']['python']}, "
          f"plumbgate {r['machine']['plumbgate']}\n")
    print("| Measurement | Result |\n|---|---|")
    print(f"| `Policy.evaluate`, 4 call kinds, {r['evaluate']['n']:,} calls × {r['evaluate']['repeats']} | "
          f"{r['evaluate']['median_us']} µs per call (median run; best {r['evaluate']['best_us']}) |")
    print(f"| `Gate.execute`, allowed call with audit write, {r['gate_allowed_call']['n']} calls × 3 | "
          f"{r['gate_allowed_call']['median_us'] / 1000:.2f} ms per call (median run; best "
          f"{r['gate_allowed_call']['best_us'] / 1000:.2f}) |")
    print(f"| `simulate`, {r['simulate']['n']:,}-line call log (parse + decide) | {r['simulate']['seconds']} s, "
          f"{r['simulate']['calls_per_second']:,} calls/s |")
    print(f"| `python -m plumbgate check`, one process, {r['cli_check']['runs']} runs | "
          f"{r['cli_check']['median_ms']} ms median (best {r['cli_check']['best_ms']}); `python -c pass` alone: "
          f"{r['python_startup']['median_ms']} ms |")
    print(f"| MCP `check_call` round trip over stdio, {r['mcp_check_call']['n']} requests | "
          f"{r['mcp_check_call']['median_ms']} ms median, {r['mcp_check_call']['p95_ms']} ms p95 |")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
