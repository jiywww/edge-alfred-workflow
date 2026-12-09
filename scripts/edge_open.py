#!/usr/bin/env python3
"""Open a new Edge window for a profile (the `ep` ↩ action).

Usage: edge_open.py <PROFILE_DIR> [URL]

The URL defaults to $EDGE_PROFILE_START_URL (workflow configuration); when
that is empty the window opens on Edge's own start page.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from edge_paths import edge_app_path, edge_binary
from edge_profile_store import ProfileStore


def start_url() -> Optional[str]:
    return (os.environ.get("EDGE_PROFILE_START_URL") or "").strip() or None


def build_command(binary: Path, profile_dir: str, url: Optional[str]) -> List[str]:
    cmd = [str(binary), f"--profile-directory={profile_dir}", "--new-window"]
    if url:
        cmd.append(url)
    return cmd


def open_with_profile(profile_dir: str, url: Optional[str] = None) -> int:
    app = edge_app_path()
    binary = edge_binary(app)
    if not binary.exists():
        print(f"Edge not found at {app}. Check Edge Application Path.", file=sys.stderr)
        return 1

    # Edge creates a new, empty profile for an unknown directory, so refuse
    # names that Local State does not list (when Local State is readable).
    profiles = ProfileStore().load()
    if profiles and not any(p.dir_name == profile_dir for p in profiles):
        print(f"Profile {profile_dir!r} does not exist", file=sys.stderr)
        return 2

    # Hand the request to the running Edge (or start it). Detach fully so the
    # Alfred action finishes immediately instead of waiting on Edge's output.
    subprocess.Popen(
        build_command(binary, profile_dir, url if url is not None else start_url()),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return 0


def main(argv: List[str]) -> int:
    if len(argv) < 2 or not argv[1].strip():
        print("Usage: edge_open.py <PROFILE_DIR> [URL]", file=sys.stderr)
        return 64
    return open_with_profile(argv[1].strip(), argv[2] if len(argv) >= 3 else None)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
