#!/usr/bin/env python3
"""Read the open tabs of Microsoft Edge.

Titles, URLs and ids are fetched with a handful of batched Apple Events
(``windows.tabs.title()`` and friends) instead of one round trip per tab, so
listing stays fast with many tabs. Tabs and windows are identified by their
AppleScript ids, which stay stable while tabs move or get reordered.

The profile of each window is read from its accessibility title
("<tab title> - Microsoft Edge - <profile>") through System Events. That needs
Accessibility permission for Alfred; without it, tabs are listed without a
profile name.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from edge_jxa import EdgeError, run_jxa
from edge_paths import edge_app_path, edge_executable_name

LIST_TIMEOUT = 5.0
PROFILE_TIMEOUT = 2.0

LIST_TABS_JXA = r"""
function run(argv) {
    const app = Application(argv[0]);
    if (!app.running()) return JSON.stringify({running: false});
    const w = app.windows;
    const out = {running: true, windows: []};

    function tabsOf(ids, titles, urls) {
        const tabs = [];
        for (let j = 0; j < ids.length; j++) {
            tabs.push({id: String(ids[j]), title: titles[j], url: urls[j]});
        }
        return tabs;
    }

    try {
        // One Apple Event per property for all windows at once.
        const ids = w.id(), names = w.name(), modes = w.mode();
        const active = w.activeTab.id();
        const tabIds = w.tabs.id(), titles = w.tabs.title(), urls = w.tabs.url();
        const n = ids.length;
        if ([names, modes, active, tabIds, titles, urls].some(a => a.length !== n)) {
            throw new Error("windows changed while listing");
        }
        for (let i = 0; i < n; i++) {
            if (tabIds[i].length !== titles[i].length || tabIds[i].length !== urls[i].length) {
                throw new Error("tabs changed while listing");
            }
            out.windows.push({
                id: String(ids[i]), name: names[i], mode: modes[i],
                activeTabId: String(active[i]),
                tabs: tabsOf(tabIds[i], titles[i], urls[i]),
            });
        }
    } catch (e) {
        // Fall back to one batch per window (still one event per property).
        out.windows = [];
        out.fallback = String(e);
        const ids = w.id();
        for (let i = 0; i < ids.length; i++) {
            try {
                const win = w.byId(ids[i]);
                out.windows.push({
                    id: String(ids[i]), name: win.name(), mode: win.mode(),
                    activeTabId: String(win.activeTab.id()),
                    tabs: tabsOf(win.tabs.id(), win.tabs.title(), win.tabs.url()),
                });
            } catch (e2) {
                // The window closed while we were reading it.
            }
        }
    }
    return JSON.stringify(out);
}
"""

WINDOW_TITLES_JXA = r"""
function run(argv) {
    const proc = Application("System Events").processes.byName(argv[0]);
    return JSON.stringify(proc.windows.title());
}
"""


@dataclass(frozen=True)
class EdgeTab:
    """One open Edge tab.

    ``window_id`` and ``tab_id`` are AppleScript ids and are what actions use.
    ``window_index`` and ``tab_index`` (1-based) only describe the position at
    listing time.
    """

    title: str
    url: str
    window_id: str
    tab_id: str
    window_index: int
    tab_index: int
    active: bool
    profile_name: Optional[str] = None
    incognito: bool = False

    @property
    def ref(self) -> str:
        return f"{self.window_id}:{self.tab_id}"


def parse_ref(ref: str) -> tuple[str, str]:
    """Split ``"<window id>:<tab id>"`` into its parts."""
    window_id, sep, tab_id = (ref or "").strip().partition(":")
    if not sep or not window_id.isdigit() or not tab_id.isdigit():
        raise ValueError(f"invalid tab reference: {ref!r}")
    return window_id, tab_id


def profile_from_title(window_name: str, ax_title: str) -> Optional[str]:
    """Return the profile in an accessibility window title, if it belongs to
    the Edge window called ``window_name``.

    Edge titles its windows "<active tab title> - Microsoft Edge - <profile>"
    (just "... - Microsoft Edge" while only one profile exists). Profile names
    may themselves contain " - " or "-", so the window name is stripped as a
    prefix rather than splitting from the right.
    """
    if window_name:
        prefix = window_name + " - "
        if not ax_title.startswith(prefix):
            return None
        rest = ax_title[len(prefix):]
    else:
        rest = ax_title
    product, sep, profile = rest.partition(" - ")
    if not product.startswith("Microsoft Edge"):
        return None
    profile = profile.strip()
    return profile or None


def profile_for_window(window_name: str, ax_titles: Iterable[str]) -> Optional[str]:
    """Profile of an Edge window, or None when unknown or ambiguous."""
    found = {
        p for p in (profile_from_title(window_name, t) for t in ax_titles) if p
    }
    return found.pop() if len(found) == 1 else None


def build_tabs(windows: Sequence[Dict[str, Any]], ax_titles: Sequence[str] = ()) -> List[EdgeTab]:
    tabs: List[EdgeTab] = []
    for wi, win in enumerate(windows, start=1):
        name = str(win.get("name") or "")
        incognito = win.get("mode") == "incognito"
        profile = "InPrivate" if incognito else profile_for_window(name, ax_titles)
        active_id = str(win.get("activeTabId") or "")
        for ti, raw in enumerate(win.get("tabs") or [], start=1):
            tab_id = str(raw.get("id") or "")
            tabs.append(
                EdgeTab(
                    title=str(raw.get("title") or "") or "Untitled",
                    url=str(raw.get("url") or ""),
                    window_id=str(win.get("id") or ""),
                    tab_id=tab_id,
                    window_index=wi,
                    tab_index=ti,
                    active=bool(active_id) and tab_id == active_id,
                    profile_name=profile,
                    incognito=incognito,
                )
            )
    return tabs


def search_tabs(tabs: Sequence[EdgeTab], query: str) -> List[EdgeTab]:
    """Rank tabs by how well title, URL or profile match ``query``."""
    q = (query or "").strip().lower()
    if not q:
        return list(tabs)
    tokens = q.split()
    scored = []
    for order, tab in enumerate(tabs):
        title = tab.title.lower()
        url = tab.url.lower()
        profile = (tab.profile_name or "").lower()
        if q == title:
            score = 1000
        elif q == url:
            score = 900
        elif q in title:
            score = 500 + (100 if title.startswith(q) else 0)
        elif q in url:
            score = 300 + (100 if f"://{q}" in url or f".{q}." in url else 0)
        elif q in profile:
            score = 150
        elif all(any(t in field for field in (title, url, profile)) for t in tokens):
            score = 100
        else:
            continue
        if tab.active:
            score += 50
        scored.append((-score, order, tab))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [tab for _, _, tab in scored]


class TabStore:
    """Loads the open tabs of the configured Edge app."""

    def __init__(self, app_path: Optional[Path] = None) -> None:
        app = app_path or edge_app_path()
        self.app_path = str(app)
        self.process_name = edge_executable_name(app)

    def _start_title_query(self) -> Optional[subprocess.Popen]:
        try:
            return subprocess.Popen(
                ["osascript", "-l", "JavaScript", "-e", WINDOW_TITLES_JXA, self.process_name],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        except OSError:
            return None

    @staticmethod
    def _finish_title_query(proc: Optional[subprocess.Popen], deadline: float) -> List[str]:
        if proc is None:
            return []
        try:
            out, _ = proc.communicate(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            return []
        if proc.returncode != 0:
            return []
        try:
            titles = json.loads(out)
        except json.JSONDecodeError:
            return []
        return [str(t) for t in titles if t] if isinstance(titles, list) else []

    def load(self) -> List[EdgeTab]:
        """Return all open tabs. Raises EdgeError when Edge cannot be read."""
        start = time.monotonic()
        # Ask System Events for window titles (profile names) in parallel.
        title_proc = self._start_title_query()
        try:
            data = run_jxa(LIST_TABS_JXA, [self.app_path], timeout=LIST_TIMEOUT)
            if not isinstance(data, dict) or not data.get("running"):
                raise EdgeError("Microsoft Edge is not running", "Start Edge and try again")
        except BaseException:
            if title_proc is not None:
                title_proc.kill()
                title_proc.communicate()
            raise
        ax_titles = self._finish_title_query(title_proc, start + PROFILE_TIMEOUT)
        return build_tabs(data.get("windows") or [], ax_titles)


__all__ = [
    "EdgeError",
    "EdgeTab",
    "TabStore",
    "build_tabs",
    "parse_ref",
    "profile_for_window",
    "profile_from_title",
    "search_tabs",
]
