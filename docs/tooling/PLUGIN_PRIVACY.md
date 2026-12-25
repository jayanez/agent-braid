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
needed evidence: `plugin delete-data` (unreleased) lists every directory, asks once
and deletes only what it listed ([what it deletes and what it keeps](NATIVE_PLUGINS.md#delete-all-local-data)). No deletion request to a remote Agent Braid service is needed.
Each successful `analyze-work` call also keeps a local copy of its report in that
workspace's private result root, for the read-only activity viewer
([SPEC-061](../../specs/061-activity-viewer/spec.md)). Copies are never uploaded and are removed
after 30 days, or oldest first beyond 64 MiB or 1,500 copies.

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
replace refs are ignored, no missing object is fetched and the index is not
rewritten. No hook, file-system monitor, external diff or text conversion program
runs. The repository's own configuration is still read and trusted. A working
tree whose repository configuration defines a clean or process filter is refused
with that reason; commits of the same repository can still be analyzed. A working
tree is read without entering its submodules, so nothing a submodule configures
runs: a submodule checked out at another commit counts as a change of its path,
and uncommitted changes inside a submodule are not observed. A repository that
Git accepts only through a user-level `safe.directory` entry is refused.

One value is taken from user configuration: the location of the user's ignore
file (`core.excludesFile`, or Git's default location), read once with
`git config --global` outside the analysis environment. It is applied to the
untracked files of a working tree as Git applies it, so a file ignored only
there is not reported as a change. An ignore file named in a file that the
user configuration includes unconditionally (`include.path`) is found too.
Conditional includes (`includeIf`) are evaluated outside the analysed
repository, where their conditions normally do not match: an ignore file named
only in a conditionally included file is not applied, and a file ignored only
there is reported as a change. Nothing else is read from user configuration. A
filter or line-ending setting defined only there, such as a standard Git LFS
installation or a user-level `core.autocrlf`, is therefore not applied, and a
working-tree file it would normalize can count as changed.

A report with a working-tree source carries two limit sentences. The submodule
sentence is in every such report. The user-configuration sentence is added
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
`agent-braid-merge-*` and `agent-braid-analysis-*`. `plugin delete-data` does not list
them; delete them by hand. The check applies no `.gitattributes`, merge driver or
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
