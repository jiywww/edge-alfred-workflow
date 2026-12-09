#!/usr/bin/env python3
"""Very small helper to emit Alfred Script Filter JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable

WORKFLOW_DIR = Path(__file__).resolve().parent.parent
ICON = WORKFLOW_DIR / "icon.png"


def item(
    *,
    title: str,
    subtitle: str = "",
    arg: str | None = None,
    uid: str | None = None,
    icon_path: str | None = None,
    variables: Dict[str, str] | None = None,
    valid: bool = True,
    mods: Dict[str, Any] | None = None,
    text: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    d: Dict[str, Any] = {"title": title, "subtitle": subtitle, "valid": valid}
    if arg is not None:
        d["arg"] = arg
    if uid is not None:
        d["uid"] = uid
    if icon_path:
        d["icon"] = {"path": icon_path}
    if variables:
        d["variables"] = variables
    if mods:
        d["mods"] = mods
    if text:
        d["text"] = text
    return d


def error_item(title: str, subtitle: str = "") -> Dict[str, Any]:
    """A non-actionable item that explains why there are no results."""
    return item(title=title, subtitle=subtitle, valid=False, icon_path=str(ICON))


def dump(items: Iterable[Dict[str, Any]]) -> None:
    print(json.dumps({"items": list(items)}, ensure_ascii=False))
