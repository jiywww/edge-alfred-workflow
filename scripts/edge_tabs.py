#!/usr/bin/env python3
"""Alfred Script Filter for the `et` keyword: search open Edge tabs.

Item arg is "<window id>:<tab id>" for ↩ (switch) and ⌥↩ (close); ⌘↩ passes
the URL to Alfred's Copy to Clipboard output.
"""

from __future__ import annotations

import sys
from typing import Any, Dict, List

import alfred_json
from edge_jxa import EdgeError
from edge_tabs_store import EdgeTab, TabStore, search_tabs

MAX_RESULTS = 50
URL_DISPLAY_LEN = 60


def format_tab(tab: EdgeTab) -> Dict[str, Any]:
    title = f"{tab.title} ⭐" if tab.active else tab.title
    url = tab.url
    if len(url) > URL_DISPLAY_LEN:
        url = url[: URL_DISPLAY_LEN - 1] + "…"
    subtitle = " | ".join(p for p in (tab.profile_name, url) if p)
    return alfred_json.item(
        title=title,
        subtitle=subtitle,
        arg=tab.ref,
        uid=f"edge-tab-{tab.tab_id}",
        icon_path=str(alfred_json.ICON),
        variables={"action": "switch"},
        text={"copy": tab.url, "largetype": f"{tab.title}\n{tab.url}"},
        mods={
            "cmd": {"arg": tab.url, "subtitle": f"Copy URL: {tab.url}"},
            "alt": {
                "arg": tab.ref,
                "subtitle": "Close this tab",
                "variables": {"action": "close"},
            },
        },
    )


def build_items(tabs: List[EdgeTab], query: str) -> List[Dict[str, Any]]:
    if not tabs:
        return [alfred_json.error_item("No open Edge tabs", "Edge is running but has no open windows")]
    matches = search_tabs(tabs, query)
    if not matches:
        return [alfred_json.error_item(f"No tabs matching '{query}'", f"Searched {len(tabs)} open tabs")]
    items = [format_tab(t) for t in matches[:MAX_RESULTS]]
    if len(matches) > MAX_RESULTS:
        items.append(
            alfred_json.error_item(
                f"… and {len(matches) - MAX_RESULTS} more tabs",
                "Refine your search to see them",
            )
        )
    return items


def main(argv: List[str]) -> int:
    query = " ".join(argv[1:]).strip()
    try:
        tabs = TabStore().load()
    except EdgeError as exc:
        alfred_json.dump([alfred_json.error_item(exc.title, exc.hint)])
        return 0
    except Exception as exc:  # never leave Alfred with an empty list
        alfred_json.dump([alfred_json.error_item("Could not list Edge tabs", f"{type(exc).__name__}: {exc}")])
        return 0
    alfred_json.dump(build_items(tabs, query))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
