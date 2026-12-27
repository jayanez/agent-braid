<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Release notes for 0.1.0-alpha.10

Published as a pre-release on 2026-12-27. A research alpha for a small, voluntary team pilot with Claude Code on macOS arm64 and Linux x86_64
([pilot kit](../pilot/README.md)).

- Tag: `agent-braid--v0.1.0-alpha.10`
- Source commit, which has the installer: `10c36e9f445d19c93b0fae83f3f86e82452053f9`
- Package commit, which the tag names: `d5d036186f9dd9d551e0acbdc0aaf701175769f8`

## Why update from alpha.9

Alpha.9 is [withdrawn](RELEASE_NOTES_ALPHA9.md). What was wrong, and is corrected here ([details](DATA_AND_LICENSE_NOTE.md#4-known-defects-of-alpha9)):

- It could answer `independent-candidate` for work that conflicts. The cases of our test corpus are corrected, and it covers nothing else.
- With `GIT_DIR` set, an analysis could read a repository that is not registered.
- On uncommitted work, `git` ran commands that its configuration names, such as `clean` filters. On committed work it could run a program that
  the repository's own configuration names, such as a text conversion. A plain clone carries no such configuration; an archive or a shared
  directory can.
- A directory whose `.git`, or the configuration in it, names or borrows from another repository could be registered and analysed as if it were its own.
- When the base branch had moved, it refused without a reason.

## What is new

- **Safer answers.** A path that equals or contains another is a conflict, and a doubtful pair is `unknown` (#2074). Commits are
  also checked with `git merge-tree`; a clean merge never makes a pair independent (#2052).
- **One command to register, one to delete.** `plugin register` and `plugin delete-data` show a list and ask once (#2075).
- **Clearer diagnosis.** `plugin doctor` gives a verdict and the next command. The server also starts with a damaged registry
  (#2049, #2073).
- **Parallel calls** wait up to 30 seconds instead of being refused at once (#2073). With long calls, some are still refused with
  `admission-busy`.
- **Changed behaviour.** A plan (`units`) whose tasks share no file is refused with the code
  `units-cannot-answer-independence`, because a plan cannot show independence (#1626, #2079).
- **Some repositories are refused now, with the reason:** those made with `git clone --shared`, `--reference` or `--separate-git-dir`, some
  layouts with links inside `.git`, and a worktree that was moved by hand. `plugin register` or `plugin doctor` names the remedy where there is one, and
  your registration stays ([what is accepted](NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is)).
- **Git 2.31 or later is needed**, and 2.45 or later is better ([why](../pilot/ADMIN_GUIDE.md#git-versions)). An older one is not refused.
- **An analysis writes no index.** It reads a private copy, so it does not disturb a `git` command of yours.
- **A name that is both a tag and a branch is refused:** give `refs/heads/<name>` or `refs/tags/<name>`.
- **Uncommitted work is refused, with the reason,** in a repository that configures a `clean` or `process` filter or defines a hook in its configuration.
  Its commits are analysed.
- **Installer.** It checks the platform and the versions, and changes nothing if they do not fit (#2050).
- **Data directory.** The opened repository cannot supply the registry. A relative path in `AGENT_BRAID_HOME` is refused: the server
  starts without repositories, and `plugin-status` says what to correct. A relative or empty `XDG_DATA_HOME` is ignored.
- **`launch` uses only the absolute entries of `PATH`.** A relative or empty one could name a `git` that the opened repository carries.
- **`registry.json.bak` is a copy of the last registry that this version wrote.** After a damage you can copy it back. What you changed by hand
  or with an older version since then is not in it: check the consents afterwards ([details](NATIVE_PLUGINS.md#reading-the-status)).
- **`telemetry purge` deletes the store without opening it,** so it also removes a damaged one.
- **Licence texts.** The package lists the libraries inside the Python runtimes and the Rust libraries inside three Python packages, with
  their texts, and leaves out Tcl/Tk and other parts that nothing uses. [Small gaps remain](DATA_AND_LICENSE_NOTE.md#7-third-party-components).

## Install, update, go back, delete

In a terminal, inside your repository:

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/10c36e9f445d19c93b0fae83f3f86e82452053f9/install.sh -o ~/braid.sh
sh ~/braid.sh --host claude --ref agent-braid--v0.1.0-alpha.10
~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch plugin register
```

Then start a new session of Claude Code, or run `/reload-plugins` in one that is open.

- **Update from alpha.9.** Run `claude plugin marketplace remove agent-braid` first, because Claude Code keeps the old source. Then
  install as above. Your registration, reports and consents stay.
- **Go back.** The same steps with `--ref agent-braid--v0.1.0-alpha.9`. That brings its defects back. To stop using the plugin,
  prefer `claude plugin disable agent-braid@agent-braid --scope user`.
- **Delete.** Run `plugin delete-data` **before** you remove the plugin ([what it does not reach](DATA_AND_LICENSE_NOTE.md#5-how-to-delete-everything)).
  Claude Code can leave the files of the plugin on the disk ([how to remove them](../pilot/EXAMPLES.md#after-you-leave)).

The default installation, without `--ref`, still gives alpha.9, which is withdrawn. The pilot installs by tag.

## Known limits

- `independent-candidate` compares paths, not meaning. It is not permission to merge. Review and test as always.
- Give the base branch itself: with an older commit, later changes of the base are not seen.
- In a worktree, Git does not compare ignored files, files marked assume-unchanged or skip-worktree, a change that is staged and no longer
  in the files, and a repository inside it. When another branch or worktree changes such a path, the answer is `unknown` and says what to
  do ([example](../pilot/EXAMPLES.md#what-git-hides-in-a-worktree)). Inside a directory that is ignored as a whole, also when it holds a
  repository or a worktree, only a file that is really there at the path counts. A hidden file of any of these kinds on a path that nothing else changes is not seen. Neither is
  a change of the executable bit alone where the repository sets `core.fileMode` to false, nor, in a sparse checkout, a file deleted behind
  its skip-worktree mark. Ignored files of two worktrees are not compared with each other.
- A worktree in the middle of a merge, a rebase, a cherry-pick, a revert or a bisect is never `independent-candidate`: it is `unknown`, or
  `conflicting` or `ordered` where the paths or the history already show it. Finish or abort the command and ask again. Agent Braid knows that state only by what the command leaves in `.git`.
- Uncommitted work in a worktree that is behind the base is never `independent-candidate`: it is `unknown`, or `conflicting` or `ordered` where the
  paths or the history already show it.
- Two branches that were cut from different commits of the base can be `unknown` although they share no path: when, since the first of the two,
  the base changed a path and put it back, or removed a directory. A branch that adds a file to a directory that the base removed is `unknown`
  too. Bring the branches up to date with the base and ask again.
- Two worktrees that have the same submodule checked out are never `independent-candidate`: they are `unknown`, or `conflicting` when both change one
  path. Changes that Git normalises away, such as line endings, are not seen.
- In a plan, paths are compared as they are written: `~/shop/src/a.py` or `src/a.py;` is not seen as `src/a.py`. Write each path plainly, from the root of
  the repository.
- The tool `analyze` needs full commit ids. For branch names and worktrees, use `analyze-work`.
- A worktree where nothing is written yet is `unknown`, like a branch with no commit of its own.
- A branch made on another branch of the same request is `ordered` after it. The answer does not say which of the two is first:
  `git merge-base --is-ancestor <one> <other>` does. Two branches that share a commit which the base does not have are `conflicting`,
  because the files of that commit count for both, or `unknown` when that leaves no path that both changed ([what to do](../pilot/EXAMPLES.md#what-git-hides-in-a-worktree)).
- A worktree with more than about 200,000 ignored files that lie outside any ignored directory is not answered (`output-limit`): commit the
  work and give the branch. The number of tracked files is no limit. Ignored files outside any ignored directory cost time: about 0.3 s
  more for 20,000 of them, for each working tree in the request.
- Claude often does not call the plugin unless you name it ([53 calls in 300 test requests](../../specs/091-invocation-gate/spec.md)).
- Two findings, pr-1049 and pr-1363, are open in laboratory code that the plugin's server does not use.
- The release is not signed and has no complete SBOM.

## Experimental, and off by default

System One (shadow and advice), Braid Harness and Braid Lightning. None is needed for the pilot, and no benefit is shown.
Local usage counts are off too.

## No automatic notices

No notice is sent because the checks for conflicts were never measured in a session, so this release leaves out the plugin that would send
them. Agent Braid answers when it is asked, and warns nobody by itself.

- **Not in this release.** The experimental companion plugin with hooks is not in the catalog of this release. The installer still
  lists an option for it: with this release that option adds no companion and ends with exit code 3. The `agent-braid` plugin has no hook and installs none. Its package has the commands `hook-check` and `notices`, which were made for
  the companion; nothing in this release calls `hook-check`, and `notices --status` answers `"mode": "warn"` by default, which here sends nothing.
- **Not measured.** The one preflight of the measurement ran on 2026-12-26 and was not confirmed: 1 session of 1. The first event of Claude Code
  listed a set of plugins that was not exactly the three of the test, so the session was ended after one second, before any message of the
  model. The receipt does not say what the difference was. By a rule that was fixed before the run, nothing was tried again. Seven other
  points of the receipt are not confirmed because the session was ended, not because they were seen to fail. That says nothing about the notices,
  in either direction, and there is **no detection figure and no rate of false notices**
  ([receipt](../../specs/094-companion-notices/evidence/preflight-20261226.json),
  [record](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent), entry B13).
- **The inbox stays empty.** The [activity viewer](VIEWER.md#pending-attention) has a panel for agents that wait for a person. No released hook
  sends to it, so an empty panel does not mean that no agent waits. The hooks for it have not run in a session either; they wait for a later alpha.

## Checked on the pilot build

One artifact, made on Linux by the build workflow from commit `10c36e9f` (run 52126119807). `treeSha256`:
`8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a`. A second build of the same commit (run 52126176058) has the same digest.
No check used a model session. A check that was not run is not a pass.

| Where | Passed | Failed | Not run |
|---|---|---|---|
| macOS arm64, with Claude Code 2.1.358 | 26 | 0 | 4 |
| Linux x86_64, on an `ubuntu-24.04` runner with Claude Code 2.1.358, without a login | 26 | 0 | 4 |

- **On both:** registration in one step, `plugin doctor`, analysis over stdio, the corpus of 157 cases with 0 false "independent" answers, eight
  parallel calls that all answered, the update from alpha.9, going back and the deletion, without a loss of data.
  Also the installation, the update, going back and the removal with the release installer and the command line of Claude Code. The marketplace was a
  local one, not GitHub. The check that a removal keeps the data removed alpha.9, because it ran after going back; the removal of this version was
  checked only together with a new installation, and by following the guide. After the publication the same changes were run on macOS with the public tags, with the
  removal of this version, and all data stayed ([record](../../specs/046-native-ai-plugins/release-acceptance-alpha10.md)).
- **Steps, time and size:** [six steps](../pilot/README.md#the-checks-of-the-pilot-build) to a first answer. The download is one shallow clone of about 109 MiB, and Claude Code
  keeps about 920 MiB on disk. Over the network, from the first command to the first answer of `analyze-work`, the slowest of three runs took 8.4 s on a Linux
  runner of GitHub and 14.0 s on one Mac. **That is not a person's time:** a script typed the commands and asked the installed server itself, without a session and
  without the model, and the package came from a candidate branch. With the published tag the slowest of three took 9.7 s on Linux and 23.5 s on the Mac. No time is promised.

## Not validated

- **Not observed in a session, on any system:** an analysis that the model asks for, eight parallel calls from Claude Code, a long call, and a
  call after the directory of the version was deleted.
- **Not run:** WSL. The installation from the tag was run by the script of the time measurement, not by a person. Codex and OpenCode were not run with this version. Managed settings were tried only on
  a Linux runner and without a session ([what was tried](../pilot/ADMIN_GUIDE.md#managed-settings)).
- **Security review** of the difference between alpha.9 and this source, installer included, made in eight passes by independent models that did not write the code, not
  by a person ([record](../development/plans/security-review-alpha10-20261227.md)). No critical and no high finding is open. What the passes found in the
  way Git is used, and a high one in the [installation without the plugin](INSTALL.md), was corrected before this build. **Two medium findings stay open, and both depend on the version of Git** ([versions](../pilot/ADMIN_GUIDE.md#git-versions)):
  older than 2.31, an analysis can start the file system monitor or a hook of the repository; older than 2.45, such as the Git of Ubuntu 24.04
  and Debian 12, `analyze` and `prepare` can start the program that its configuration names to fetch a missing object. They matter only for a `.git` that somebody else prepared: no clone brings one.
  Ten low findings and some notes stay open too. To know: file names of a repository reach the model as they are, and two variables of OpenTelemetry can
  [stop the server at its start](../pilot/ADMIN_GUIDE.md#variables-that-stop-the-server).
- **The tag is not signed.** The tag, not a signature, says which package you get, so whoever controls the repository on GitHub could change it. A review rated this medium. The
  [administrator guide](../pilot/ADMIN_GUIDE.md#verify-a-build) says how to compare what you installed with the package commit `d5d036186f9dd9d551e0acbdc0aaf701175769f8`.
- `independent_validation`: `pending`. No external person has reproduced or audited this release, and no human observation was made.
- This release does not declare the exit from research alpha.
