"""Guided tours: one source for `plumbgate guide` and the desktop app's ? guide.

Each step names the screen (`page`: index in the app's sidebar) and, where there is one, the
widget it points at (`widget`: a Qt objectName that exists on that page). The CLI prints the
same steps with the equivalent commands.
"""
from __future__ import annotations

from dataclasses import dataclass

PAGES = ("Policy Studio", "Approval Queue", "Audit Trail", "Settings")


@dataclass(frozen=True)
class Step:
    title: str
    text: str
    page: int
    widget: str = ""
    command: str = ""  # the CLI equivalent, shown by `plumbgate guide`


@dataclass(frozen=True)
class Tour:
    title: str
    summary: str
    steps: tuple[Step, ...]


TOURS: dict[str, Tour] = {
    "policy": Tour("Policy Studio", "write a policy, try calls against it, keep tests", (
        Step("Open or create a policy",
             "Pick a policy file from the data directory, or browse the built-in templates (Ctrl+K, "
             "'Browse policy templates'). Every policy is default-deny: a call no rule names is denied.",
             0, "policyPicker", "plumbgate check --policy POLICY.json ACTION --explain"),
        Step("Edit the rules",
             "Each rule names an action and a decision: allow, request_approval or deny. The first rule "
             "that matches wins. Give every allow rule a params schema so only expected arguments pass.",
             0, "ruleTable", "plumbgate lint POLICY.json"),
        Step("Simulate a call",
             "Type an action and its params as JSON. The Studio shows the decision and the rule that made "
             "it. Nothing runs, nothing is queued or audited.",
             0, "simAction", "plumbgate check --policy POLICY.json refund_order --param-json amount=40 --explain"),
        Step("Keep decision tests",
             "Cases pin the decision for a call, so a later edit that changes it fails. Save them next to "
             "the policy and run them in CI.",
             0, "caseTable", "plumbgate test POLICY.tests.json --format junit --out junit.xml"),
        Step("Save",
             "Ctrl+S saves the policy. Invalid JSON or rules are listed under the table and never saved "
             "as 'allow'.",
             0, "btnSave", ""),
    )),
    "queue": Tour("Approval Queue", "review calls an agent was not allowed to make on its own", (
        Step("Held calls arrive here",
             "A request_approval decision holds the call and adds it to the queue with its exact params. "
             "The sidebar badge counts pending requests.",
             1, "queueTable", "plumbgate approvals list --status pending"),
        Step("Read the request",
             "The detail pane shows the action, every parameter and the risk reasons. An approval covers "
             "exactly these params, once.",
             1, "paramsView", ""),
        Step("Decide",
             "Enter your reviewer name and approve or reject. Cancel withdraws a pending request or revokes "
             "an approval that has not been used yet. Every review is written to the audit log.",
             1, "btnApprove", "plumbgate approvals approve REQUEST_ID --reviewer alice"),
        Step("The agent re-runs the call",
             "The caller retries the identical call with the approval id; it runs once and the approval is "
             "used up. A changed parameter needs a new approval.",
             1, "", "plumbgate run --policy POLICY.json --approval-id REQUEST_ID ACTION ... -- COMMAND"),
    )),
    "audit": Tour("Audit Trail", "search, verify and export what happened", (
        Step("Search and filter",
             "Every decision, hold, review and run is one line in audit.jsonl. Search it (Ctrl+F) or filter "
             "by event, decision and date.",
             2, "auditSearch", ""),
        Step("Inspect an entry",
             "Select a row to see its full JSON, including the hash that chains it to the entry before.",
             2, "auditDetail", ""),
        Step("Export",
             "Export the filtered view as JSON, CSV, Markdown or JSONL.",
             2, "btnExport", "plumbgate audit export --format csv --out audit.csv"),
        Step("Verify the chain",
             "Settings > Audit log > Verify re-checks the hash chain: an edited, removed or reordered "
             "entry is reported.",
             3, "verifyAuditBtn", "plumbgate audit verify"),
    )),
    "settings": Tour("Settings", "theme, reviewer name, update check and data directory", (
        Step("Theme and reviewer",
             "Choose System, Dark or Light. The reviewer name is remembered for the Approval Queue.",
             3, "themeCombo", ""),
        Step("Update check",
             "When on, the app asks GitHub once at start-up whether a newer release exists. Turn it off "
             "here or set PLUMBGATE_NO_UPDATE_CHECK=1.",
             3, "updateCheck", "plumbgate update-check"),
        Step("Data directory",
             "Policies, queue.json, audit.jsonl and settings.json live here (PLUMBGATE_HOME overrides it). "
             "The CLI uses the same files, so both see the same queue.",
             3, "dataDirLabel", ""),
    )),
}


def format_tour(key: str) -> str:
    tour = TOURS[key]
    lines = [f"{tour.title}: {tour.summary}", ""]
    for number, step in enumerate(tour.steps, 1):
        lines.append(f"{number}. {step.title}  [{PAGES[step.page]}]")
        lines.append(f"   {step.text}")
        if step.command:
            lines.append(f"   $ {step.command}")
        lines.append("")
    lines.append("In the desktop app, press ? (or F1) to take this tour on screen.")
    return "\n".join(lines)
