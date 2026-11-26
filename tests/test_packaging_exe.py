"""Packaging and icon resource tests (stdlib unittest, no PySide6 required)."""
from __future__ import annotations

import struct
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ICON_PATH = REPO_ROOT / "plumbgate" / "gui" / "resources" / "icon.ico"
SPEC_PATH = REPO_ROOT / "plumbgate.spec"


class TestPackagingResources(unittest.TestCase):
    def test_icon_ico_exists_and_is_valid_multi_size_ico(self) -> None:
        self.assertTrue(ICON_PATH.is_file(), f"missing Windows icon at {ICON_PATH}")
        data = ICON_PATH.read_bytes()
        self.assertGreaterEqual(len(data), 6 + 16)
        reserved, icon_type, count = struct.unpack("<HHH", data[:6])
        self.assertEqual(reserved, 0)
        self.assertEqual(icon_type, 1, "ICO type must be 1")
        self.assertGreaterEqual(count, 4, "ICO should contain multiple icon sizes")

    def test_spec_references_icon_and_resources(self) -> None:
        spec = SPEC_PATH.read_text(encoding="utf-8")
        self.assertIn("icon.ico", spec)
        self.assertIn("plumbgate/gui/resources", spec)
        self.assertIn("console=False", spec)


if __name__ == "__main__":
    unittest.main()
