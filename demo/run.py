"""Run the PlumbGate end-to-end demo from a source checkout: python demo/run.py

Real policy engine, approval queue and audit log; simulated agent, tools and reviewer.
Same as `plumbgate demo` once installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plumbgate.demo import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
