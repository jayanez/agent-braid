<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Agent Braid plugin privacy and support

Agent Braid's native plugin runs a local stdio MCP process. It has no hosted
Agent Braid service, analytics, advertising, account or credential collection.
Optional local technical telemetry ([TELEMETRY.md](TELEMETRY.md)) is off by
default, records only daily numeric aggregates on this machine after explicit
consent and is never sent anywhere automatically. Optional System One shadow mode
([SYSTEM_ONE_SHADOW.md](SYSTEM_ONE_SHADOW.md)) is also off by default and needs its
own explicit consent; telemetry consent never implies it. It records only
structural features and salted pseudonyms in a private local store, never names,
paths, prompts or content, and uploads nothing. The plugin does not install or invoke a model provider. Its host's
privacy policy and permissions continue to govern data the host supplies to a
model or other tools.

The user explicitly selects repository roots. Discovery inspects Git metadata
only in the current repository, registered repositories and project folders the
user selects, with depth and entry bounds and no traversal through symlinks.
Selection is not an execution grant. Analysis inputs and local evidence may
contain sensitive paths or content; review host tool inputs and exports before
sharing them.

Workspace configuration and results reside in private user storage, separate
from installed plugin files and repositories. `AGENT_BRAID_HOME` can select an
alternative private location, as an absolute path. Registration is previewed before application.
Unregistering a workspace and uninstalling the plugin retain its results. Users
can inspect and remove their own retained application data after preserving any
needed evidence: `plugin delete-data` (from `0.1.0-alpha.10`) lists every directory, asks once
and deletes only what it listed ([what it deletes and what it keeps](NATIVE_PLUGINS.md#delete-all-local-data)). No deletion request to a remote Agent Braid service is needed.
Each successful `analyze-work` call also keeps a local copy of its report in that
workspace's private result root, for the read-only activity viewer
([SPEC-061](../../specs/061-activity-viewer/spec.md)). Copies are never uploaded and are removed
after 30 days, or oldest first beyond 64 MiB or 1,500 copies.

After `0.1.0-alpha.10`, what the hooks, the inbox sender and `view open` give to that viewer goes through a socket file in a directory that only
this user can use, and not through a network port. With the viewer stopped they send nothing. Hooks that `0.1.0-alpha.10` or earlier printed still
use the port, where a program of another user of the computer can listen when the viewer is stopped: it then gets the whole event of the host and the ingest token.
[Print them again](COMPATIBILITY.md#migration-notes). The page of the viewer uses the port, and accepts only answers of the viewer that opened it.

The packaged skill `telemetry-audit` (`agent-braid telemetry audit-logs`) reads logs that
the host wrote, not the plugin: the MCP logs of Claude Code about this plugin, for every
project of the user (`mcp-logs-plugin-agent-braid-agent-braid/*.jsonl` under
`~/Library/Caches/claude-cli-nodejs` or `~/.cache/claude-cli-nodejs`). It keeps only the
kind of event, the day, a salted hash of the session and fixed classes, compares them with
the local telemetry store and counts the files of the local store of harness spans. It
writes nothing and uploads nothing itself, but its answer goes to the model of the host,
and so to its provider. The setup skill tells the model to run it before each wave of
delegated work ([details](TELEMETRY.md#audit-host-logs-against-the-store)).

Git analysis (`analyze-work` with kind `git`, and `agent-braid analyze-git`) runs
local Git commands in the selected repository. They get an environment built from
an allowlist: inherited `GIT_*` variables are dropped, system and user Git
configuration and the user attributes file are not read, pathspecs are literal,
replace refs are ignored and no missing object is fetched. `analyze-work` and
`analyze-git` write nothing in the repository: `git diff` would write the index of a
working tree again when only the dates of a file changed, so every command of an
analysis reads a private copy of that index, and writes any object that Git makes
meanwhile beside it, in a temporary directory, which is deleted afterwards.
The date of a shared index or of an object file can change. With Git 2.31 or later
([why](../pilot/ADMIN_GUIDE.md#git-versions)), no hook, file-system monitor, external diff, text conversion program
or signature checker runs. The repository's own configuration is still read, so
this does not rest on the environment alone: the analysis, the merge as text and
the hook check build every Git command in one place
(`agent_braid/git_analysis_env.py`), which accepts a fixed list of commands. None
of them shows a commit or a tag, a file is read by its object id, and every diff
is asked for without an external diff, without text conversion and with a
submodule as the two commit ids of its entry, so Git starts no second command
inside a submodule. Up to `0.1.0-alpha.9`, and in the source before this change,
one command (`git show`) could run a text conversion program or a signature
checker that the repository's own configuration names, and a diff could run the
external diff of a checked-out submodule; a plain clone does not carry such a
configuration, a repository received as an archive or on a shared directory can.
A tree entry that names a commit, a tag or a tree as a file counts as a binary
change, so its pairs are `unknown`. The commands
`agent-braid check-ownership`, `report-recovery`, `expand-ownership` and
`audit-isolation`, which no tool or skill calls, read Git in the same way after
`0.1.0-alpha.10`: the same environment, the same refusal of an old Git and of a
working tree whose repository configuration defines a filter or a hook, and a
private copy of the index. Up to that version they ran under your own Git
configuration, and could start a filter, a file system monitor or a hook of the
repository. `report-recovery` answers `unknown` (`unobservable`) for a working
tree that has files in a submodule, because it does not look for uncommitted work
there, and for one whose index marks a file assume-unchanged or skip-worktree,
because Git does not look at that file. You can set that mark, and Git sets it
itself in a repository with `core.ignoreStat`. `check-ownership` refuses a working
tree with such a file, and its receipt lists a submodule with files as `unknown`.
What a sparse checkout left out does not count as marked. As in an analysis, they
do not list a change of the executable bit alone under `core.fileMode=false`, an
ignored file, or a change that Git takes away on commit, such as line endings. They
accept a repository or a working tree only where its Git data is its own and no other
user of the computer can change the place, as described below. In a
partial clone that does not have the objects of the comparison, `check-ownership` is refused (`ERR-UNOBSERVABLE-SOURCE`) and `report-recovery`
answers `unknown` (`unobservable`). Fetch them first, for example with
`git diff --numstat <base> <revision>`, and run the command again. A working
tree whose repository configuration defines a clean or process filter is refused
with that reason; commits of the same repository can still be analyzed. A working
tree is read without entering its submodules, so nothing a submodule configures
runs: a submodule checked out at another commit counts as a change of its path,
and uncommitted changes inside a submodule are not observed; a pair is `unknown`
when the other source changes that submodule or holds files in it too. No setting
that hides a submodule (`ignore` in `.gitmodules` or in the configuration) hides a
change of it, in a branch, a working tree or the base. To compare that
commit Git reads the `HEAD` of the Git directory that the `.git` of the submodule
names, wherever it is; the answer says only that the path changed. A repository that
Git accepts only through a user-level `safe.directory` entry is refused.

A registered directory is analysed only when its Git data is its own. A `.git`
file can name any Git directory on the machine, and Git follows it; a directory
that somebody else prepared could so make an analysis answer with the commit ids
and file names of another repository of the user. Registration, each analysis and
each hook check therefore read the links from the file system
(`agent_braid/git_place.py`), and accept a `.git` directory of the root itself,
a linked worktree that its repository lists (both links are there), and a Git
directory whose own configuration names the root (`core.worktree`, which Git
writes for a submodule). In each of them the Git directory must borrow nothing:
no `objects/info/alternates` file, no symbolic link at or below its refs, its
objects and its logs or in the place of a file such as `HEAD` or the index, also in
its worktree entries, no
`extensions.refStorage` with a location in its configuration, and no path in
`reftable/tables.list`. Anything else is refused with its reason. An analysis and a hook
check start no Git before this check. Registration, each
analysis and each hook check then ask Git
which working tree and which Git directory it uses there, and refuse if they are
not the same ones, for example because `core.worktree` names another directory.
`plugin setup` and `plugin register` ask Git for the top level of the directory
before the check (`plugin register` first looks at the way to it when that has a link or `..`); both apply the rule before the worktrees are listed and before
anything is registered. What each
command does with each kind is in
[the plugin guide](NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is).

After `0.1.0-alpha.10` the same check also asks whether another user of the
computer can change the place (`agent_braid/private_place.py`). It runs before an
analysis of a repository, a registration, `execute`, `recover`, `status`, `verify`,
`agent-braid analyze-git`, `plan-git`, `prototype-git`, `check-ownership`,
`report-recovery`, `expand-ownership` and `audit-isolation`, a hook check and in
`plugin doctor`. For the directories that `agent-braid tooling` and `plugin discover` get,
only the way is looked at, and only when the path has a link or `..`; for a relative
path that is the way by which the shell came together with the path. It reads:

- the owner, the group, the mode and the access list of each directory and link on
  the way from the root of the file system to the checkout and to its Git data, of
  the `.git` entry, of what is at the top of the Git directory and of each of its
  worktree entries, of what is below `refs`, `reftable` and `logs`, and of the
  directories below `objects`; on macOS also whether the volume ignores ownership;
- where a group or an access list lets somebody write or enter: the accounts of the
  computer with their numbers and groups, and the members of that group, from the
  system. On a computer that belongs to a directory service the system may ask that
  service; Agent Braid opens no connection for it;
- for a command that gets a relative path: the variable `PWD`, where the shell keeps
  the way to the current directory.

Below a directory that no other user can enter, owner and mode do not count, and no
access list, account or group is read. No file is opened for this question. The own
data directories of Agent Braid are looked at in the same way when it uses them.

The accounts and groups stay in the memory of the process until it ends; none of
them, no owner and no mode is written, counted in telemetry or put in an answer. An answer says that another user can change the
checkout, without a name or a path. `plugin doctor`, `plugin setup`,
`plugin register`, `analyze-git`, `plan-git` and `prototype-git` name the directory and the command that closes
it, and where a skill runs one of them the host's model reads that text. What it does
not look at: the files below `objects`, what is in another directory of the Git
directory (`info`, `hooks`, `modules`), what is in the checkout below its top
directory, and what [`SECURITY.md`](../../SECURITY.md#what-the-git-analysis-still-trusts)
lists beside these. On Windows it checks nothing.

One value is taken from user configuration: the location of the user's ignore
file (`core.excludesFile`, or Git's default location), read once with
`git config --global` outside the analysis environment. It is applied to the
untracked files of a working tree as Git applies it, so a file ignored only
there is not reported as a change; when another source of the request changes
its path, the pair is `unknown`. An ignore file named in a file that the
user configuration includes unconditionally (`include.path`) is found too.
Conditional includes (`includeIf`) are evaluated outside the analysed
repository, where their conditions normally do not match: an ignore file named
only in a conditionally included file is not applied, and a file ignored only
there is reported as a change. Nothing else is read from user configuration. A
filter or line-ending setting defined only there, such as a standard Git LFS
installation or a user-level `core.autocrlf`, is therefore not applied, and a
working-tree file it would normalize can count as changed.

A report with a working-tree source carries three limit sentences. The one about
submodules and the one about what Git does not compare are in every such report. The user-configuration sentence is added
only for the default environment: a caller that passes its own environment
(replay and the runtime) gets no user ignore file, and its report does not
carry that sentence, which says nothing of an environment the caller built.

The textual merge check runs in every `analyze-work` call with kind `git`; in the
command `analyze-git` it is optional (`--textual-merge`, and the base check of
`--allow-moved-base`). It runs Git `merge-tree` in a temporary bare
repository that only reads the selected repository's objects. It writes no
object, ref or file to the selected repository and deletes the temporary
repository, with the merged file content in it, afterwards. An analysis that is killed
leaves its directories in the system temporary directory, maybe with repository content:
`agent-braid-merge-*`, `agent-braid-analysis-*`, `agent-braid-index-*` (a copy of the
index, with the names of all files) and the empty `agent-braid-config-*`. After `0.1.0-alpha.10`,
`plugin delete-data` lists them. When it deletes the default home, those that are older than 10 minutes, in no
repository registered there and with only files of this user go too; any other is listed and stays
([conditions](NATIVE_PLUGINS.md#delete-all-local-data)). In `0.1.0-alpha.10` it does not
list them: delete them by hand. The check applies no `.gitattributes`, merge driver or
repository merge setting, so its result can differ from a merge in the
repository; a clean result is not evidence that two changes are independent,
and an unavailable result (old Git, a time limit, an unexpected exit) is never
reported as clean. A moved base is accepted for analysis only. Behind a moved
base, a source whose merge with the base tip is not available is never an
independent candidate; a working tree is such a source, because only commits
can be merged this way.

Replace refs are ignored when Git reads objects, with or without the option. With
`--allow-moved-base`, and always in `analyze-work`, their presence still counts:
a repository that has any replace ref (`refs/replace/`), or a grafts file, has the
history of every source reported as incomplete, whichever object the ref replaces. No pair of
that analysis is then an independent candidate, and no merge base is recorded.
Without the option a replace ref changes nothing in the result.

An optional, Claude-only `braid-gate` workflow is specified but unreleased
([recipe](CLAUDE_WORKFLOWS.md)); Codex ignores it and the product skills and setup
skill are unchanged. If present, its agents read the committed file contents and
diffs of the pinned commits in a registered repository: the Git `merge-tree`
baseline reads the committed trees and blobs, and the plugin's analyzer
(`analyze-work`) reads file effects. They also read the workspace registry rows,
so the registered local source and result paths appear in agent prompts and
results. The gate itself uploads nothing and is designed to contact no network
service, write no source state (its only write is a temporary scratch directory)
and issue no grant; that is intended behavior and depends on the host permission
allowlist, which is unverified on any host. The agents run on the host's model
provider, which therefore receives those prompts and tool results under the
host's own terms. Review the resulting envelope before sharing it.

OpenCode (from `0.1.0-alpha.7`) may attach a session identifier to MCP requests
(the request `_meta` field; the host documents this and it was not observed, and
`ai.opencode/sessionID` is only the key used in the regression test). Agent Braid
never reads it: in the tested paths it is not stored, exported, counted in telemetry
or System One episodes, or used for authorization, and the plugin code does not log it. Tool results and evidence are byte-identical
with and without it, and the telemetry and System One stores gain the same cells and
fields (checked by tests). The OpenCode plugin entry
itself writes no files, makes no network call and subscribes to no events. The host's
own session and history storage remain governed by OpenCode.

Runtime execution remains explicitly opt-in and requires existing operator grants;
the plugin neither creates grants nor widens filesystem trust. Reconnection is
required after workspace configuration changes. MCP resources have workspace
ownership boundaries. These controls do not change the host's own permissions.

Support and reproducible bug reports: https://github.com/jayanez/agent-braid/issues
Do not post private repository contents, grants, credentials or complete local
evidence in public issues. Provide host version, platform, candidate/source digest,
sanitized doctor output and the smallest non-sensitive reproduction instead.
Security reports should avoid publishing an exploitable issue or sensitive data;
use any private reporting route enabled on the repository, or contact the owner
through their verified GitHub profile to establish a private channel.

Software is AGPL-3.0-only; documentation/skills have their recorded licenses and
third-party runtime components retain their own licenses. See the distributed
LICENSE, NOTICE, LICENSES and provenance/dependency inventory. These are research
alpha components with the warranty terms in those licenses. No commercial SLA,
official host endorsement or scientific acceptance is offered.
