#!/usr/bin/env python3
"""Locate Microsoft Edge and its user data, honouring the workflow configuration.

Configuration (Alfred workflow variables):

* ``EDGE_APP``: path to the Edge application bundle (default
  ``/Applications/Microsoft Edge.app``). Point it at Edge Beta, Dev or Canary
  to control those instead.
* ``EDGE_USER_DATA_DIR``: Edge user data directory (default
  ``~/Library/Application Support/Microsoft Edge``).
"""

from __future__ import annotations

import os
import plistlib
import subprocess
from pathlib import Path

DEFAULT_EDGE_APP = "/Applications/Microsoft Edge.app"
DEFAULT_BUNDLE_ID = "com.microsoft.edgemac"
DEFAULT_EXECUTABLE = "Microsoft Edge"


def _env_path(name: str) -> Path | None:
    value = (os.environ.get(name) or "").strip()
    if not value:
        return None
    return Path(os.path.expanduser(value))


def _mdfind_edge() -> Path | None:
    try:
        out = subprocess.run(
            [
                "mdfind",
                f"kMDItemCFBundleIdentifier == '{DEFAULT_BUNDLE_ID}'",
            ],
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout
    except Exception:
        return None
    for line in out.splitlines():
        cand = Path(line.strip())
        if cand.suffix == ".app" and cand.exists():
            return cand
    return None


def edge_app_path() -> Path:
    """Return the Edge app bundle to control.

    ``EDGE_APP`` wins when it exists; otherwise the default location, then a
    Spotlight lookup. The returned path may not exist if Edge is not installed.
    """
    configured = _env_path("EDGE_APP")
    if configured and configured.exists():
        return configured
    default = Path(DEFAULT_EDGE_APP)
    if default.exists():
        return default
    return _mdfind_edge() or configured or default


def _bundle_info(app: Path) -> dict:
    try:
        with open(app / "Contents/Info.plist", "rb") as fh:
            return plistlib.load(fh)
    except Exception:
        return {}


def edge_executable_name(app: Path | None = None) -> str:
    """Executable (and process) name, e.g. ``Microsoft Edge Beta``."""
    app = app or edge_app_path()
    return str(_bundle_info(app).get("CFBundleExecutable") or DEFAULT_EXECUTABLE)


def edge_binary(app: Path | None = None) -> Path:
    app = app or edge_app_path()
    return app / "Contents/MacOS" / edge_executable_name(app)


def user_data_dir() -> Path:
    return _env_path("EDGE_USER_DATA_DIR") or (
        Path.home() / "Library/Application Support/Microsoft Edge"
    )


def local_state_path() -> Path:
    return user_data_dir() / "Local State"


def profile_dir_path(dir_name: str) -> Path:
    return user_data_dir() / dir_name
