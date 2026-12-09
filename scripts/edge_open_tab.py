#!/usr/bin/env python3
"""Switch to or close an Edge tab chosen in `et`.

Usage: edge_open_tab.py <window id>:<tab id>   (action from $action: switch | close)

Tabs are found by their AppleScript tab id, so a tab that moved, or a tab
order that changed since the list was shown, never sends the action to the
wrong tab. The window id is only a hint: a tab dragged into another window is
still found.

Switching selects the tab, un-minimises its window, makes it Edge's front
window and then activates Edge without bringing its other windows forward.
"""

from __future__ import annotations

import os
import sys

from edge_jxa import EdgeError, run_jxa
from edge_paths import edge_app_path
from edge_tabs_store import parse_ref

TAB_ACTION_JXA = r"""
ObjC.import("AppKit");

function run(argv) {
    const [appPath, action, windowId, tabId] = argv;
    const app = Application(appPath);
    if (!app.running()) return JSON.stringify({ok: false, error: "Microsoft Edge is not running"});

    // Locate the tab by id, preferring the window it was listed in.
    const winIds = app.windows.id().map(String);
    const order = [windowId].concat(winIds.filter(id => id !== windowId));
    let win = null, tabIndex = -1;
    for (const wid of order) {
        if (winIds.indexOf(wid) < 0) continue;
        const w = app.windows.byId(wid);
        const idx = w.tabs.id().map(String).indexOf(tabId);
        if (idx >= 0) { win = w; tabIndex = idx + 1; break; }
    }
    if (!win) return JSON.stringify({ok: false, error: "The tab is no longer open"});

    if (action === "close") {
        win.tabs.byId(tabId).close();
        return JSON.stringify({ok: true});
    }

    win.activeTabIndex = tabIndex;
    if (win.minimized()) win.minimized = false;
    win.index = 1;  // front-most Edge window; becomes key when Edge activates

    // Activate without NSApplicationActivateAllWindows, so only Edge's front
    // (key) window comes forward rather than every Edge window.
    let activated = false;
    try {
        const running = $.NSRunningApplication.runningApplicationsWithBundleIdentifier(app.id());
        if (running.count > 0) activated = running.firstObject.activateWithOptions(0);
    } catch (e) {}
    if (!activated) app.activate();
    return JSON.stringify({ok: true});
}
"""


def tab_action(action: str, ref: str) -> None:
    """Run ``action`` ("switch" or "close") on the tab ``ref``. Raises on failure."""
    if action not in ("switch", "close"):
        raise ValueError(f"unknown action: {action!r}")
    window_id, tab_id = parse_ref(ref)
    result = run_jxa(TAB_ACTION_JXA, [str(edge_app_path()), action, window_id, tab_id])
    if not isinstance(result, dict) or not result.get("ok"):
        message = result.get("error") if isinstance(result, dict) else None
        raise EdgeError(message or "Edge did not confirm the action")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: edge_open_tab.py <window id>:<tab id>  (action=switch|close)", file=sys.stderr)
        return 64
    action = os.environ.get("action") or "switch"
    try:
        tab_action(action, argv[1])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 64
    except EdgeError as exc:
        print(f"{exc.title}. {exc.hint}".strip(), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
