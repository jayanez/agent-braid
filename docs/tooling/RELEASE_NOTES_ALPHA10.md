<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Release notes for 0.1.0-alpha.10

**Draft: not published yet.** A research alpha for a small, voluntary team pilot with Claude Code on macOS arm64 and Linux x86_64
([pilot kit](../pilot/README.md)). `<tag>` and `<commit>` are the release tag and its source commit: **pending the published build**.

## Why update from alpha.9

Alpha.9 is [withdrawn](RELEASE_NOTES_ALPHA9.md). What was wrong, and is corrected here ([details](DATA_AND_LICENSE_NOTE.md#4-known-defects-of-alpha9)):

- It could answer `independent-candidate` for work that conflicts. The cases of our test corpus are corrected, and it covers nothing else.
- With `GIT_DIR` set, an analysis could read a repository that is not registered.
- On uncommitted work, `git` ran commands that its configuration names, such as `clean` filters.
- When the base branch had moved, it refused without a reason.

## What is new

- **Safer answers.** A path that equals or contains another is a conflict, and a doubtful pair is `unknown` (#2074). Commits are
  also checked with `git merge-tree`; a clean merge never makes a pair independent (#2052).
- **One command to register, one to delete.** `plugin register` and `plugin delete-data` show a list and ask once (#2075).
- **Clearer diagnosis.** `plugin doctor` gives a verdict and the next command. The server also starts with a damaged registry
  (#2049, #2073).
- **Parallel calls** wait up to 30 seconds instead of being refused at once (#2073).
- **Changed behaviour.** A plan (`units`) whose tasks share no file is refused, because a plan cannot show independence
  (#1626, #2079).
- **Installer.** It checks the platform and the versions, and changes nothing if they do not fit (#2050).
- **Data directory.** The opened repository cannot supply the registry. A relative path in `AGENT_BRAID_HOME` is refused: the server
  starts without repositories, and `plugin-status` says what to correct. A relative or empty `XDG_DATA_HOME` is ignored.
- **Licence texts.** The package lists the libraries inside the Python runtimes and the Rust libraries inside three Python packages, with
  their texts, and leaves out Tcl/Tk and other parts that nothing uses. [Small gaps remain](DATA_AND_LICENSE_NOTE.md#7-third-party-components).

## Install, update, go back, delete

In a terminal, inside your repository (**pending the published build**):

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/<commit>/install.sh -o ~/braid.sh
sh ~/braid.sh --host claude --ref <tag>
~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch plugin register
```

Then reconnect `agent-braid` in `/mcp`, or start a new session.

- **Update from alpha.9.** Run `claude plugin marketplace remove agent-braid` first, because Claude Code keeps the old source. Then
  install as above. Your registration, reports and consents stay.
- **Go back.** The same steps with `--ref agent-braid--v0.1.0-alpha.9`. That brings its defects back. To stop using the plugin,
  prefer `claude plugin disable agent-braid@agent-braid --scope user`.
- **Delete.** Run `plugin delete-data` **before** you remove the plugin ([what it does not reach](DATA_AND_LICENSE_NOTE.md#5-how-to-delete-everything)).

The default installation, without `--ref`, still gives alpha.9.

## Known limits

- `independent-candidate` compares paths, not meaning. It is not permission to merge. Review and test as always.
- Give the base branch itself: with an older commit, later changes of the base are not seen.
- Claude often does not call the plugin unless you name it ([53 calls in 300 test requests](../../specs/091-invocation-gate/spec.md)).
- Two findings, pr-1049 and pr-1363, are open in laboratory code that the plugin's server does not use.
- The release is not signed and has no complete SBOM.

## Experimental, and off by default

System One (shadow and advice), Braid Harness and Braid Lightning. None is needed for the pilot, and no benefit is shown.
Local usage counts are off too.

## Not validated

- **Run so far:** on local builds of pre-release commits, on macOS arm64, without a host session. Alpha.9 and alpha.10 each read
  the registry of the other, and an analysis by one kept the reports of the other.
- **Not run yet:** the installation from the tag, a Claude Code session, Linux, WSL, and the time to a first answer. Codex and
  OpenCode were not run with this version. Managed settings were tried only with alpha.9, on a Linux runner and without a session
  ([what was tried](../pilot/ADMIN_GUIDE.md#managed-settings)).
- `independent_validation`: `pending`. No external person has reproduced or audited this release.

## Optional: the companion with notices and the inbox

**Conditional, only if the pilot build has it** ([what to keep or delete](../pilot/README.md#the-companion-in-the-build)).
A second, **experimental** plugin, `agent-braid-notify`, for Claude Code 2.1.358 or later. Only the installer option
`--with-notices` adds it, and the main plugin does not need it. No session has run it.

- **Notices.** The model gets a notice when `git merge <branch>` or `git rebase <branch>` would conflict. Not every form of
  these commands is checked. It blocks nothing, and silence does not mean that there is no conflict.
- **Inbox.** The activity viewer lists the sessions that wait for a person. It only informs: you answer in the session.

Turn it off with `plugin notices --mode off`. [What it reads, records and sends](DATA_AND_LICENSE_NOTE.md#9-optional-the-companion-with-notices-and-the-inbox).
