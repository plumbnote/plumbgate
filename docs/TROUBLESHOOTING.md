---
title: Troubleshooting
---

# Troubleshooting

Every error is one line on standard error. Add `--debug` (first, before the command) or set
`PLUMB_DEBUG=1` to see the traceback. The exit code tells you the kind of problem:

| Exit | Meaning |
|---|---|
| `0` | Allowed / passed / clean |
| `1` | Denied, or a check found something (lint warning, failed test, broken audit chain, a diff) |
| `2` | Bad input: flags, a missing or invalid policy / test / queue file, an unknown request id |
| `3` | Runtime: the queue is busy or unwritable, a program cannot be started, an internal error |
| `4` | Held for approval |
| `130` | Interrupted (Ctrl-C) |

## "plumbgate" behaves like an older version

Old exit codes (denied as `4`), or `guide`, `mcp` or `--format` missing? Another, older copy is
earlier on your `PATH`, for example from an earlier one-line install.

```sh
plumbgate --version
```

On Windows `where plumbgate` lists every copy, on macOS / Linux `which -a plumbgate`. Remove the old
one (the one-line installer's copy lives in `%LOCALAPPDATA%\PlumbGate` or
`~/.local/share/plumbgate`) or upgrade it: `pip install --upgrade plumbgate`.

## `error: …: default-deny is a hard invariant; 'default' must be 'deny'` (exit 2)

Every policy must have `"default": "deny"`. Allow what you need with rules instead.

## `error: file not found: policy.json` (exit 2)

The path is relative to the directory you run the command in. In a test file, `"policy"` is relative
to the **test file**.

## A number parameter is denied: `parameter 'amount' must be of type number`

`--param amount=40` always passes the string `"40"`. Use `--param-json amount=40` for numbers,
booleans, `null`, lists and objects. PlumbGate prints a `hint:` line when this is the cause.

## `Test file error: …: 'policy' must be a string` (exit 2)

You passed a policy to `plumbgate test`. `test` takes a **test file**
(`{"policy": "…", "cases": […]}`); for a policy use `plumbgate lint` or `plumbgate check`.

## `error: several --format values need --out DIR` (exit 2)

One `--format` prints to the terminal; several need a directory to write into. See
[Reports](REPORTS.md).

## `error: command not found: …; command NOT run` (exit 3)

`plumbgate run` only starts a program it can find on `PATH` (it binds the approval to that exact
program). Give the full path, or install the program.

## `run: missing '-- COMMAND ...'` (exit 2)

Put the command after a literal `--`: `plumbgate run --policy p.json read_order -- python script.py`.

## A held call does not run after I approved it

The retry must be the **identical** call: same action, same parameters, and for `run` the same
command line, working directory and program. A different call is blocked with
`fingerprint mismatch`. An approval works once and expires one hour after the request was made.
Check its state with `plumbgate approvals list`.

## `error: request … not found` (exit 2)

The id is not in this queue. The CLI and the desktop app use `$PLUMBGATE_HOME` (default
`~/.plumbgate`); a different `PLUMBGATE_HOME` or a `--queue` flag means a different queue.

## The held call does not appear in the desktop app

The app shows the queue in its data directory (shown in the status bar and in Settings). Start the
agent and the app with the same `PLUMBGATE_HOME`, and do not pass another `--queue` to `run` or
`mcp-proxy`.

## `audit log FAILED verification` (exit 1)

An entry was edited, removed or reordered, or a line was half-written by a crash; the `PROBLEM`
lines say which. A log started by a version before 1.2 has entries without a hash: use
`plumbgate audit verify --allow-legacy` or start a new log.

## The MCP client does not show PlumbGate's tools

- Restart the client after `plumbgate mcp setup`.
- Run the server by hand: `plumbgate mcp` should print `plumbgate mcp …: serving on stdio` on
  standard error and wait for input (Ctrl-C to stop).
- `plumbgate mcp setup --client cursor --print` (with your client) shows exactly what was written.
- The plugin uses `uvx`: install [uv](https://docs.astral.sh/uv/), or use `plumbgate mcp setup`.

## `error: cannot start the MCP server` (exit 3)

`mcp-proxy` could not start the command after `--`. Use the full path to the server program.

## The desktop app does not start

The app needs the GUI extra: `pip install "plumbgate[gui]"`. `plumbgate-gui --selftest` opens and
closes the window without showing it and exits `0` when Qt works. On Linux, Qt needs the system
libraries `libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1`.

## The app shows "PlumbGate X is available"

That is the update check. Nothing was downloaded. Turn it off in **Settings → Updates** or with
`PLUMBGATE_NO_UPDATE_CHECK=1` ([Privacy](PRIVACY.md)).

## Still stuck?

`plumbgate guide` walks through each screen. Ask in an issue: see
[SUPPORT.md](https://github.com/plumbnote/plumbgate/blob/main/SUPPORT.md).
