"""Unit tests for plumbgate.paths and package version."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import plumbgate
from plumbgate import paths


class TestPathsAndVersion(unittest.TestCase):
    def test_version_is_semver(self) -> None:
        self.assertRegex(plumbgate.__version__, r"^\d+\.\d+\.\d+$")

    def test_default_data_dir_without_env(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLUMBGATE_HOME", None)
            self.assertEqual(paths.default_data_dir(), Path.home() / ".plumbgate")

    def test_default_data_dir_with_env_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"PLUMBGATE_HOME": tmp}):
                self.assertEqual(paths.default_data_dir(), Path(tmp))
                self.assertEqual(paths.policies_dir(), Path(tmp) / "policies")
                self.assertEqual(paths.queue_path(), Path(tmp) / "queue.json")
                self.assertEqual(paths.audit_path(), Path(tmp) / "audit.jsonl")
                self.assertEqual(paths.settings_path(), Path(tmp) / "settings.json")

    def test_ensure_data_dir_creates_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "custom_home"
            created = paths.ensure_data_dir(target)
            self.assertEqual(created, target)
            self.assertTrue(target.is_dir())
            self.assertTrue((target / "policies").is_dir())


if __name__ == "__main__":
    unittest.main()
