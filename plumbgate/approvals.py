"""File-backed approval queue with atomic writes."""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any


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

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Request:
        return cls(**data)


def _canonical_fingerprint(action: str, params: dict[str, Any]) -> str:
    """Compute SHA256 of canonical JSON of {action, params} with sorted keys."""
    canonical = json.dumps({"action": action, "params": params}, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _utc_now_iso() -> str:
    """Current UTC time as ISO-8601 with 'Z' suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class ApprovalQueue:
    """File-backed approval queue with atomic writes."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({"requests": []})

    def _read(self) -> dict[str, list[dict[str, Any]]]:
        try:
            with self.path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {"requests": []}
        if not isinstance(data, dict) or "requests" not in data:
            return {"requests": []}
        return data

    def _write(self, data: dict[str, list[dict[str, Any]]]) -> None:
        # Atomic write via temp file + os.replace
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, self.path)

    def submit(
        self,
        action: str,
        params: dict[str, Any],
        policy_name: str,
        requested_by: str | None = None,
    ) -> Request:
        """Submit a new approval request."""
        request = Request(
            id=uuid.uuid4().hex,
            action=action,
            params=params,
            fingerprint=_canonical_fingerprint(action, params),
            status="pending",
            requested_at=_utc_now_iso(),
            requested_by=requested_by,
            reviewer=None,
            reviewed_at=None,
            note=None,
            consumed_at=None,
        )

        data = self._read()
        data["requests"].append(request.to_dict())
        self._write(data)
        return request

    def approve(
        self,
        request_id: str,
        reviewer: str,
        note: str | None = None,
        audit: Any | None = None,
    ) -> Request:
        """Approve a pending request, optionally recording an audit event."""
        if not reviewer or not reviewer.strip():
            raise ValueError("reviewer is required and must be non-empty")

        data = self._read()
        for req_dict in data["requests"]:
            if req_dict["id"] == request_id:
                if req_dict["status"] != "pending":
                    raise ApprovalError(f"request {request_id} is not pending (status={req_dict['status']})")
                req_dict["status"] = "approved"
                req_dict["reviewer"] = reviewer
                req_dict["reviewed_at"] = _utc_now_iso()
                req_dict["note"] = note
                self._write(data)
                req = Request.from_dict(req_dict)
                if audit is not None:
                    audit.record(
                        "approval_approved",
                        action=req.action,
                        params=req.params,
                        request_id=req.id,
                        reviewer=reviewer,
                        note=note,
                    )
                return req
        raise ApprovalError(f"request {request_id} not found")

    def reject(
        self,
        request_id: str,
        reviewer: str,
        note: str | None = None,
        audit: Any | None = None,
    ) -> Request:
        """Reject a pending request, optionally recording an audit event."""
        if not reviewer or not reviewer.strip():
            raise ValueError("reviewer is required and must be non-empty")

        data = self._read()
        for req_dict in data["requests"]:
            if req_dict["id"] == request_id:
                if req_dict["status"] != "pending":
                    raise ApprovalError(f"request {request_id} is not pending (status={req_dict['status']})")
                req_dict["status"] = "rejected"
                req_dict["reviewer"] = reviewer
                req_dict["reviewed_at"] = _utc_now_iso()
                req_dict["note"] = note
                self._write(data)
                req = Request.from_dict(req_dict)
                if audit is not None:
                    audit.record(
                        "approval_rejected",
                        action=req.action,
                        params=req.params,
                        request_id=req.id,
                        reviewer=reviewer,
                        note=note,
                    )
                return req
        raise ApprovalError(f"request {request_id} not found")

    def consume(self, request_id: str, action: str, params: dict[str, Any]) -> bool:
        """Consume an approved request, verifying fingerprint matches."""
        fingerprint = _canonical_fingerprint(action, params)

        data = self._read()
        for req_dict in data["requests"]:
            if req_dict["id"] == request_id:
                if req_dict["status"] == "consumed" or req_dict["consumed_at"] is not None:
                    raise ApprovalError(f"request {request_id} already consumed")
                if req_dict["status"] != "approved":
                    raise ApprovalError(f"request {request_id} is not approved (status={req_dict['status']})")
                if req_dict["fingerprint"] != fingerprint:
                    raise ApprovalError("fingerprint mismatch: action/params do not match approved request")
                if req_dict["consumed_at"] is not None:
                    raise ApprovalError(f"request {request_id} already consumed")

                req_dict["status"] = "consumed"
                req_dict["consumed_at"] = _utc_now_iso()
                self._write(data)
                return True

        raise ApprovalError(f"request {request_id} not found")

    def get(self, request_id: str) -> Request:
        """Get a request by ID."""
        data = self._read()
        for req_dict in data["requests"]:
            if req_dict["id"] == request_id:
                return Request.from_dict(req_dict)
        raise ApprovalError(f"request {request_id} not found")

    def list(self, status: str | None = None) -> list[Request]:
        """List requests, optionally filtered by status."""
        data = self._read()
        result = [Request.from_dict(r) for r in data["requests"]]
        if status:
            result = [r for r in result if r.status == status]
        return result

    def pending_count(self) -> int:
        """Return the number of pending approval requests."""
        data = self._read()
        return sum(1 for r in data["requests"] if r.get("status") == "pending")

    def mtime(self) -> float:
        """Return the backing file modification time, or 0.0 if unavailable."""
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0