"""Unit tests that run without Microsoft Edge.

Run from the repository root:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import alfred_json  # noqa: E402
import edge_jxa  # noqa: E402
import edge_open  # noqa: E402
import edge_open_tab  # noqa: E402
import edge_paths  # noqa: E402
import edge_profiles  # noqa: E402
import edge_tabs  # noqa: E402
from edge_profile_store import ProfileStore  # noqa: E402
from edge_tabs_store import (  # noqa: E402
    EdgeError,
    TabStore,
    build_tabs,
    parse_ref,
    profile_for_window,
    profile_from_title,
    search_tabs,
)

# Shape of what LIST_TABS_JXA returns (taken from a live Edge 158 listing).
WINDOWS = [
    {
        "id": "101",
        "name": "jiywww/edge-alfred-workflow",
        "mode": "normal",
        "activeTabId": "12",
        "tabs": [
            {"id": "11", "title": "Inbox", "url": "https://mail.example.com/"},
            {"id": "12", "title": "jiywww/edge-alfred-workflow", "url": "https://github.com/jiywww/edge-alfred-workflow"},
        ],
    },
    {
        "id": "102",
        "name": "Create Leave Request",
        "mode": "normal",
        "activeTabId": "21",
        "tabs": [{"id": "21", "title": "Create Leave Request", "url": "https://hr.example.ac.uk/"}],
    },
    {
        "id": "103",
        "name": "Secret",
        "mode": "incognito",
        "activeTabId": "31",
        "tabs": [{"id": "31", "title": "Secret", "url": "https://example.org/"}],
    },
]
AX_TITLES = [
    "jiywww/edge-alfred-workflow - Microsoft Edge - Will",
    "Create Leave Request - Microsoft Edge - KTP-UoL",
    "Secret - Microsoft Edge - InPrivate",
]


class ProfileTitleTests(unittest.TestCase):
    def test_plain_profile(self):
        self.assertEqual(profile_from_title("Docs", "Docs - Microsoft Edge - Will"), "Will")

    def test_hyphenated_profile(self):
        # The old regex ([^-]+)$ could not parse this.
        self.assertEqual(profile_from_title("Req", "Req - Microsoft Edge - KTP-UoL"), "KTP-UoL")
        self.assertEqual(profile_from_title("A", "A - Microsoft Edge - Work - EU"), "Work - EU")

    def test_window_name_with_separator(self):
        title = "Account Settings - Rockstar Games - Microsoft Edge - Will"
        self.assertEqual(profile_from_title("Account Settings - Rockstar Games", title), "Will")

    def test_single_profile_title_has_no_profile(self):
        self.assertIsNone(profile_from_title("Docs", "Docs - Microsoft Edge"))

    def test_other_window(self):
        self.assertIsNone(profile_from_title("Docs", "Mail - Microsoft Edge - Will"))
        self.assertIsNone(profile_from_title("Docs", "Docs - Safari - Will"))

    def test_ambiguous_window_names(self):
        titles = ["New tab - Microsoft Edge - Will", "New tab - Microsoft Edge - Work"]
        self.assertIsNone(profile_for_window("New tab", titles))
        self.assertEqual(profile_for_window("New tab", titles[:1] * 2), "Will")
        self.assertIsNone(profile_for_window("New tab", []))


class BuildTabsTests(unittest.TestCase):
    def setUp(self):
        self.tabs = build_tabs(WINDOWS, AX_TITLES)

    def test_ids_and_positions(self):
        self.assertEqual([t.ref for t in self.tabs], ["101:11", "101:12", "102:21", "103:31"])
        self.assertEqual([(t.window_index, t.tab_index) for t in self.tabs], [(1, 1), (1, 2), (2, 1), (3, 1)])

    def test_active_flag_by_tab_id(self):
        self.assertEqual([t.active for t in self.tabs], [False, True, True, True])

    def test_profiles(self):
        self.assertEqual([t.profile_name for t in self.tabs], ["Will", "Will", "KTP-UoL", "InPrivate"])

    def test_no_accessibility_means_no_profile(self):
        tabs = build_tabs(WINDOWS, [])
        self.assertEqual([t.profile_name for t in tabs], [None, None, None, "InPrivate"])

    def test_missing_fields(self):
        tabs = build_tabs([{"id": "1", "tabs": [{"id": "2"}]}])
        self.assertEqual(tabs[0].title, "Untitled")
        self.assertFalse(tabs[0].active)


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.tabs = build_tabs(WINDOWS, AX_TITLES)

    def test_empty_query_keeps_order(self):
        self.assertEqual(search_tabs(self.tabs, "  "), self.tabs)

    def test_title_beats_url(self):
        refs = [t.ref for t in search_tabs(self.tabs, "inbox")]
        self.assertEqual(refs, ["101:11"])

    def test_profile_and_tokens(self):
        self.assertEqual([t.ref for t in search_tabs(self.tabs, "ktp")], ["102:21"])
        self.assertEqual([t.ref for t in search_tabs(self.tabs, "github will")], ["101:12"])

    def test_no_match(self):
        self.assertEqual(search_tabs(self.tabs, "zzz"), [])


class ParseRefTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_ref("1048617432:1048617445"), ("1048617432", "1048617445"))

    def test_invalid(self):
        for bad in ("", "1", "1:", ":1", "a:1", "1:2:3", "1;2"):
            with self.assertRaises(ValueError, msg=bad):
                parse_ref(bad)


class TabsFilterOutputTests(unittest.TestCase):
    def setUp(self):
        self.tabs = build_tabs(WINDOWS, AX_TITLES)

    def test_item_shape(self):
        item = edge_tabs.format_tab(self.tabs[1])
        self.assertEqual(item["title"], "jiywww/edge-alfred-workflow ⭐")
        self.assertEqual(item["arg"], "101:12")
        self.assertEqual(item["variables"], {"action": "switch"})
        self.assertEqual(item["mods"]["alt"]["arg"], "101:12")
        self.assertEqual(item["mods"]["alt"]["variables"], {"action": "close"})
        self.assertEqual(item["mods"]["cmd"]["arg"], self.tabs[1].url)
        self.assertTrue(Path(item["icon"]["path"]).is_file())
        self.assertIn("Will", item["subtitle"])
        self.assertNotIn("📂", json.dumps(item, ensure_ascii=False))

    def test_inactive_tab_has_no_star(self):
        self.assertNotIn("⭐", edge_tabs.format_tab(self.tabs[0])["title"])

    def test_no_match_item(self):
        items = edge_tabs.build_items(self.tabs, "zzz")
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["valid"])

    def test_result_cap(self):
        many = build_tabs([{"id": "1", "activeTabId": "0", "tabs": [{"id": str(i), "title": f"t{i}", "url": "u"} for i in range(1, 61)]}])
        items = edge_tabs.build_items(many, "")
        self.assertEqual(len(items), edge_tabs.MAX_RESULTS + 1)
        self.assertFalse(items[-1]["valid"])

    def _run_main(self, side_effect):
        buf = io.StringIO()
        with mock.patch.object(edge_tabs.TabStore, "load", side_effect=side_effect), redirect_stdout(buf):
            self.assertEqual(edge_tabs.main(["edge_tabs.py"]), 0)
        return json.loads(buf.getvalue())["items"]

    def test_listing_failure_shows_error_item(self):
        items = self._run_main(EdgeError("Microsoft Edge did not answer within 5 s", "try again"))
        self.assertEqual(items[0]["title"], "Microsoft Edge did not answer within 5 s")
        self.assertFalse(items[0]["valid"])

    def test_unexpected_failure_shows_error_item(self):
        items = self._run_main(RuntimeError("boom"))
        self.assertEqual(len(items), 1)
        self.assertIn("boom", items[0]["subtitle"])

    def test_no_windows(self):
        items = self._run_main(lambda: [])
        self.assertEqual(items[0]["title"], "No open Edge tabs")


class TabStoreTests(unittest.TestCase):
    def test_not_running_raises(self):
        store = TabStore(Path("/Applications/Microsoft Edge.app"))
        with mock.patch("edge_tabs_store.run_jxa", return_value={"running": False}), \
                mock.patch.object(TabStore, "_start_title_query", return_value=None):
            with self.assertRaises(EdgeError) as cm:
                store.load()
        self.assertIn("not running", cm.exception.title)

    def test_load_combines_listing_and_titles(self):
        store = TabStore(Path("/Applications/Microsoft Edge.app"))
        with mock.patch("edge_tabs_store.run_jxa", return_value={"running": True, "windows": WINDOWS}), \
                mock.patch.object(TabStore, "_start_title_query", return_value=None), \
                mock.patch.object(TabStore, "_finish_title_query", return_value=AX_TITLES):
            tabs = store.load()
        self.assertEqual(tabs[2].profile_name, "KTP-UoL")


class OsascriptErrorTests(unittest.TestCase):
    def test_automation_denied(self):
        err = edge_jxa.explain_osascript_error("execution error: Error: Not authorized to send Apple events to Microsoft Edge. (-1743)")
        self.assertIn("not allowed", err.title)
        self.assertIn("Automation", err.hint)

    def test_app_missing(self):
        self.assertIn("not found", edge_jxa.explain_osascript_error("Application can't be found. (-2700)").title)

    def test_timeout(self):
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("osascript", 5)):
            with self.assertRaises(edge_jxa.EdgeError) as cm:
                edge_jxa.run_jxa("x")
        self.assertIn("did not answer", cm.exception.title)

    def test_args_are_passed_separately(self):
        done = subprocess.CompletedProcess([], 0, stdout='{"ok": true}\n', stderr="")
        with mock.patch("subprocess.run", return_value=done) as run:
            self.assertEqual(edge_jxa.run_jxa("SCRIPT", ["a b", '"; quit'], timeout=1), {"ok": True})
        self.assertEqual(run.call_args.args[0], ["osascript", "-l", "JavaScript", "-e", "SCRIPT", "a b", '"; quit'])


class TabActionTests(unittest.TestCase):
    def test_passes_ids(self):
        with mock.patch("edge_open_tab.run_jxa", return_value={"ok": True}) as run, \
                mock.patch("edge_open_tab.edge_app_path", return_value=Path("/A/Edge.app")):
            edge_open_tab.tab_action("close", "101:12")
        self.assertEqual(run.call_args.args[1], ["/A/Edge.app", "close", "101", "12"])

    def test_reports_failure(self):
        with mock.patch("edge_open_tab.run_jxa", return_value={"ok": False, "error": "The tab is no longer open"}):
            with self.assertRaises(EdgeError) as cm:
                edge_open_tab.tab_action("switch", "1:2")
        self.assertEqual(cm.exception.title, "The tab is no longer open")

    def test_main_exit_codes(self):
        with mock.patch.dict(os.environ, {"action": "close"}), \
                mock.patch("edge_open_tab.run_jxa", return_value={"ok": True}):
            self.assertEqual(edge_open_tab.main(["x", "1:2"]), 0)
        with mock.patch.dict(os.environ, {"action": "explode"}):
            self.assertEqual(edge_open_tab.main(["x", "1:2"]), 64)
        self.assertEqual(edge_open_tab.main(["x", "1-2"]), 64)
        self.assertEqual(edge_open_tab.main(["x"]), 64)


class FakeEdgeDataTests(unittest.TestCase):
    """Profiles, paths and configuration against a temporary user data dir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "Local State").write_text(json.dumps({"profile": {"info_cache": {
            "Default": {"name": "Will", "user_name": "will@example.com"},
            "Profile 2": {"name": "KTP-UoL"},
            "Profile 9": {"name": "Hidden", "is_omitted_from_ui": True},
        }}}), encoding="utf-8")
        app = self.tmp / "Microsoft Edge Beta.app"
        (app / "Contents/MacOS").mkdir(parents=True)
        (app / "Contents/MacOS/Microsoft Edge Beta").write_text("")
        with open(app / "Contents/Info.plist", "wb") as fh:
            plistlib.dump({"CFBundleExecutable": "Microsoft Edge Beta"}, fh)
        self.app = app
        env = mock.patch.dict(os.environ, {"EDGE_USER_DATA_DIR": str(self.tmp), "EDGE_APP": str(app)})
        env.start()
        self.addCleanup(env.stop)

    def test_edge_app_config(self):
        self.assertEqual(edge_paths.edge_app_path(), self.app)
        self.assertEqual(edge_paths.edge_binary(), self.app / "Contents/MacOS/Microsoft Edge Beta")
        self.assertEqual(edge_paths.edge_executable_name(), "Microsoft Edge Beta")

    def test_edge_app_missing_falls_back(self):
        with mock.patch.dict(os.environ, {"EDGE_APP": str(self.tmp / "Nope.app")}), \
                mock.patch.object(edge_paths, "DEFAULT_EDGE_APP", str(self.app)):
            self.assertEqual(edge_paths.edge_app_path(), self.app)

    def test_profiles_items(self):
        store = ProfileStore()
        store.load()
        items = edge_profiles.build_items(store.search(""), "", True)
        self.assertEqual([i["title"] for i in items], ["Will", "KTP-UoL"])
        self.assertEqual(items[0]["arg"], "Default")
        self.assertEqual(items[0]["mods"]["cmd"]["arg"], str(self.tmp / "Default"))
        self.assertNotIn("alt", items[0]["mods"])
        self.assertTrue(Path(items[0]["icon"]["path"]).is_file())

    def test_profiles_search_and_errors(self):
        store = ProfileStore()
        store.load()
        self.assertEqual([p.dir_name for p in store.search("ktp")], ["Profile 2"])
        items = edge_profiles.build_items([], "zzz", True)
        self.assertIn("No profiles matching", items[0]["title"])
        items = edge_profiles.build_items([], "", False)
        self.assertEqual(items[0]["title"], "No Edge profiles found")
        self.assertFalse(items[0]["valid"])

    def test_open_command_uses_config(self):
        with mock.patch("subprocess.Popen") as popen, \
                mock.patch.dict(os.environ, {"EDGE_PROFILE_START_URL": "about:blank"}):
            self.assertEqual(edge_open.main(["edge_open.py", "Profile 2"]), 0)
        self.assertEqual(popen.call_args.args[0], [
            str(self.app / "Contents/MacOS/Microsoft Edge Beta"),
            "--profile-directory=Profile 2", "--new-window", "about:blank"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_open_without_start_url(self):
        with mock.patch("subprocess.Popen") as popen, \
                mock.patch.dict(os.environ, {"EDGE_PROFILE_START_URL": ""}):
            edge_open.main(["edge_open.py", "Default"])
        self.assertEqual(popen.call_args.args[0][-1], "--new-window")

    def test_open_rejects_unknown_profile(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertEqual(edge_open.main(["edge_open.py", "Profile 42"]), 2)
        popen.assert_not_called()


class RunShTests(unittest.TestCase):
    def _run(self, env_extra):
        env = {"PATH": "/usr/bin:/bin", **env_extra}
        return subprocess.run(
            ["/bin/bash", str(SCRIPTS / "run.sh"), "alfred_json.py"],
            capture_output=True, text=True, env=env, timeout=10,
        )

    def test_configured_python_is_used(self):
        res = self._run({"PYTHON_PATH": sys.executable})
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_bad_python_path_falls_back(self):
        res = self._run({"PYTHON_PATH": "/nonexistent/python3"})
        self.assertEqual(res.returncode, 0, res.stderr)


class InfoPlistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ROOT / "info.plist", "rb") as fh:
            cls.plist = plistlib.load(fh)
        cls.objects = {o["uid"]: o for o in cls.plist["objects"]}

    def test_plutil_lint(self):
        res = subprocess.run(["plutil", "-lint", str(ROOT / "info.plist")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_keywords(self):
        keywords = sorted(o["config"]["keyword"] for o in self.objects.values() if "keyword" in o["config"])
        self.assertEqual(keywords, ["ep", "et"])

    def test_no_workspace_leftovers(self):
        raw = (ROOT / "info.plist").read_text()
        self.assertNotIn("workspace", raw.lower())
        for name in ("edge_workspaces.py", "edge_open_workspace.py", "edge_workspace_store.py",
                     "edge_active_workspaces.py", "edge_activate.py", "edge_list_windows", "edge_raise_window"):
            self.assertFalse((SCRIPTS / name).exists(), name)

    def test_connections_reference_existing_objects(self):
        for src, conns in self.plist["connections"].items():
            self.assertIn(src, self.objects)
            for c in conns:
                self.assertIn(c["destinationuid"], self.objects)
        self.assertEqual(set(self.plist["uidata"]), set(self.objects))

    def test_modifiers_are_wired(self):
        def dests(src):
            return {c["modifiers"]: self.objects[c["destinationuid"]]["type"] for c in self.plist["connections"][src]}
        filters = {o["config"]["keyword"]: uid for uid, o in self.objects.items() if "keyword" in o["config"]}
        clip = "alfred.workflow.output.clipboard"
        self.assertEqual(dests(filters["ep"]), {0: "alfred.workflow.action.script", 1048576: clip})
        self.assertEqual(dests(filters["et"]), {0: "alfred.workflow.action.script",
                                                524288: "alfred.workflow.action.script", 1048576: clip})

    def test_scripts_exist_and_use_run_sh(self):
        for o in self.objects.values():
            script = o["config"].get("script")
            if script is None:
                continue
            self.assertIn("./scripts/run.sh", script)
            target = script.split("run.sh", 1)[1].split()[0]
            self.assertTrue((SCRIPTS / target).is_file(), target)
            self.assertNotIn("/opt/homebrew", script)

    def test_configuration_variables(self):
        variables = {u["variable"] for u in self.plist["userconfigurationconfig"]}
        self.assertEqual(variables, {"EDGE_APP", "PYTHON_PATH", "EDGE_PROFILE_START_URL", "EDGE_USER_DATA_DIR"})


class NoHardcodedPathsTests(unittest.TestCase):
    def test_scripts(self):
        for path in SCRIPTS.glob("*.py"):
            text = path.read_text()
            self.assertNotIn("/opt/homebrew", text, path.name)
            self.assertNotIn("icons/", text, path.name)
            self.assertNotIn("/Applications/Microsoft Edge.app/Contents", text, path.name)


if __name__ == "__main__":
    unittest.main()
