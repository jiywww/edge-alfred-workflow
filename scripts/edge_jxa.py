#!/usr/bin/env python3
"""Run JavaScript for Automation (JXA) snippets and decode their JSON result.

Scripts define ``function run(argv)`` and receive their parameters as argv,
so no value is ever spliced into the script source.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any, Sequence


class EdgeError(Exception):
    """A failure talking to Edge, with a short title and a hint for Alfred."""

    def __init__(self, title: str, hint: str = "") -> None:
        super().__init__(title)
        self.title = title
        self.hint = hint


def explain_osascript_error(stderr: str) -> EdgeError:
    text = (stderr or "").strip()
    if "-1743" in text or "Not authorized" in text:
        return EdgeError(
            "Alfred is not allowed to control Microsoft Edge",
            "System Settings → Privacy & Security → Automation → Alfred → enable Microsoft Edge",
        )
    if "-2700" in text or "can't be found" in text or "-10814" in text:
        return EdgeError(
            "Microsoft Edge not found",
            "Check Edge Application Path in the workflow configuration",
        )
    if "-1712" in text:
        return EdgeError("Microsoft Edge did not respond in time", "Try again")
    return EdgeError("Could not talk to Microsoft Edge", text.splitlines()[-1] if text else "")


def run_jxa(script: str, args: Sequence[str] = (), timeout: float = 5.0) -> Any:
    """Run ``script`` with ``args`` and return the decoded JSON it returns."""
    try:
        proc = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e", script, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise EdgeError(
            f"Microsoft Edge did not answer within {timeout:g} s",
            "Edge may be busy or showing a dialog; try again",
        ) from None
    except OSError as exc:
        raise EdgeError("Could not run osascript", str(exc)) from None
    if proc.returncode != 0:
        raise explain_osascript_error(proc.stderr)
    out = proc.stdout.strip()
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        raise EdgeError("Unexpected answer from Microsoft Edge", out[:120]) from None
