# Security Policy

## Supported versions

Security fixes go to the latest released minor version (currently 1.x).

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub: **Security → Report a vulnerability** on the repository page (private vulnerability reporting). Do not open a public issue or pull request for an unfixed vulnerability.

Include what you found, how to reproduce it, and the PlumbGate version. We aim to acknowledge reports within 7 days and to ship a fix or mitigation for confirmed issues as soon as practical.

## What counts as a security issue

Examples of in-scope reports:

- A way to make an action run that policy says to `deny`, or to run a `request_approval` action without an approval bound to that exact request.
- Reusing, replaying, or retargeting an approval (different params, or a second use).
- Tampering with or silently losing audit records.
- Any path where provider secrets (`api_key`, tokens, passwords) are read, displayed, logged, or written by PlumbGate.
- Code execution via crafted policy, queue, audit, settings, or provider files.

## Design notes

- Policies are default-deny; the loader rejects any other default.
- PlumbGate only **reads** `~/.plumbnote/providers.json` and `~/.plumbnote/settings.json` (theme), never writes to them, and strips secret-like keys immediately on load. It does not use the OS keyring or DPAPI and makes no network calls.
- Audit logs record the params the caller passes. Do not pass secrets as tool params.
- The Windows executable is currently unsigned; verify the SHA-256 published with each release.
- The queue and audit files are local, single-machine files, not a multi-writer service.
