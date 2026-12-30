<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Notes of the next build: what they must say (draft, 2026-12-30)

A draft by a model agent, read in the code of `develop` at `0d5ba6d4`. It is not the release notes, names no version and publishes nothing. The
rows "after alpha.10" of the [migration notes](../../tooling/COMPATIBILITY.md#migration-notes) have each change in full.

## Do this after the update: the activity viewer

Hooks that alpha.10 or earlier printed are answered with `410`, and their events are not shown. With the viewer stopped, they still send the event
and the ingest token to whatever has the port.

1. Stop the viewer.
2. Start it with `agent-braid view serve --rotate-token`.
3. Print the hooks again with `agent-braid view env --host claude --port <port>`, with the port that the viewer printed.
4. Put them in the settings of the host in place of the old ones. Restart a host that reads the token from its environment.

A page that was open needs a new link of the viewer.

## New refusals

- **A checkout that another user of the computer can change** (the way to it, its top directory or its Git data) is refused. `plugin doctor` names
  the place of a registered one and what to do. `status`, `verify` and `recover` go on and say so
  ([the list](../../../SECURITY.md#what-the-git-analysis-still-trusts)).
- **A directory or an output where another user can exchange what is written** is refused: a private run, its grant store, the directories of the
  host configuration and an output file.
- **Output files.** `analyze-git`, `plan-git` and `propose-exchange` make a new one with mode `600`. They also refuse an output file with a second
  name, one of another user, and some links at its name.
- **`analyze-git`** refuses a clone made with `--shared` or `--reference`, and a directory made with `--separate-git-dir`.
- **`check-ownership`** refuses a working tree with an index entry marked assume-unchanged or skip-worktree (what a sparse checkout left out does
  not count), and lists a submodule with files as `unknown`, so the unit is `partial`.
- **`lightning run`** stops with `paid-route-refused` when `CLAUDE_CODE_USE_FOUNDRY` is set.

## Other changes to say

- **Redaction.** Braid Lightning takes more text for a credential, so ordinary text of these forms is marked or refused too. `redactionVersion` of
  an export has another value; it does not mean that the content changed.
- **Not in the package.** Eleven laboratory modules are not in the plugin or the Python package. No command, tool or skill uses them. The names are
  in `LABORATORY_MODULES` of `build_support.py`.
- **The two medium defects of alpha.10** with shared directories are corrected
  ([what they are](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10)).

The reviews of these corrections are independent model reviews, not human ones. `independent_validation` stays `pending`.
