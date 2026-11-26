"""PlumbGate native desktop UI (PySide6).

Importing this package does not construct a QApplication. Call ``main``.
"""
from __future__ import annotations


def main(argv=None) -> int:
    from plumbgate.gui.app import main as app_main

    return app_main(argv)


__all__ = ["main"]
