# Edge Control

Control Microsoft Edge from Alfred: open profiles and search, switch to or close open tabs.

## Usage

### `ep`: profiles

Search Edge profiles by name, email or folder name.

<img src="images/profiles.png" width="600" alt="Edge Profiles Search">

* ↩︎ Open the profile in a new window (on the Profile Start URL)
* ⌘↩︎ Copy the profile's directory path

### `et`: tabs

Search all open tabs across windows and profiles by title, URL or profile name. ⭐ marks the active tab of each window.

<img src="images/tabs.png" width="600" alt="Edge Tabs Search">

* ↩︎ Switch to the tab (only its window comes forward)
* ⌘↩︎ Copy the tab's URL
* ⌥↩︎ Close the tab

Tabs are addressed by their Edge window and tab ids, so switching or closing always hits the tab you picked, even if tabs were moved or reordered after the list was shown.

## Configuration

Alfred Preferences → Workflows → Edge Control → Configure Workflow:

| Setting | Variable | Default |
| --- | --- | --- |
| Profile Start URL | `EDGE_PROFILE_START_URL` | `edge://newtab`. Leave empty for Edge's own start page. |
| Python Path | `PYTHON_PATH` | Empty: the first of `/opt/homebrew/bin/python3`, `/usr/local/bin/python3`, `/usr/bin/python3` |
| Edge Application Path | `EDGE_APP` | `/Applications/Microsoft Edge.app`. Point it at Edge Beta, Dev or Canary to control those. |
| Edge User Data Directory | `EDGE_USER_DATA_DIR` | `~/Library/Application Support/Microsoft Edge` (use the matching folder for Beta, Dev or Canary) |

## Setup

### Requirements

* Alfred 6 (or Alfred 5) with the Powerpack
* Microsoft Edge
* Python 3.9 or later (Homebrew Python, or the one that comes with the Xcode Command Line Tools). No extra packages.

### Permissions

* **Automation** (required for `et`): the first time, macOS asks whether Alfred may control Microsoft Edge. Click OK. If you denied it, enable it in System Settings → Privacy & Security → Automation → Alfred → Microsoft Edge.
* **Accessibility** (optional, for profile names in `et`): Edge's AppleScript interface does not say which profile a window belongs to, so `et` reads it from the window title ("… - Microsoft Edge - Work") through System Events (macOS may also ask whether Alfred may control System Events). Without these permissions, tabs are listed without a profile name. InPrivate windows are labelled "InPrivate" either way.

## Why `ew` (Workspaces) was removed

Earlier versions had an `ew` keyword to search and open Edge Workspaces. It was removed in 0.6.0 because it can no longer work:

* Edge 158 (released 2026-11-19) disables Workspaces V1 by default, and Edge 159 removes it. Since Edge 145–149, workspaces have been migrated to Workspaces V2, which is stored in Edge Sync instead of OneDrive and no longer supports sharing.
* `ew` depended on V1: it read the V1 cache file `<profile>/Workspaces/WorkspacesCache` and launched workspaces with the undocumented `--launch-workspace=<id>` flag. With V1 gone the list is empty ("No workspaces"), even when Alfred has Full Disk Access.
* Microsoft does not support opening a specific workspace from outside Edge: V2 has no command-line flag, URL or shortcut for it, and invite links went away together with sharing.

Possible alternatives, not implemented: the "Default workspace for external links" setting (only one fixed workspace), or Accessibility scripting that clicks through the workspace menu (fragile).

Sources: [Microsoft Edge release notes (Stable channel)](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-relnote-stable-channel), [Microsoft Q&A: launching Edge to a specific workspace](https://learn.microsoft.com/en-us/answers/questions/1365453/how-to-launch-microsoft-edge-to-a-specific-workspa), [Chrome Story: Edge Workspaces V2, what changed](https://chromestory.com/2026/06/edge-workspaces-v2-what-changed/).

## Troubleshooting

### `et` shows an error instead of tabs
The item says what went wrong:
* "Microsoft Edge is not running": start Edge.
* "Alfred is not allowed to control Microsoft Edge": grant Automation permission (see above).
* "Microsoft Edge did not answer within 5 s": Edge is busy or showing a modal dialog. Try again.
* "Microsoft Edge not found": check Edge Application Path.

### `ep` shows "No Edge profiles found"
* Open Edge at least once.
* Check Edge User Data Directory, especially for Beta, Dev or Canary.

### Python errors
* Set Python Path to a Python 3.9+ executable.

## Development

Unit tests run without Edge:

```sh
python3 -m unittest discover -s tests -v
```

## Privacy & Security

This workflow:
* Only reads Edge's `Local State` file and asks Edge for its open windows and tabs
* Does not store or transmit any data
* Does not access browsing history or passwords
* Needs no network access

## Support

* Report issues: [GitHub Issues](https://github.com/jiywww/edge-alfred-workflow/issues)
* Latest version: [GitHub Releases](https://github.com/jiywww/edge-alfred-workflow/releases)

## License

MIT License. See [LICENSE](LICENSE).
