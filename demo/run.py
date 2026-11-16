"""Evaluate the proposed actions in a fictional support ticket."""
import json
from pathlib import Path

ticket = json.loads(Path(__file__).with_name("fixture.json").read_text())
for action in ticket["actions"]:
    decision = ticket["policy"].get(action, "deny")
    print(f"{action:<16} {decision}")
