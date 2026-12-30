<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Agent Braid activity viewer (web bundle)

The first-party web bundle of the read-only activity viewer
([SPEC-061](../../specs/061-activity-viewer/spec.md)). It is a companion to the native
plugin, not part of it: the plugin tree `integrations/agent-braid/` contains no viewer
code. The user guide is [docs/tooling/VIEWER.md](../../docs/tooling/VIEWER.md).

## Contents

| Path | Role |
|---|---|
| `web/index.html` | Page shell with the single inline import map the server hashes for its policy. The map has the SHA-256 of `braid-scene.js` and of the vendored modules |
| `web/loom.js` | Dashboard shell: event stream client, app bar, Now sentence and KPI tiles, filter chips, details rail, playback, plan, collision and duration panels, tabs (events table, summary, legend, help) |
| `web/state.js` | Shared state and derived model (agents, crossings, axis, overlaps, filters, URL hash, live subset, plans, short lane ids, Now facts); no DOM, no network |
| `web/timeline.js` | The live loom (default view): one thread per session and subagent on a real time axis, waiting tethers, tool beads, the now edge, keyboard listbox, zoom and pan |
| `web/planmap.js` | The plan map: one analysis report's operations in dependency columns and their classified pairs, with no time axis |
| `web/inbox.js` | The pending-attention panel: reads `/pending`, lists the agents that wait for a person, title count and opt-in system notification. It only notifies and stores nothing |
| `web/session.js` | The two keys of the tab and `ask`, the only way in which the page asks the viewer for something |
| `web/strings.js` | Every user-facing string in Spanish and English, with language detection (manual choice, browser or desktop-app locale, server hint, English) |
| `web/braid-scene.js` | Explore 3D: the Three.js scene of the same lanes, with camera presets and fly-to-selected, bound to the same model and details rail |
| `web/style.css` | Styles |
| `web/vendor/` | Vendored Three.js r186 (MIT) with its licence and `manifest.json` of SHA-256 hashes ([ADR 0033](../../docs/adr/0033-vendored-threejs-mit-boundary.md)) |

## Rules this bundle follows

- Served only by `agent-braid view serve` on loopback; the page makes no request to
  another origin, uses no `eval` and no remote script, style, font or image.
- Read-only: it has no control that runs, schedules, grants or writes anything. The
  page shows `executionAuthorization: false` and never shows a path (watched roots are
  `root 1` to `root 8`).
- Vendored files are not edited; their hashes are checked against the manifest
  (`tests/test_view_web_bundle.py`, `tests/test_view_boundaries.py`).

## Source checkout and wheel

From a source checkout the server reads this directory directly. The build copies it,
including `web/vendor/`, into the wheel as `agent_braid/view_assets/web` (`build_support.py`),
and `view serve` falls back to that copy when no checkout is present. Both paths are
checked by `tests/test_view_packaging.py`.

## Changing it

Edit the first-party files only. After a change of `braid-scene.js`, or with a new version of Three.js, put the new hashes in the
`integrity` member of the import map in `index.html`: without them browsers refuse the 3D code, and a bundle test fails and shows the hashes. A second inline import map in `index.html` is refused by the
server at start, and a remote reference or code evaluation is refused by the bundle tests. Keep
every user-visible statement within the non-claim of the viewer: a rendered shape, label
or class is not a guarantee, and no shape ranks one class as safer than another.

That bundle test compares the hashes with the files. Whether a browser refuses a changed file is tested only with a Chromium browser, and skipped without one. Run it from the root of the
repository after a change of the import map or of the vendored files:

```sh
AGENT_BRAID_TEST_BROWSER="<path of the Chrome or Chromium program>" \
  python3 -m unittest -v tests.test_view_web_bundle.SceneIntegrityInABrowserTests
```
