#!/bin/sh
# PlumbGate installer for Linux and macOS.
#   curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbgate/main/install.sh | sh
# Installs into a private virtualenv and links `plumbgate` and `plumbgate-gui` into ~/.local/bin.
# Installs release v1.1.1 by default (the latest published release; it predates the 1.2.0 features
# documented in README.md). Overrides: PLUMBGATE_VERSION (tag, default v1.1.1), PLUMBGATE_SOURCE (any pip source),
#            PLUMBGATE_INSTALL_DIR, PLUMBGATE_BIN_DIR.
set -eu

VERSION="${PLUMBGATE_VERSION:-v1.1.1}"
SOURCE="${PLUMBGATE_SOURCE:-https://github.com/plumbnote/plumbgate/archive/refs/tags/${VERSION}.zip}"
INSTALL_DIR="${PLUMBGATE_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/plumbgate}"
BIN_DIR="${PLUMBGATE_BIN_DIR:-$HOME/.local/bin}"

say() { printf 'plumbgate: %s\n' "$*"; }
die() { printf 'plumbgate: error: %s\n' "$*" >&2; exit 1; }

PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 &&
        "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
        PY="$cand"
        break
    fi
done
[ -n "$PY" ] || die "Python 3.9 or newer is required (https://www.python.org/downloads/)"

say "creating virtualenv in $INSTALL_DIR/venv"
mkdir -p "$INSTALL_DIR"
"$PY" -m venv --clear "$INSTALL_DIR/venv" ||
    die "could not create a virtualenv (on Debian/Ubuntu: sudo apt install python3-venv)"

say "installing PlumbGate from $SOURCE"
"$INSTALL_DIR/venv/bin/python" -m pip install --quiet --upgrade pip
"$INSTALL_DIR/venv/bin/python" -m pip install --quiet "plumbgate[gui] @ $SOURCE"

mkdir -p "$BIN_DIR"
for tool in plumbgate plumbgate-gui; do
    ln -sf "$INSTALL_DIR/venv/bin/$tool" "$BIN_DIR/$tool"
done

say "installed $("$BIN_DIR/plumbgate" --version)"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) say "add $BIN_DIR to your PATH, e.g.: echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> ~/.profile" ;;
esac
say "run 'plumbgate --help' or launch the desktop app with 'plumbgate-gui'"
