# Security Policy

## Supported versions

Security fixes go to the latest release only.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub private vulnerability reporting: <https://github.com/plumbnote/plumbgate/security/advisories/new>. Do not open a public issue or pull request for an unfixed vulnerability, and do not send reports by email.

Include what you found, how to reproduce it, and the PlumbGate version. You will get a first reply within 7 days.

## What counts as a security issue

Examples of in-scope reports:

- A way to make an action run that policy says to `deny`, or to run a `request_approval` action without an approval bound to that exact request.
- Reusing, replaying, or retargeting an approval (different params, or a second use).
- Tampering with or silently losing audit records.
- Any path where provider secrets (`api_key`, tokens, passwords) are read, displayed, logged, or written by PlumbGate.
- Code execution via crafted policy, queue, audit, settings, or provider files.

## Design notes

- Policies are default-deny; the loader rejects any other default. Decisions depend only on the policy, the action name and the parameter values; no model output or risk heuristic can change one.
- An approval is bound to the SHA-256 fingerprint of the exact action and parameters, is consumed under a cross-process file lock before the tool runs, works once, expires, and can be revoked.
- If the policy, the queue or the audit log cannot be read or written, the guarded tool does not run.
- The audit log is hash-chained and tamper-evident, not tamper-proof: whoever can rewrite the whole file can rebuild the chain, and removing entries from the end is not detectable from the file alone. Entries without a hash fail verification unless `--allow-legacy` is given (pre-1.2 logs), and then only at the start of the log. Keep a copy of the head hash (`plumbgate audit verify`) elsewhere if that matters.
- **Out of scope by design:** an attacker with write access to the policy, queue or audit files; an agent that can reach tools without passing through the gate; reviewer authentication (the reviewer name is self-declared). There is no approver PIN or password: approving trusts the local OS user account.
- The MCP proxy rejects JSON-RPC lines it cannot parse unambiguously (duplicate keys, batches) instead of forwarding them, and forwards the re-serialized message with exactly the arguments the policy evaluated. Calls whose arguments contain the reserved name `approval_id` are refused.
- PlumbGate only **reads** `~/.plumbnote/providers.json` and `~/.plumbnote/settings.json` (theme), never writes to them, and strips secret-like keys immediately on load. It does not use the OS keyring or DPAPI and makes no network calls.
- Audit logs and the queue record the params the caller passes, except those named with `redact` / `--redact`. Do not pass secrets as tool params.
- The Windows executable attached to releases is unsigned; verify the SHA-256 published with each release. A Microsoft Store (MSIX) package, signed by the Store, is being prepared.
- The queue and audit files are local files protected by OS file locks: safe for several processes on one machine, not for network filesystems or multi-machine use.
