"""Wrap the PyInstaller onedir build (dist/PlumbGate) into an unsigned .msix for Microsoft Store submission.

The Store signs the package when it certifies it; an unsigned .msix cannot be installed directly.
Usage (Windows, after `pyinstaller plumbgate.spec`, with Pillow installed for the logos):

    python packaging/msix/build_msix.py dist/PlumbGate PlumbGate.msix

Identity comes from MSIX_IDENTITY_NAME, MSIX_PUBLISHER and MSIX_PUBLISHER_DISPLAY_NAME (the values
Partner Center shows after the name is reserved); unset or empty ones use the defaults below.
makeappx.exe is taken from MAKEAPPX or the newest Windows 10/11 SDK.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from string import Template
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ICON = ROOT / "plumbgate" / "gui" / "resources" / "icon.ico"
DEFAULTS = {
    "MSIX_IDENTITY_NAME": "Plumbnote.PlumbGate",
    "MSIX_PUBLISHER": "CN=Plumbnote",
    "MSIX_PUBLISHER_DISPLAY_NAME": "Plumbnote",
}
LOGOS = {"StoreLogo.png": 50, "Square44x44Logo.png": 44, "Square150x150Logo.png": 150}


def msix_version(version: str) -> str:
    """MSIX needs four numeric parts: 1.2.0 -> 1.2.0.0."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"version must be MAJOR.MINOR.PATCH, got {version!r}")
    return version + ".0"


def render_manifest(version: str, env: dict[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    values = {key: env.get(key) or default for key, default in DEFAULTS.items()}
    return Template((HERE / "AppxManifest.xml").read_text(encoding="utf-8")).substitute(
        identity_name=escape(values["MSIX_IDENTITY_NAME"], {'"': "&quot;"}),
        publisher=escape(values["MSIX_PUBLISHER"], {'"': "&quot;"}),
        publisher_display_name=escape(values["MSIX_PUBLISHER_DISPLAY_NAME"]),
        version=msix_version(version),
    )


def write_logos(assets_dir: Path, icon: Path = ICON) -> None:
    from PIL import Image  # build-time only; not a PlumbGate dependency

    assets_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(icon) as im:
        source = im.convert("RGBA")
    for name, size in LOGOS.items():
        source.resize((size, size), Image.LANCZOS).save(assets_dir / name)


def find_makeappx() -> str:
    if os.environ.get("MAKEAPPX"):
        return os.environ["MAKEAPPX"]
    found = glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\makeappx.exe")
    if not found:
        raise FileNotFoundError("makeappx.exe not found: install the Windows SDK or set MAKEAPPX")
    return max(found, key=lambda p: tuple(int(n) for n in Path(p).parts[-3].split(".")))


def build(app_dir: Path, out: Path, version: str) -> None:
    if not (app_dir / "PlumbGate.exe").is_file():
        raise FileNotFoundError(f"{app_dir / 'PlumbGate.exe'} not found: run pyinstaller plumbgate.spec first")
    with tempfile.TemporaryDirectory() as tmp:
        layout = Path(tmp) / "layout"
        shutil.copytree(app_dir, layout)
        (layout / "AppxManifest.xml").write_text(render_manifest(version), encoding="utf-8")
        write_logos(layout / "Assets")
        subprocess.run([find_makeappx(), "pack", "/o", "/d", str(layout), "/p", str(out)], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python packaging/msix/build_msix.py APP_DIR OUT.msix")
    sys.path.insert(0, str(ROOT))
    from plumbgate import __version__

    build(Path(sys.argv[1]), Path(sys.argv[2]), __version__)
