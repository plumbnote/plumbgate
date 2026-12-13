"""File-backed approval queue with atomic writes."""
from __future__ import annotations

import json
import os
import time
import uuid
import warnings
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from typing import Any, Iterator

from ._lock import LockTimeout, file_lock

DEFAULT_TTL_SECONDS = 3600.0  # a request (pending or approved) expires this long after it is submitted
OPEN_STATUSES = ("pending", "approved")
PRUNE_AFTER_DAYS = 90  # resolved requests older than this are dropped when the queue is opened


class ApprovalError(Exception):
    """Raised when an approval operation fails."""
    pass


@dataclass
class Request:
    """An approval request."""
    id: str
    action: str
    params: dict[str, Any]
    fingerprint: str
    status: str
    requested_at: str
    requested_by: str | None
    reviewer: str | None
    reviewed_at: str | None
    note: str | None
    consumed_at: str | None
    expires_at: str | None = None
    policy: str | None = None  # policy that held the call
    reason: str | None = None  # the rule's reason, shown to the reviewer

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Request:
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def _entry_problem(req: Any) -> str | None:
    """Why a queue entry cannot be used as a Request (None when it can)."""
    if not isinstance(req, dict):
        return "not an object"
    for name in ("id", "action", "fingerprint", "status"):
        if not isinstance(req.get(name), str):
            return f"'{name}' missing or not a string"
    if not isinstance(req.get("params"), dict):
        return "'params' missing or not an object"
    try:
        Request.from_dict(req)
    except TypeError as e:
        return str(e)
    return None


def _canonical_fingerprint(action: str, params: dict[str, Any]) -> str:
    """Compute SHA256 of canonical JSON of {action, params} with sorted keys."""
    try:
        canonical = json.dumps(
            {"action": action, "params": params}, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
    except (TypeError, ValueError, RecursionError) as e:
        raise ApprovalError(f"action/params are not valid JSON data: {e}") from e
    return sha256(canonical.encode("utf-8")).hexdigest()


fingerprint = _canonical_fingerprint

REDACTED = "[redacted]"


def redacted(params: dict[str, Any], names: Any) -> dict[str, Any]:
    """``params`` with the values of the parameters in ``names`` replaced by "[redacted]"."""
    if isinstance(names, str):  # one name, not a set of letters
        names = (names,)
    return {k: REDACTED if k in names else v for k, v in params.items()} if names else params


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _utc_now_iso() -> str:
    """Current UTC time as ISO-8601 with 'Z' suffix."""
    return _iso(datetime.now(timezone.utc))


class ApprovalQueue:
    """File-backed approval queue. Every operation holds a cross-process file lock,
    so approve / cancel / consume are atomic across threads and processes."""

    def __init__(self, path: str | Path, ttl_seconds: float = DEFAULT_TTL_SECONDS) -> None:
        self.path = Path(path)
        self.ttl_seconds = ttl_seconds
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock():
            if not self.path.exists():
                self._write({"requests": []})
            else:
                self._prune()

    def _prune(self) -> None:
        """Drop resolved requests older than PRUNE_AFTER_DAYS. Pending and approved requests,
        malformed entries and corrupt files are never touched; a failed write is ignored."""
        try:
            data = self._read(strict=True)
        except ApprovalError:
            return
        cutoff = datetime.now(timezone.utc) - timedelta(days=PRUNE_AFTER_DAYS)
        keep = [r for r in data["requests"] if r["status"] in OPEN_STATUSES or self._resolved_at(r) > cutoff]
        if len(keep) < len(data["requests"]):
            try:
                self._write({**data, "requests": keep})
            except OSError:
                pass

    def _resolved_at(self, req: dict[str, Any]) -> datetime:
        """When a request was consumed or reviewed; its expiry if neither (expired requests)."""
        for key in ("consumed_at", "reviewed_at"):
            try:
                return _parse_iso(req[key])
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        return self._expiry(req)

    @contextmanager
    def _lock(self) -> Iterator[None]:
        try:
            with file_lock(self.path):
                yield
        except LockTimeout as e:
            raise ApprovalError(f"approval queue is busy: {e}") from e

    def _read(self, strict: bool = False) -> dict[str, list[dict[str, Any]]]:
        """Load the queue. ``strict`` (used before any write) refuses a corrupt file
        instead of treating it as empty, so a write can never wipe existing requests."""
        try:
            with self.path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not isinstance(data.get("requests"), list):
                raise ValueError("expected an object with a 'requests' list")
        except FileNotFoundError:
            return {"requests": []}
        except (ValueError, OSError) as e:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
            if strict:
                raise ApprovalError(f"queue file {self.path} is corrupt; refusing to overwrite it ({e})") from e
            return {"requests": []}
        good, bad = [], []
        for req in data["requests"]:
            problem = _entry_problem(req)
            if problem:
                warnings.warn(f"{self.path}: skipping malformed queue entry ({problem})", stacklevel=3)
            (bad if problem else good).append(req)
        now = datetime.now(timezone.utc)
        for req in good:
            if req["status"] in OPEN_STATUSES and self._expiry(req) <= now:
                req["status"] = "expired"
        # Malformed entries are never used, but are written back untouched so a write loses nothing.
        return {"requests": good, "malformed": bad}

    def _expiry(self, req: dict[str, Any]) -> datetime:
        """Expiry time of a request; unparseable timestamps count as already expired."""
        try:
            if req.get("expires_at"):
                return _parse_iso(req["expires_at"])
            # Requests written before expiry existed: requested_at + ttl.
            return _parse_iso(req["requested_at"]) + timedelta(seconds=self.ttl_seconds)
        except (KeyError, TypeError, ValueError):
            return datetime.min.replace(tzinfo=timezone.utc)

    def _write(self, data: dict[str, list[dict[str, Any]]]) -> None:
        # Atomic write via temp file + os.replace
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        data = {"requests": data["requests"] + data.get("malformed", [])}
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(50):
            try:
                os.replace(temp_path, self.path)
                return
            except PermissionError:
                # Windows: a reader outside the lock (e.g. the desktop app polling) has the file open.
                if attempt == 49:
                    raise
                time.sleep(0.02)

    def submit(
        self,
        action: str,
        params: dict[str, Any],
        policy_name: str | None = None,
        requested_by: str | None = None,
        reason: str | None = None,
        redact: Any = (),
    ) -> Request:
        """Submit an approval request, or return the pending one for the identical call.

        The fingerprint covers the real ``params``; the stored copy has the parameters named in
        ``redact`` replaced, so the queue file never holds their values.
        """
        now = datetime.now(timezone.utc)
        request = Request(
            id=uuid.uuid4().hex,
            action=action,
            params=redacted(params, redact),
            fingerprint=_canonical_fingerprint(action, params),
            status="pending",
            requested_at=_iso(now),
            requested_by=requested_by,
            reviewer=None,
            reviewed_at=None,
            note=None,
            consumed_at=None,
            expires_at=_iso(now + timedelta(seconds=self.ttl_seconds)),
            policy=policy_name,
            reason=reason,
        )
        with self._lock():
            data = self._read(strict=True)
            for existing in data["requests"]:
                # A retried call must not flood the reviewer with copies (approval fatigue).
                if existing["status"] == "pending" and existing["fingerprint"] == request.fingerprint:
                    return Request.from_dict(existing)
            data["requests"].append(request.to_dict())
            self._write(data)
        return request

    def _review(
        self,
        request_id: str,
        reviewer: str,
        note: str | None,
        audit: Any | None,
        new_status: str,
        allowed: tuple[str, ...],
    ) -> Request:
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("reviewer is required and must be non-empty")
        with self._lock():
            data = self._read(strict=True)
            for req_dict in data["requests"]:
                if req_dict.get("id") == request_id:
                    if req_dict["status"] not in allowed:
                        raise ApprovalError(
                            f"request {request_id} is not {' or '.join(allowed)} (status={req_dict['status']})"
                        )
                    req_dict["status"] = new_status
                    req_dict["reviewer"] = reviewer
                    req_dict["reviewed_at"] = _utc_now_iso()
                    req_dict["note"] = note
                    self._write(data)
                    req = Request.from_dict(req_dict)
                    break
            else:
                raise ApprovalError(f"request {request_id} not found")
        if audit is not None:
            try:
                audit.record(
                    f"approval_{new_status}",
                    action=req.action,
                    params=req.params,
                    request_id=req.id,
                    reviewer=reviewer,
                    note=note,
                )
            except OSError as e:  # the review is already saved: say so, never imply it did not happen
                raise ApprovalError(f"request {request_id} is {new_status}, but its audit entry was NOT written ({e})") from e
        return req

    def approve(self, request_id: str, reviewer: str, note: str | None = None, audit: Any | None = None) -> Request:
        """Approve a pending request, optionally recording an audit event."""
        return self._review(request_id, reviewer, note, audit, "approved", ("pending",))

    def reject(self, request_id: str, reviewer: str, note: str | None = None, audit: Any | None = None) -> Request:
        """Reject a pending request, optionally recording an audit event."""
        return self._review(request_id, reviewer, note, audit, "rejected", ("pending",))

    def cancel(self, request_id: str, reviewer: str, note: str | None = None, audit: Any | None = None) -> Request:
        """Cancel a pending request or revoke an approval that has not been used yet."""
        return self._review(request_id, reviewer, note, audit, "cancelled", OPEN_STATUSES)

    def consume(self, request_id: str, action: str, params: dict[str, Any]) -> bool:
        """Atomically consume an approved request bound to exactly this action + params.

        Check and status change happen under one lock, so of any number of concurrent
        callers exactly one succeeds; every other caller gets ApprovalError.
        """
        fingerprint = _canonical_fingerprint(action, params)
        with self._lock():
            data = self._read(strict=True)
            for req_dict in data["requests"]:
                if req_dict.get("id") == request_id:
                    if req_dict["status"] == "consumed" or req_dict.get("consumed_at") is not None:
                        raise ApprovalError(f"request {request_id} already consumed")
                    if req_dict["status"] != "approved":
                        raise ApprovalError(f"request {request_id} is not approved (status={req_dict['status']})")
                    if not compare_digest(str(req_dict.get("fingerprint")), fingerprint):
                        raise ApprovalError("fingerprint mismatch: action/params do not match approved request")
                    req_dict["status"] = "consumed"
                    req_dict["consumed_at"] = _utc_now_iso()
                    self._write(data)
                    return True
        raise ApprovalError(f"request {request_id} not found")

    def get(self, request_id: str) -> Request:
        """Get a request by ID."""
        with self._lock():
            data = self._read()
        for req_dict in data["requests"]:
            if req_dict["id"] == request_id:
                return Request.from_dict(req_dict)
        raise ApprovalError(f"request {request_id} not found")

    def list(self, status: str | None = None, strict: bool = False) -> list[Request]:
        """List requests, optionally filtered by status. ``strict`` raises on an unreadable
        queue file instead of reporting it as empty."""
        with self._lock():
            data = self._read(strict=strict)
        result = [Request.from_dict(r) for r in data["requests"]]
        if status:
            result = [r for r in result if r.status == status]
        return result

    def pending_count(self) -> int:
        """Return the number of pending approval requests."""
        with self._lock():
            data = self._read()
        return sum(1 for r in data["requests"] if r.get("status") == "pending")

    def mtime(self) -> float:
        """Return the backing file modification time, or 0.0 if unavailable."""
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0