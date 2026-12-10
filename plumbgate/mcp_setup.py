"""`plumbgate mcp setup` and `plumbgate skill`: connect MCP clients and install the Claude skill."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

NAME = "plumbgate"
SKILL = Path(__file__).with_name("skill") / "SKILL.md"
WRITES = ("claude-desktop", "cursor", "gemini")  # clients whose JSON config file we merge into
PRINTS = {  # clients that own their config: print their own command, never run it
    "claude-code": ["claude", "mcp", "add", "--scope", "user", NAME, "--"],
    "codex": ["codex", "mcp", "add", NAME, "--"],
    "opencode": ["opencode", "mcp", "add", NAME, "--"],
}
CLIENTS = (*WRITES, "vscode", *PRINTS)
LABELS = {"claude-desktop": "Claude Desktop", "cursor": "Cursor", "gemini": "Gemini CLI", "vscode": "VS Code",
          "claude-code": "Claude Code", "codex": "Codex CLI", "opencode": "OpenCode"}


def entry() -> dict[str, Any]:
    # Absolute interpreter: clients start servers without the shell PATH.
    return {"command": sys.executable, "args": ["-m", NAME, "mcp"]}


def _join(argv: list[str]) -> str:
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def config_path(client: str) -> Path:
    home = Path.home()
    if client == "cursor":
        return home / ".cursor" / "mcp.json"
    if client == "gemini":
        return home / ".gemini" / "settings.json"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return home / ".config" / "Claude" / "claude_desktop_config.json"


def snippet(client: str) -> str:
    if client in PRINTS:
        e = entry()
        return _join([*PRINTS[client], e["command"], *e["args"]])
    if client == "vscode":
        return json.dumps({"servers": {NAME: {"type": "stdio", **entry()}}}, indent=2)
    return json.dumps({"mcpServers": {NAME: entry()}}, indent=2)


def _atomic_write(path: Path, text: str) -> None:
    """Write text to path; an existing file is copied to <path>.bak first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_config(path: Path) -> bool:
    """Merge our server into mcpServers, keeping everything else. False when it was already there."""
    data: Any = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"{path} is not valid JSON ({e}); fix or move it and run this again. Nothing was changed.") from e
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise ValueError(f"{path}: expected a JSON object whose 'mcpServers' is an object; "
                             "fix it and run this again. Nothing was changed.")
    servers = data.setdefault("mcpServers", {})
    if servers.get(NAME) == entry():
        return False
    servers[NAME] = entry()
    _atomic_write(path, json.dumps(data, indent=2) + "\n")
    return True


def proxy_snippet() -> str:
    """How to put any other MCP server behind the gate (printed only)."""
    return json.dumps({"mcpServers": {"my-server-gated": {"command": sys.executable, "args": [
        "-m", NAME, "mcp-proxy", "--policy", "/path/to/policy.json", "--", "npx", "-y", "some-mcp-server"]}}}, indent=2)


def setup(client: str | None, print_only: bool) -> int:
    if client is None:
        print(f"Connect PlumbGate to an MCP client: plumbgate mcp setup --client <client>  ({', '.join(CLIENTS)})\n")
        for c in CLIENTS:
            if c in WRITES:
                what = f"adds '{NAME}' to {config_path(c)}"
            elif c == "vscode":
                what = "prints a .vscode/mcp.json snippet"
            else:
                what = f"prints the command to run: {snippet(c)}"
            print(f"  {c:<15} {LABELS[c]}: {what}")
        print("\nNothing was changed. To gate another MCP server instead, run it through mcp-proxy:")
        print(proxy_snippet())
        return 0
    if client in PRINTS:
        print(f"Run this to add PlumbGate to {LABELS[client]}:\n{snippet(client)}")
    elif client == "vscode":
        print(f"Put this in .vscode/mcp.json (merge into 'servers' if the file exists):\n{snippet(client)}")
    elif print_only:
        print(f"Add this to {config_path(client)}:\n{snippet(client)}")
    else:
        path = config_path(client)
        changed = write_config(path)
        print(f"{'Added' if changed else 'Already set up:'} '{NAME}' in {path}: {json.dumps(entry())}")
        print(f"Restart {LABELS[client]} to load it.")
    return 0


def skill_install() -> int:
    target = Path.home() / ".claude" / "skills" / NAME / "SKILL.md"
    text = SKILL.read_text(encoding="utf-8")
    if target.exists() and target.read_text(encoding="utf-8") == text:
        print(f"Already installed: {target}")
        return 0
    _atomic_write(target, text)
    print(f"Installed the PlumbGate skill: {target}\nRestart Claude Code to load it.")
    return 0
