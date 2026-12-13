"""Every `plumbgate ...` command shown in the docs must parse with the real CLI parser.

Covers fenced code blocks and inline code in docs/*.md and examples/**/README.md, and fenced code
blocks in README.md. A flag or subcommand that does not exist fails this test.
"""
import re
import shlex
import unittest
from pathlib import Path

from plumbgate.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"```[a-z]*\n(.*?)```", re.S)
INLINE = re.compile(r"(?<!`)`(plumbgate [^`]+)`(?!`)")


def commands(path: Path, inline: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    found = [line.strip() for block in FENCE.findall(text) for line in block.splitlines()
             if line.strip().startswith("plumbgate ")]
    if inline:
        found += [c for c in INLINE.findall(FENCE.sub("", text)) if "..." not in c and "…" not in c]
    return found


def parses(line: str, name_ok: bool = False) -> str | None:
    """None when the command line parses, else why not. With name_ok, a bare command name in prose
    (`plumbgate test`) may leave out its required arguments, but every flag it shows must exist."""
    argv = shlex.split(line, comments=True)[1:]
    if argv[:1] == ["--debug"]:
        argv = argv[1:]
    if argv and argv[0] in ("run", "mcp-proxy") and "--" in argv:
        argv = argv[:argv.index("--")]
    import contextlib
    import io

    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            build_parser().parse_args(argv)
    except SystemExit as e:
        message = err.getvalue().strip().splitlines()[-1] if err.getvalue().strip() else f"exit {e.code}"
        if e.code == 0 or (name_ok and "arguments are required" in message):
            return None
        return message
    return None


class DocumentedCommandsTest(unittest.TestCase):
    def test_every_documented_command_parses(self):
        sources = [(p, True) for p in sorted((ROOT / "docs").glob("*.md"))]
        sources += [(p, True) for p in sorted((ROOT / "examples").glob("**/README.md"))]
        sources += [(ROOT / "README.md", False), (ROOT / "plugins" / "plumbgate" / "README.md", True)]
        checked = 0
        for path, inline in sources:
            fenced = set(commands(path, False))
            for line in commands(path, inline):
                with self.subTest(file=path.relative_to(ROOT).as_posix(), command=line):
                    self.assertIsNone(parses(line, name_ok=inline and line not in fenced), line)
                checked += 1
        self.assertGreater(checked, 60)  # the docs really were scanned


if __name__ == "__main__":
    unittest.main()
