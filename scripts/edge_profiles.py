#!/usr/bin/env python3
"""Alfred Script Filter for the `ep` keyword: search Edge profiles.

↩ opens a new window for the profile; ⌘↩ copies the profile directory path
(through Alfred's Copy to Clipboard output).
"""

from __future__ import annotations

import sys
from typing import Any, Dict, Iterable, List

import alfred_json
from edge_paths import local_state_path
from edge_profile_store import EdgeProfile, ProfileStore


def format_profile(p: EdgeProfile) -> Dict[str, Any]:
    path = str(p.profile_path())
    subtitle = "  •  ".join(filter(None, [p.email, p.dir_name]))
    return alfred_json.item(
        title=p.display_name,
        subtitle=subtitle,
        arg=p.dir_name,
        uid=f"edge-profile-{p.dir_name}",
        icon_path=str(alfred_json.ICON),
        text={"copy": path},
        mods={"cmd": {"arg": path, "subtitle": f"Copy profile directory: {path}"}},
    )


def build_items(profiles: Iterable[EdgeProfile], query: str, loaded: bool) -> List[Dict[str, Any]]:
    items = [format_profile(p) for p in profiles]
    if items:
        return items
    if loaded:
        return [alfred_json.error_item(f"No profiles matching '{query}'")]
    return [
        alfred_json.error_item(
            "No Edge profiles found",
            f"Could not read {local_state_path()}. Check Edge User Data Directory.",
        )
    ]


def main(argv: List[str]) -> int:
    query = " ".join(argv[1:]).strip()
    store = ProfileStore()
    loaded = bool(store.load())
    alfred_json.dump(build_items(store.search(query), query, loaded))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
