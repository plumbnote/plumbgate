---
title: Benchmark
---

# Benchmark

How long PlumbGate takes to decide, gate and answer, measured with
[`scripts/benchmark.py`](https://github.com/plumbnote/plumbgate/blob/main/scripts/benchmark.py).
Run it yourself:

```sh
python scripts/benchmark.py --out result.json
```

## Method

All measurements use the [support-refunds policy](https://github.com/plumbnote/plumbgate/blob/main/examples/support-refunds/support-refunds.json)
(two rules with parameter constraints) and cycle through four calls: an allowed read, a held refund,
a refund denied by a parameter limit, and an unknown action denied by default. Files go to a
temporary folder; nothing uses the network.

- **`Policy.evaluate`**: 100,000 decisions in a loop, repeated 5 times; the median run, per call.
- **`Gate.execute`**: 300 allowed calls through the full gate (policy check, audit entries appended,
  flushed and `fsync`ed to disk, the tool run), repeated 3 times.
- **`simulate`**: a generated 100,000-line call log, parsed and decided once.
- **CLI**: 20 runs of `python -m plumbgate check` as a new process, next to 20 runs of
  `python -c pass` to show the interpreter's own start-up time.
- **MCP**: 500 `check_call` requests, one at a time, to `plumbgate mcp` over stdio (after one
  warm-up request); each loads the policy file again.

## Results

Measured on 13 December 2026 on a PC with a 13th Gen Intel Core i7-13700H (20 logical CPUs) and
32 GB RAM, Windows 11 (build 26300), CPython 3.11.8.
PlumbGate from this repository's `feat/plumbcheck-parity` branch
(version string 1.2.0). Raw numbers:
[2026-12-13-windows.json](https://github.com/plumbnote/plumbgate/blob/main/docs/benchmark/2026-12-13-windows.json).

| Measurement | Result |
|---|---|
| `Policy.evaluate`, 100,000 calls × 5 | **4.89 µs** per call (median run; best 4.12 µs) |
| `Gate.execute`, allowed call with audit write, 300 calls × 3 | **21.7 ms** per call (median run; best 20.7 ms) |
| `simulate`, 100,000-line call log | **1.52 s**, 65,709 calls/s |
| `python -m plumbgate check`, one process | **899 ms** median (best 777 ms); `python -c pass` alone: 408 ms |
| MCP `check_call` round trip over stdio | **2.35 ms** median, 3.62 ms p95 |

## What this means

- The decision itself is microseconds: the policy is never the slow part of a tool call.
- Gating a real call costs about 20 ms on this machine, almost all of it the audit log being
  `fsync`ed to disk on every write, so a crash cannot lose a decision. That cost depends on the
  disk and file system much more than on PlumbGate.
- A fresh `plumbgate` process is dominated by Python start-up and imports, and Windows start-up is
  slow on this machine (408 ms for an empty Python). Long-running integrations (the Python `Gate`,
  `mcp-proxy`, `plumbgate mcp`) pay it once.

These are numbers from one machine. Expect different absolute values elsewhere; run the script.
