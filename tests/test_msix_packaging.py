"""The Microsoft Store (MSIX) manifest template and packaging script. CI builds the real .msix."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_msix", ROOT / "packaging" / "msix" / "build_msix.py")
build_msix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_msix)

NS = {
    "m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
    "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
    "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities",
}


class TestMsixManifest(unittest.TestCase):
    def test_defaults_give_a_valid_full_trust_manifest(self):
        root = ET.fromstring(build_msix.render_manifest("1.2.0", env={}))
        identity = root.find("m:Identity", NS)
        self.assertEqual(identity.get("Name"), "Plumbnote.PlumbGate")
        self.assertEqual(identity.get("Publisher"), "CN=Plumbnote")
        self.assertEqual(identity.get("Version"), "1.2.0.0")
        self.assertEqual(root.findtext("m:Properties/m:PublisherDisplayName", namespaces=NS), "Plumbnote")
        app = root.find("m:Applications/m:Application", NS)
        self.assertEqual(app.get("EntryPoint"), "Windows.FullTrustApplication")
        self.assertEqual(app.get("Executable"), "PlumbGate.exe")
        self.assertEqual(root.find("m:Capabilities/rescap:Capability", NS).get("Name"), "runFullTrust")
        visual = app.find("uap:VisualElements", NS)
        logos = {root.findtext("m:Properties/m:Logo", namespaces=NS),
                 visual.get("Square44x44Logo"), visual.get("Square150x150Logo")}
        self.assertEqual(logos, {f"Assets\\{name}" for name in build_msix.LOGOS})

    def test_partner_center_values_replace_the_defaults_and_are_escaped(self):
        env = {"MSIX_IDENTITY_NAME": "12345Plumbnote.PlumbGate", "MSIX_PUBLISHER": 'CN=ABC-123, O="X & Y"',
               "MSIX_PUBLISHER_DISPLAY_NAME": "Plumbnote <Nikolas>", "MSIX_IGNORED": "x"}
        root = ET.fromstring(build_msix.render_manifest("1.2.0", env=env))
        identity = root.find("m:Identity", NS)
        self.assertEqual(identity.get("Name"), "12345Plumbnote.PlumbGate")
        self.assertEqual(identity.get("Publisher"), 'CN=ABC-123, O="X & Y"')
        self.assertEqual(root.findtext("m:Properties/m:PublisherDisplayName", namespaces=NS), "Plumbnote <Nikolas>")

    def test_empty_repo_variables_fall_back_to_defaults(self):
        root = ET.fromstring(build_msix.render_manifest("1.2.0", env={"MSIX_PUBLISHER": ""}))
        self.assertEqual(root.find("m:Identity", NS).get("Publisher"), "CN=Plumbnote")

    def test_version_must_be_three_numeric_parts(self):
        for bad in ("1.2", "1.2.0rc1", "v1.2.0"):
            with self.assertRaises(ValueError):
                build_msix.msix_version(bad)

    def test_build_refuses_a_missing_exe(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(FileNotFoundError):
            build_msix.build(Path(tmp), Path(tmp) / "out.msix", "1.2.0")


@unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
class TestMsixLogos(unittest.TestCase):
    def test_logos_are_generated_from_the_app_icon_at_store_sizes(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            build_msix.write_logos(Path(tmp))
            for name, size in build_msix.LOGOS.items():
                with Image.open(Path(tmp) / name) as im:
                    self.assertEqual(im.size, (size, size))


if __name__ == "__main__":
    unittest.main()
