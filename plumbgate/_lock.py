"""Cross-process advisory file lock (stdlib only). The OS releases it if the holder crashes."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class LockTimeout(OSError):
    """Raised when the lock could not be acquired in time."""


@contextmanager
def file_lock(target: Path, timeout: float = 10.0) -> Iterator[None]:
    """Hold an exclusive lock on ``<target>.lock`` for the duration of the block."""
    lock_path = target.with_name(target.name + ".lock")
    deadline = time.monotonic() + timeout
    with open(lock_path, "a+b") as handle:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockTimeout(f"could not lock {lock_path} within {timeout}s")
                time.sleep(0.005)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
