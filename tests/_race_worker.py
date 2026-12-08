"""Helper process for the adversarial tests (not a test module).

usage: _race_worker.py MODE WORKDIR REQUEST_ID START_EPOCH
  consume  wait until START_EPOCH, then try to run the approved refund through the Gate;
           on success create WORKDIR/ran.<pid>
  crash    consume the approval, then die inside the tool before it finishes
  audit    append 25 audit entries
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plumbgate import ApprovalQueue, AuditLog, Denied, Gate, Policy  # noqa: E402

POLICY = {
    "name": "race",
    "default": "deny",
    "rules": [{"action": "refund_order", "decision": "request_approval"}],
}
PARAMS = {"order_id": "A-1001", "amount": 40}


def main() -> int:
    mode, work, request_id, start = sys.argv[1], Path(sys.argv[2]), sys.argv[3], float(sys.argv[4])
    audit = AuditLog(work / "audit.jsonl")
    gate = Gate(Policy.from_dict(POLICY), ApprovalQueue(work / "queue.json"), audit)
    time.sleep(max(0.0, start - time.time()))
    if mode == "audit":
        for i in range(25):
            audit.record("decision", action="noop", pid=os.getpid(), i=i)
        return 0

    def tool(**_params):
        if mode == "crash":
            os._exit(77)  # hard kill: no cleanup, no "executed" audit record
        (work / f"ran.{os.getpid()}").write_text("ran", encoding="utf-8")

    try:
        gate.execute(tool, "refund_order", PARAMS, approval_id=request_id)
    except Denied:
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
