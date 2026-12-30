<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Native AI plugins (SPEC-046)

The native plugin is installed once **per user, per local host** and reused across
repositories. Supported package targets are macOS arm64 and Linux x86_64 (glibc 2.28 or newer; no musl compatibility claim). Codex,
Claude Code or OpenCode (from `0.1.0-alpha.7`, see
[OpenCode](#opencode-from-010-alpha7)) and Git must already be installed. The package includes CPython
3.12.15 and hash-locked dependencies; Python, pip, uv, Node and Docker are not
consumer prerequisites. The Python installation remains available below.

**Quick path.** Install with the commands under [Install for your user](#install-for-your-user)
(or the OpenCode steps in [OpenCode](#opencode-from-010-alpha7)), then register
repositories with [setup](#setup-and-repository-suggestions). Everything else on this
page is reference:

| Need | Section |
|---|---|
| Which version is published, its tag and rollback target | [Published experimental marketplace](#published-experimental-marketplace) |
| Install, update and per-host notes | [Install for your user](#install-for-your-user), [OpenCode](#opencode-from-010-alpha7) |
| The commands to update, pin, go back and uninstall | [Update, pin, roll back, uninstall](#update-pin-roll-back-uninstall) |
| Register one repository and its worktrees in one step | [One step for one repository](#one-step-for-one-repository) |
| Register repositories, previews and digests, registry changes | [Setup and repository suggestions](#setup-and-repository-suggestions) |
| What `plugin-status` and `doctor` report, and the two statuses that stop every call | [Reading the status](#reading-the-status) |
| Delete all local data | [Delete all local data](#delete-all-local-data) |
| Unreleased Claude-only gate workflow | [Optional Claude-only gate workflow](#optional-claude-only-gate-workflow-unreleased) |
| Telemetry consent and per-version update/rollback notes (alpha.3 to alpha.8) | [Local telemetry consent](#local-telemetry-consent), [Version update and rollback notes](#version-update-and-rollback-notes) |
| `analyze-work` request kinds and the alpha.8 release notes | [`analyze-work` request kinds](#analyze-work-request-kinds-spec-069) |
| Where data lives, updating and removal | [Storage, updates and removal](#storage-updates-and-removal) |
| Maintainer build of a local distribution | [Build a local distribution](#build-a-local-distribution-maintainers) |
| Check that a release comes from the build workflow | [Check a release before you install it](#check-a-release-before-you-install-it) |
| Cut and publish a release (maintainers) | [RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md) |
| Alpha.9 release notes | [RELEASE_NOTES_ALPHA9.md](RELEASE_NOTES_ALPHA9.md) |
| Alpha.10 release notes | [RELEASE_NOTES_ALPHA10.md](RELEASE_NOTES_ALPHA10.md) |
| Compatibility statement (draft) | [COMPATIBILITY.md](COMPATIBILITY.md) |

## Published experimental marketplace

**The latest release is `0.1.0-alpha.10`,** published on 2026-12-27 as a pre-release for a pilot with Claude Code. It is installed only by its
tag, `agent-braid--v0.1.0-alpha.10`: see the [pilot guide](../pilot/GUIDE.md), the [release notes](RELEASE_NOTES_ALPHA10.md) and the
[alpha.10 record](../../specs/046-native-ai-plugins/release-acceptance-alpha10.md). It was not qualified on Codex or OpenCode. The default
installation did not move and still gives alpha.9, which is withdrawn for new installations.

**The rollback target of the latest release is `0.1.0-alpha.9`,** tag `agent-braid--v0.1.0-alpha.9`, and no other version. It is the version
before it, and going back to it and forward again was run with the public tags, without loss of data, on Claude Code only. It is withdrawn
because of its [defects](RELEASE_NOTES_ALPHA10.md), and going back brings them back. The [steps](#update-pin-roll-back-uninstall) are below.

The own GitHub marketplace is published on `plugin-dist`, with version
`0.1.0-alpha.9` pinned by tag `agent-braid--v0.1.0-alpha.9` (published 2026-11-16 as a
pre-release); it adds System One DP-1 rule advice behind an owner go, the merge-outcome
join with automatic rollback to `shadow`, and a reproducible build (see the
[release notes](RELEASE_NOTES_ALPHA9.md) and the
[alpha.9 record](../../specs/066-system-one-shadow/release-acceptance-alpha9.md)).
Installing it does not turn on advice: `advise` stays `shadow` (reason `no-owner-go`)
until the owner records a go. The version before it, and its own rollback target, was `0.1.0-alpha.8`, pinned by tag
`agent-braid--v0.1.0-alpha.8` ([record](../../specs/069-aim-request-authoring/release-acceptance-alpha8.md)),
which refuses a registry that records `advise` consent: apply
`plugin setup --system-one shadow` first. To update an installed alpha.8 in Claude Code, run
`claude plugin marketplace update agent-braid`, then
`claude plugin update agent-braid@agent-braid --scope user`, and restart the host.
Earlier, `0.1.0-alpha.7` is pinned by tag `agent-braid--v0.1.0-alpha.7`; it adds the OpenCode
native plugin (see the [OpenCode](#opencode-from-010-alpha7) section, the
[alpha.7 release record](../../specs/068-opencode-native-integration/release-acceptance-alpha7.md)
and the [readiness record](../../specs/068-opencode-native-integration/release-readiness-alpha7.md));
its Claude Code and Codex host installs have not been observed.
The previous `0.1.0-alpha.6` is pinned by tag `agent-braid--v0.1.0-alpha.6` at
`78cc45a3f1c5dbc7b43e0ce5024fc5d1c5da053e` and was the rollback target of alpha.7; it adds registry
quarantine, the `telemetry-audit` skill and `pluginVersion` in `plugin-status` (see the
[alpha.6 record](../../specs/046-native-ai-plugins/release-acceptance-alpha6.md)).
The Python package version (in `agent_braid/__init__.py`) is a separate line from the plugin version
(see the version update notes under local telemetry consent).
The earlier `0.1.0-alpha.5` is pinned by tag `agent-braid--v0.1.0-alpha.5` at
`07e5973fe819591854e6df8bca169b5ec82eae05`; it adds opt-in
System One shadow mode (see the
[alpha.5 record](../../specs/046-native-ai-plugins/release-acceptance-alpha5.md)).
The earlier `0.1.0-alpha.4` is pinned by tag `agent-braid--v0.1.0-alpha.4` at
`ac2c49825c963bf7daf3fd0851f28d9651580efa`. For alpha.4, native macOS arm64
observations cover the isolated alpha.3 → alpha.4 update and a public Git-tag install
with Claude Code 2.1.292, and a Codex CLI 0.164.0 install, remove and reinstall;
a Linux container and interactive skill use were not observed. The
[alpha.4 acceptance record](../../specs/046-native-ai-plugins/release-acceptance-alpha4.md)
states these limits. The
[alpha.3 record](../../specs/046-native-ai-plugins/release-acceptance-alpha3.md)
(tag `agent-braid--v0.1.0-alpha.3`, `8ed7838a`) documents the previous release. The earlier
[alpha.2 record](../../specs/046-native-ai-plugins/release-acceptance.md)
distinguishes interactive observations, emulated Linux controls and public remote
installation from official directory approvals and human acceptance.

## Install for your user

```sh
codex plugin marketplace add https://github.com/jayanez/agent-braid.git --ref plugin-dist
codex plugin add agent-braid@agent-braid
```

Or, for Claude Code:

```sh
claude plugin install agent-braid \
  --marketplace 'https://github.com/jayanez/agent-braid.git#plugin-dist' --scope user
```

**Size.** With Claude Code the download is about 109 MiB, and about 920 MiB stay on disk: the plugin with a runtime for each platform,
and the host's copy of the marketplace. Measured on `0.1.0-alpha.10`; other hosts were not measured.

The host's plugin interface offers the equivalent marketplace and installation
operations. Skills are discovered from the installed plugin; no copying to global
skills folders or `npx skills add` is needed. Five product skills come from the
existing canonical bundle; `setup` owns onboarding and `telemetry-audit` the read-only
host-log versus local-telemetry audit (from `0.1.0-alpha.6`; alpha.5
has six skills), both independently of that bundle. An experimental skill, `harness`,
the read-only harness laboratory inspector of SPEC-080, is in no published release and
not in the default build: `scripts/build_native_plugin.py --include-harness` adds it to a
local build. It ships only after its held-out validity check passes in all three hosts
(SPEC-080 REQ-008, REQ-010).

Plugin skills are unprefixed. In Claude Code invoke `/agent-braid:analyze`,
`/agent-braid:plan`, `/agent-braid:evidence`, `/agent-braid:execute`,
`/agent-braid:recover`, `/agent-braid:setup` or `/agent-braid:telemetry-audit`; in Codex select the skill from the Agent Braid
plugin (`$` or `/skills`); its qualified name is expected to be
`agent-braid:analyze` and has not yet been observed in a native Codex session. The legacy global install keeps `agent-braid-*`.
Skills and docs reference tools by bare MCP name (for example `analyze-work`):
Claude Code keeps the hyphens in its host tool ids and Codex rewrites them to
underscores. Codex does not display MCP prompts and the plugin publishes none.

Key collision: if the portable server is registered under the key `agent-braid` next to
the native plugin, Claude Code's slash menu shows its prompt `/agent-braid:analyze (MCP)` and
the plugin skill `/agent-braid:analyze` with the same slash text. They remain two distinct
entries, told apart by the `(MCP)` suffix, the `*` marker and the description, with no
conflict warning and nothing breaks. Under a distinct key such as `portable-braid` the
prompts appear as `/portable-braid:analyze (MCP)` and the texts differ, so prefer a distinct
key (owner captures, see the SPEC-060
[interactive result](../../specs/060-portable-prompt-names/evidence/interactive-slash-result.md)).
Codex lists no MCP prompts, so this affects Claude Code only.

The plugin is unchanged by the portable prompt rename (SPEC-060, ADR 0031): no plugin
release is planned for it, and it still publishes no prompts or aliases.

The optional shell entrypoint delegates to these native commands:

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh \
  -o agent-braid-install.sh
sh agent-braid-install.sh --host all --dry-run
sh agent-braid-install.sh --host all
```

For a direct pipe, choose the host explicitly (the pipe cannot answer a prompt):

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh \
  | sh -s -- --host codex
```

Use `--host claude`, `--host opencode` or `--host all` (every supported host found
on `PATH`: Codex, Claude Code and OpenCode; absent hosts are skipped with a notice
and none found is refused) as appropriate. `--host opencode` refuses when
`opencode` is absent. `--host both` remains a deprecated alias for `codex` +
`claude` only and never touches OpenCode. A reviewed source commit can
replace `develop` in the download URL; `--ref TAG` pins the distribution ref.
`--marketplace /absolute/local/catalog` supports an unpublished local candidate.
For OpenCode that catalog must be a Git repository. The installer needs curl only for fetching this script and never downloads a
Python environment, uses sudo, starts a provider session or modifies repository
configuration. Every selected host is preflighted before the first mutation.

The installer stops with exit code 2, before any change, when:

- the platform is not macOS on Apple silicon (arm64) or Linux x86_64 with glibc 2.28 or
  later. It names the platform it found and points to the [Python fallback](INSTALL.md).
  On WSL it installs the Linux package and says that WSL has not been observed;
- Claude Code is selected and is older than 2.1.292, the oldest version on which an
  installation of this plugin was observed, or its version cannot be read;
- after `0.1.0-alpha.10`: Codex is older than 0.164.0 or OpenCode is older than 2.1.4, the oldest versions on which an
  installation was observed, or the version cannot be read;
- after `0.1.0-alpha.10`: Codex or OpenCode is selected and the package, or the OpenCode configuration, does not pass the
  checks of [the next section](#what-the-installer-does-on-codex-and-opencode).

For Claude Code, a rerun also updates: when the `agent-braid` marketplace is already there,
the installer runs `claude plugin marketplace update agent-braid` and
`claude plugin update agent-braid@agent-braid --scope user`, then prints the installed
version. With `--ref agent-braid--v<version>` it ends with exit code 2 if the host reports
another version, or if it cannot read the version that the host has at user scope. Any other
`--ref`, and no `--ref`, is not compared: read the version that it prints.
Claude Code does not change the source of a marketplace it already has. To move between
`plugin-dist` and a tag, or between two tags, remove it first and rerun the installer:

```sh
claude plugin marketplace remove agent-braid
sh agent-braid-install.sh --host claude --ref agent-braid--v<version>
```

The removal also uninstalls the plugin and deletes the options that Claude Code saved for
it. Registered workspaces, results and consents are stored outside the plugin and stay.
The installer allows each marketplace clone ten minutes; set
`CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS` to change that.

Host commands run non-interactively, also from a terminal: they read no answer from you.
If a host has to ask something, run its native command from this page yourself.

If a native manager fails after an earlier operation succeeds, inspect its
output and rerun the same selection; native managers own idempotency.

### What the installer does on Codex and OpenCode

After `0.1.0-alpha.10`, `--host codex` and `--host opencode` install and update in the same way. The commands come from the public
source of [Codex 0.177.4](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/cli/src/marketplace_cmd.rs) and
[OpenCode 2.1.4](https://github.com/anomalyco/opencode/tree/v2.1.4/packages/cli/src/commands/handlers/plugin).

**What was run with the real hosts:** this installer with Codex 0.180.0 and OpenCode 2.6.7, on macOS on 2026-12-29, without a session
and with a local repository in the place of the public address. It installed a tag and `plugin-dist`, updated along `plugin-dist` with
a rerun, to a test package made from `0.1.0-alpha.10`, and changed from `0.1.0-alpha.9` to `0.1.0-alpha.10` and back with the steps of the
[table below](#update-pin-roll-back-uninstall). **Tested only with programs that stand in for the hosts:** the refusals, a run that is
interrupted, and `--uninstall`. Not run: Linux, and the public address.

1. **Before a host changes,** it downloads the package with Git into a private directory below `~/.cache/agent-braid` and
   compares names, bytes and executable bits with `package-inventory.json`. A release tag must be the version in the package.
   The directory is removed at the end. The host then downloads the package again, so the download is twice as large. This
   finds a damaged package; it does not prove who published it.
2. **It runs the commands of the host.** Codex: `plugin marketplace add`, on a rerun also
   [`plugin marketplace upgrade`](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core-plugins/src/marketplace_upgrade.rs),
   then `plugin add`. OpenCode: `plugin add`, and `plugin update` only when
   [its cache](https://github.com/anomalyco/opencode/blob/v2.1.4/packages/util/src/npm.ts) has another package. `plugin update`
   can start the background service of OpenCode; no model session starts. Until that service has loaded its plugins, OpenCode 2.6.7
   answers that the source is not configured; the installer then asks again, for about a minute.
   Codex 0.177.4 stops each Git command of `plugin marketplace upgrade` after 30 seconds, and has no setting for it; read in the
   source, not measured. `plugin marketplace add` has no such limit. When the upgrade fails, the installer prints the way around:
   `codex plugin marketplace remove agent-braid` and the line to run again. The installed plugin stays in the cache of Codex until
   the new one replaces it.
3. **It compares what the host installed** with the verified package, and only then prints the version. Any difference ends with
   exit code 2. `opencode plugin update` keeps its cached copy while the Git revision is the same, even when a file in it was
   added or changed; the installer then prints the command that deletes the copy.

**Another source is refused** with exit code 2, the command that removes it and the line to run again. A tag and `plugin-dist` are
two sources. On Codex the host decides. On OpenCode the installer reads the user and system configuration, the file in
`OPENCODE_CONFIG` and the text in `OPENCODE_CONFIG_CONTENT` before it changes a host, and refuses every other source of the plugin,
an MCP server named `agent-braid` and copied `agent-braid-*` skills: with two of them, one hides the other. It also refuses a copy
or a link of the package in the directories `plugin` and `plugins` of the user and system configuration, which
[OpenCode loads without an entry](https://github.com/anomalyco/opencode/blob/v2.1.4/packages/core/src/plugin/source-directory.ts).
It does not look at project files or at the directories in `skills.paths`. For the project files and for the `skills.paths` of the
user and project configuration run [`plugin doctor --host opencode`](#the-same-server-or-skills-twice). The doctor does not read
`OPENCODE_CONFIG`, `OPENCODE_CONFIG_CONTENT`, `OPENCODE_CONFIG_DIR` or the system configuration, so nothing checks the `skills.paths`
that those name. Neither of the two reads the `plugin` and `plugins` directories of a project, the managed preferences of macOS
(`ai.opencode.managed.plist`), a configuration that OpenCode loads from a server, or a value written as `{env:NAME}` or
`{file:PATH}`. The variables are those of the terminal that runs the installer.

**If a run is interrupted,** run it again. The old installation stays until the host has the new one.

`--uninstall --host codex`, `claude`, `opencode` or `all` removes the plugin and its marketplace with the commands of the
[table below](#update-pin-roll-back-uninstall); for OpenCode it finds the exact source. What it cannot remove, it names, with exit
code 2; so it does when a host fails to list what it has. A command that fails does not stop the removal from the other hosts. Workspaces, results and consents stay, and installing never gives a consent.

### Update, pin, roll back, uninstall

`<version>` is a published version, such as `0.1.0-alpha.10`; `agent-braid-install.sh` is the file that you downloaded in
[Install for your user](#install-for-your-user). Restart the host
or reconnect MCP afterwards.

| | Claude Code | Codex (not qualified for the pilot) | OpenCode (not qualified for the pilot) |
|---|---|---|---|
| **Update** from the same source | `claude plugin marketplace update agent-braid && claude plugin update agent-braid@agent-braid --scope user` | rerun `sh agent-braid-install.sh --host codex`, or `codex plugin marketplace upgrade agent-braid`. If the upgrade times out after 30 seconds, as **Pin**, with the same source | rerun `sh agent-braid-install.sh --host opencode`, which compares the result ([the command of the host can do nothing](#opencode-from-010-alpha7)); a source pinned to a tag reports no update |
| **Pin** one version, or change to another one | `claude plugin marketplace remove agent-braid`, then `sh agent-braid-install.sh --host claude --ref agent-braid--v<version>` | `codex plugin marketplace remove agent-braid`, then `sh agent-braid-install.sh --host codex --ref agent-braid--v<version>`; check the version with `codex plugin list` | [remove it](#opencode-from-010-alpha7), then `sh agent-braid-install.sh --host opencode --ref agent-braid--v<version>` |
| **Roll back** | as **Pin**, with the earlier version | as **Pin**, with the earlier version | as **Pin**, with the earlier version (`0.1.0-alpha.7` or later) |
| **Uninstall** | `claude plugin uninstall agent-braid@agent-braid --scope user && claude plugin marketplace remove agent-braid` | `codex plugin remove agent-braid@agent-braid && codex plugin marketplace remove agent-braid` | `opencode plugin remove '<the exact source in its configuration>'` |

- On which Codex and OpenCode these steps were run is in [the section above](#what-the-installer-does-on-codex-and-opencode).
- On Codex the removal of the marketplace alone does not uninstall the plugin: `codex mcp list` still shows its server, until the
  installer puts the other version there.
- **Codex follows `plugin-dist` by itself; a tag stops that.** Read in the public source of Codex at the tag `rust-v0.180.0`, not observed.
  Each time its app server starts, also the one inside `codex exec`, Codex
  [upgrades every Git marketplace in the background](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core-plugins/src/manager.rs#L3308-L3351):
  it [asks Git for the commit of the configured `ref`](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core-plugins/src/marketplace_upgrade/git.rs#L10-L48)
  and, when that is not the installed one, clones it and
  [installs the plugin from it again](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core-plugins/src/manager.rs#L3452-L3463).
  So with `plugin-dist` a new release arrives without a command. With a release tag the version stays, because the tag stays. But the
  tags of Agent Braid are annotated: Git then answers with the number of the tag, Codex
  [compares it with the commit that it installed](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core-plugins/src/marketplace_upgrade.rs#L263-L277),
  and the two never agree. By that code each start fetches and installs the same version again.
- None of these commands changes your registry, results and consents. To delete them too, run [`plugin delete-data`](#delete-all-local-data)
  **before** you uninstall.
- An earlier version has the defects that a later one corrected, and can refuse a consent that it does not know: read the
  [notes of that version](#version-update-and-rollback-notes) first. `0.1.0-alpha.9` is withdrawn for new installations.

### Notices companion (experimental, unreleased)

`agent-braid-notify` is a second plugin, for Claude Code only. Its hooks are to tell the model about a textual conflict,
together with the result of `git merge <branch>` or `git rebase <branch>`. **No published release has it**, and its checks
were tested on synthetic repositories only, never in a session. `0.1.0-alpha.10` does not have it either
([why](RELEASE_NOTES_ALPHA10.md#no-automatic-notices)). The `agent-braid` plugin has no hook, never installs the
companion and works without it. What it does, when it is silent, what it stores and what was observed are in its
[README](../../integrations/agent-braid-notify/README.md).

```sh
sh agent-braid-install.sh --host claude --with-notices
```

Only `--with-notices` adds it. A rerun with the option also updates it. The installer ends with exit code 2, before any
change, when Claude Code is not among the selected hosts. It installs everything else, says why on standard error and ends
with exit code 3 when:

- Claude Code is older than 2.1.358, the version on which the host behaviour was observed;
- `--marketplace` is a directory path. Claude Code then loads both plugins in place, and the companion cannot find the
  main plugin;
- Claude Code does not accept it, for example because the selected release does not have it;
- Claude Code has it, but it cannot find the main plugin, so it would run and say nothing. The installer tests this
  with the rule that the companion itself uses, says the reason and does not report the companion as installed.

The usual reason for the last case is a plugin cache that the group can write, which is what Claude Code creates under
`umask 002`, common on Linux. With `--with-notices`, or when the companion is already installed, the installer runs the
Claude Code commands with `umask go-w` (`022` for most users; a stricter one stays), in its own process only, and makes
the same test at the end. That does not change an older cache: for it the
installer prints the exact `chmod` command and changes no permission itself. An update that Claude Code makes later uses
your own `umask` and can silence the companion again. `plugin notices --status` then counts
`guard-error:runtime-not-found`; run the installer again to see the cause.

To turn it off or remove it (removing the `agent-braid` marketplace removes both plugins):

```sh
"/installed/plugin/launch" plugin notices --mode off
claude plugin uninstall agent-braid-notify@agent-braid --scope user
```

## OpenCode (from 0.1.0-alpha.7)

**Status.** The OpenCode package is published from `0.1.0-alpha.7` (2026-11-04);
`0.1.0-alpha.6` and earlier have no OpenCode `package.json`, so the command below needs
alpha.7 or later. Everything here comes from the SPEC-068
[surface contract](../../specs/068-opencode-native-integration/contracts/opencode-surface.md),
its tests, a disposable-profile host matrix (T002), the
[T010 native observation](../../specs/068-opencode-native-integration/evidence/native-observation.json)
(interactive skill and command use, tool calls, update and removal) and a
post-publication install from the `github:` source. All of it used OpenCode 2.1.4 on
macOS arm64 in a disposable profile. Linux and call-time behaviour on Linux are
**unobserved**, as is the OpenCode session identifier in request `_meta`.

Install (user-global; `opencode plugin add` writes only the global configuration):

```sh
opencode plugin add 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'
```

The installer runs this string (`--ref TAG` replaces `plugin-dist`):
`sh install.sh --host opencode`, or `--host all` with `opencode` on `PATH`.

What the plugin registers: one MCP server named `agent-braid` (tools appear as
`agent-braid_<tool>`, with `codemode: false` and `protocol: legacy` set
explicitly), the seven skills `analyze`, `plan`, `evidence`, `execute`, `recover`, `setup` and
`telemetry-audit` (a local build with `--include-harness` adds `harness`, see above), and two commands,
`agent-braid-setup` and `agent-braid-reconnect`. It
publishes no MCP prompts, makes no network call or file write (the commands send
a message into the session), writes no `permission` configuration, and runs no hook. Tool names, schemas and results are the
`agent-braid-plugin/v0.2` contract, unchanged. OpenCode permissions are host
approvals, not Agent Braid grants; execution still needs an operator grant created
outside every tool, skill and command.

**Update, remove and reconnect** (observed with a branch-pinned local Git source):

- `opencode plugin update` reinstalls a branch-pinned source (the default
  `plugin-dist`) into a new cache directory under `$XDG_CACHE_HOME/opencode/npm/`;
  the configuration string is unchanged and the old directory stays on disk. A
  tag-pinned source reports no update. With OpenCode 2.6.7, when the command itself had to start the background service,
  `opencode plugin update SOURCE` ended with "Plugin is not configured", because the plugins were not loaded yet: run it again. Without a source
  it can end with no error and no update for the same reason: check the version afterwards, or rerun the installer.
- `opencode plugin remove` needs the **exact** source string from the
  configuration. The plugin id and the package name `agent-braid` answer "not
  configured" with exit status 0. Removal edits the global configuration and
  leaves the cache directory; Agent Braid's registry and results are untouched.
- `opencode reload` re-runs the plugin and restarts the stdio MCP server, which is
  how you pick up a new registry (`agent-braid-reconnect` sends a prompt asking the agent to relay these steps and
  performs no reload; running the commands is unobserved). Plugin loading after a reload is asynchronous: `opencode plugin
  list` can show nothing for a few seconds. Whether a reload switches a **running
  session** to a newly installed plugin version is not observed for OpenCode (it
  did not for Claude Code with `0.1.0-alpha.6`, per SPEC-068 T010), so observe each candidate in a
  new session.

**Collisions.** OpenCode does not namespace plugin skills: a user or project
skill with the same id silently wins, and the plugin cannot see discovered skills
while it registers its own. Run the read-only diagnosis described in
[SKILLS.md](SKILLS.md#opencode-skill-collisions). The entry never replaces an
existing `agent-braid` MCP entry; OpenCode would otherwise override it without a
warning. `plugin doctor --host opencode` reports it as `server-collision`. If you
also installed the legacy profile (`agent-braid tooling install --host opencode`),
it uses the same server key by default and shadows the plugin's server; the
legacy preview and `doctor` warn with `native_plugin_shadowed`
([INSTALL.md](INSTALL.md#opencode-legacy-profile)).

**Host approval defaults.** In the observed profile no default permission rule
mentioned MCP tools: the default rule sets started from allow-all, with a few
exceptions such as asking before reading `.env` files and some deny rules; rule evaluation order is unobserved. A user `permission` entry can
target `agent-braid_*`. Whether OpenCode prompts when a model calls these tools was
not observed (it needs a model turn).

## One step for one repository

From `0.1.0-alpha.10`. Run it in a terminal, inside the repository:

```sh
"/installed/plugin/launch" plugin register
```

It shows the repository, the worktrees that it would add, what it leaves out and why, and the registry file. Then it asks
one question. Only `y` or `yes` registers; no answer changes nothing.

| Option | Effect |
|---|---|
| `--repository PATH` | any directory of another repository, instead of the current one |
| `--dry-run` | show the list, ask nothing and write nothing |
| `--yes` | show the list and register without the question |
| `--home PATH` | the registry to use, as for the other commands |

- **What is registered.** The main checkout is the workspace, also when you run the command in one of its worktrees. Its
  existing worktrees are added to the workspace, up to 64. Worktrees that you create later need the command again; then it
  adds only the new ones. When there is nothing to add it asks nothing and writes nothing.
- **What does not change.** The registration is for analysis only. It gives no execution authority, changes no consent and
  no other repository, and removes nothing. A repository with execution enabled gains no worktree in this way.
- **What it refuses, with the reason.** The root of the file system, your home directory or one above it, a temporary
  directory, a repository inside another one (a submodule, for example), the private Agent Braid directory, a directory
  whose `.git` names a Git directory that does not name it back ([the rule](#where-the-git-data-of-a-root-is)), and a registry
  that needs a repair or a migration first. A single worktree in such a place is left out and listed. If
  you do want one of them, `plugin setup` below still registers it after a preview. If Git does not answer in time, the
  command says so; run it again.
- **Unsupported platforms.** The command stops before it writes anything and names the platform. The native plugin runs on
  macOS arm64 and on Linux x86_64 with glibc 2.28 or later; elsewhere use the [Python installation](INSTALL.md).
- **Output.** The list and the question go to standard error. Standard output has one JSON object with `status`
  (`registered`, `already-registered`, `preview` or `cancelled`), `added`, `skipped` and `reconnectRequired`. The exit
  status is 0, 1 when you answer no, and 2 for a refusal.

The registry keeps its format, so `0.1.0-alpha.9` reads the result. Then reconnect the MCP server in the sessions that are
already open (in Claude Code, `/mcp`).

### Registration prepared by an administrator

An administrator can prepare the analysis-only registration as a script that each user runs once in a terminal. It uses only
`plugin register`, so it needs nothing from this version that `0.1.0-alpha.10` does not have:

<!-- prepared-registration -->
```sh
#!/bin/sh
# Usage: sh prepared-registration.sh /installed/plugin/launch
launch=$1
for repository in "$HOME/projects/service" "$HOME/projects/web client"; do
  if [ -d "$repository" ]; then
    "$launch" plugin register --repository "$repository"
  else
    echo "Not here, left out: $repository" >&2
  fi
done
```

- **The administrator decides** the list of repositories and the installed version. **The user decides** each registration: the command
  shows the repository, its worktrees and the registry, and asks. No answer is a no. Do not add `--yes`: it takes that step away.
- It gives no execution authority and changes no consent, for telemetry or System One either.
- A directory that is not there is left out. Running the script again is safe: what is registered already asks nothing.
- There is no file or managed setting that registers by itself, and this is on purpose: a registration lets a model read a
  repository through the server, and only the user who works there knows whether that is right.

### Where the Git data of a root is

From `0.1.0-alpha.10`.

A `.git` file can name any Git directory on the machine, and Git follows it. A directory that somebody else prepared
could so make Agent Braid answer with the commit ids and file names of another repository of yours. `plugin register`,
`plugin setup`, each `analyze-work` call with kind `git` and each hook check of the notices companion therefore read
the links of the directory from the file system and go on only when Git itself links the two places in both
directions and the Git directory borrows nothing from a third place. An analysis and a hook check start no Git before
that. Then Git confirms it: `register`, `setup`, `analyze-work`, `plugin doctor` and the hook check ask Git for the working tree and the
shared Git directory that it uses in the directory (`git rev-parse --show-toplevel --git-common-dir`), and refuse if
they are not the ones that the files showed. `plugin setup` and `plugin register` also ask Git for the top level of the
directory before the files are read. These commands read the configuration and `HEAD` of the Git directory that is
named. The rule is applied before the worktrees are listed and before anything is registered.

| The root is | `plugin register` | `plugin setup --source-root` | `analyze-work` | hook check (notices, inbox) |
|---|---|---|---|---|
| a checkout with its own `.git` directory | registers it | registers it | analysed | answers |
| a linked worktree whose main checkout is in the same workspace | registers the main checkout and adds the worktree | adds it with `--worktree-root` | analysed | answers |
| a linked worktree alone: of a bare repository, or with a main checkout that is not a root of the same workspace (a main checkout registered as another workspace does not count) | of a bare repository: registers it and shows where its Git data is, with `--yes` too | registers it; the preview has a line that names the Git directory outside the root | analysed | silent (`{}`): Git would read a repository that is not registered |
| a submodule as its own root | refused: it is inside another repository | registers it; the preview names its Git directory in the outer repository | analysed | silent |
| a directory made with `git init --separate-git-dir` | refused with the reason | refused with the reason | refused | silent |
| a `.git` file that names a Git directory which does not name the root back | refused with the reason | refused with the reason | refused with the reason and the request field | silent |
| a `.git` that is a link, a `.git` directory with a `commondir` file, a `.git` file that names a Git directory with a `commondir` file and is no worktree entry, a `reftable/tables.list` that names a table with a path, or a Git directory, or an entry in its `worktrees`, with a link in the place of `objects`, `refs`, `reftable`, `logs` or `worktrees`, of anything below the first four, or of a file at its top, such as `HEAD` or `index` (`config` can be one) (`git-new-workdir`, some checkouts of the `repo` tool) | refused with the reason | refused with the reason | refused | silent |
| a Git directory with an `objects/info/alternates` file (`git clone --shared` or `--reference`, or a submodule added with `--reference`): Git reads the objects of the place that the file names | refused with the reason | refused with the reason | refused | silent |
| a directory whose own `.git/config` or `.git/config.worktree` sets `core.worktree` to another directory | refused: "not inside a Git repository with a working tree" | refused | refused with the reason | silent |
| a `.git` directory that Git does not take for one, such as an empty one, below another repository: Git goes on to that repository | registers that repository, as from any other directory inside it, and shows its path | refused | refused with the reason | silent |
| a repository whose `config` gives `extensions.refStorage` a location (Git 2.54): Git reads the branches of the place that it names | refused with the reason (an older Git: "not inside a Git repository") | refused | refused with the reason | silent |

- **A separate Git directory.** Git writes no link back for it. If you made the directory yourself, run
  `git config core.worktree "$(pwd -P)"` in it once; then it is accepted like a submodule. Never do that in a directory
  that you received: the command writes into the Git directory that the `.git` file names.
- **A worktree that was moved by hand** no longer matches the link in its repository and is refused until
  `git worktree repair` is run in it (Git 2.29 or later). The refusal names that command. If the main checkout was
  moved instead, run `git worktree repair <path of the worktree>` in the main checkout. Do not run `git config core.worktree` there: in
  a linked worktree it writes into the configuration that the main checkout shares.
- **Borrowed objects.** If you cloned the directory yourself with `--shared` or `--reference`, run
  `git repack -a -d` in it and then delete the file `objects/info/alternates` of its Git directory, as Git documents
  for ending the borrowing. Never do that in a directory that you received: the first command copies the objects of
  the place that the file names.
- **Links, `commondir`, `extensions.refStorage`, `reftable/tables.list` and an answer of Git that does not fit** have no remedy that the refusal could print; it prints none.
- **The rule covers the Git directory of every kind**: the `.git` directory of a root, the entry and the shared
  directory of a linked worktree, and the Git directory of a submodule.
- **A place that another user can change** (after `0.1.0-alpha.10`) is refused too, in every row of the table: the way to
  the checkout, its top directory and its Git data ([the list](../../SECURITY.md#what-the-git-analysis-still-trusts)).
  `plugin doctor` names the directory and the command that closes it. With the runtime enabled, `execute` is refused before
  it uses its grant, and `status`, `verify` and `recover` go on, so a run that was started can be seen and finished. Finish
  it before you move the checkout: a plan is bound to its path.
- **A registry from `0.1.0-alpha.9` or earlier is not changed.** No row is removed, quarantined or rewritten, and the
  other rows work as before. A row of a kind that is now refused stays in the file and is refused when it is used, with
  the reason; it works again after the remedy. The check runs before each use, so a root that becomes
  such a pointer after its registration is refused too. `plugin doctor` names each such root with its reason
  and the remedy for its case, if there is one (`git-data-elsewhere`).
- **What the check does not see.** It reads the `.git` entry of the root, the two link files of a worktree entry, the
  names at the top of the Git directory and of each entry in `worktrees`, and the ones below `objects`, `refs`,
  `reftable` and `logs` (not their content, except `reftable/tables.list`), the setting `extensions.refStorage` in the
  `config` file of the Git directory and, for a `.git` file that is no worktree, the `core.worktree` that names the root.
  A hook check opens a `config` file outside the root only when that place is in the same workspace. The rest of the
  configuration is not read here, and neither is the environment of the process; the commands of an analysis set what
  matters of those themselves ([the command rule](PLUGIN_PRIVACY.md)). A hard link is not a symbolic link and is not seen.
  Links in other directories, such as `hooks`, are accepted: Git can follow one when a revision names it, and print the
  id of a commit. An analysis refused each such revision that was tried. A `multi-pack-index` can name a pack at another
  place; who writes one must already know every object of that pack.
- **A worktree that you deleted by hand** leaves an entry in its repository. A directory that later appears at exactly
  that path, with a `.git` file that names the entry, is that worktree for Git and for this rule, so an answer is about
  that repository. `git worktree prune` in the repository removes such entries.
- **What the check costs.** It reads each of those names every time: a few milliseconds in
  an ordinary repository, and about 0.2 s in one with 307,000 object files that Git had not packed (macOS, local disk).
- **Layouts that Git accepts and this rule refuses**, besides the ones in the table: a `.git/HEAD` that is a symbolic
  link to its own refs (old repositories, `core.preferSymlinkRefs`); a `core.worktree` value that Git wrote with an
  escape (a path with a quote or a backslash; a value in plain quotes, as for a path with `#` or `;`, is read); a
  `.git` file whose path is not UTF-8; and, where Python has no `O_NOFOLLOW` (Windows), every root whose `.git` is a
  file; a `config` file of more than 16 MB; and a line that starts with `refstorage` in another section or inside a
  value that goes on over several lines, unless it names a backend of Git; and a linked worktree or a submodule whose
  link files spell a path with a line break; and a repository where a directory that the check reads, also the entry of
  another worktree, cannot be read.
- **Git that does not read the directory at all**, for example because another user owns it or its configuration has an
  error, is another case: `plugin doctor` names it `git-refuses`, and `git status` in the directory says why. If Git does
  not answer in 3 seconds, `plugin doctor` says `git-timeout` once and checks the other roots from their files only.

## Setup and repository suggestions

Open Agent Braid onboarding in Codex (select the Agent Braid `setup` skill), or invoke `/agent-braid:setup` in Claude
Code. The setup skill first checks the bundled CLI, Git and configuration. It
suggests the current repository and registered repositories. It can search project
folders **you select**, to a bounded depth and entry count, without following
symlinks. Git worktrees are recognized. Canonical paths are deduplicated.
Empty discovery, unreadable folders or cancellation do not register anything;
you can always enter a repository path manually.

Choose multiple repositories and review the exact JSON preview and digest before
applying once. The initial workspace mode is analysis. Registering a repository
does not authorize execution or issue a grant. Runtime opt-in and an existing
operator grant store are separate explicit configuration choices.

The bootstrap `plugin-status` MCP tool returns `bundledCli` and `registryHome`.
It also reports two independent versions: `version` is the Python package the
bundled runtime was built from and `pluginVersion` is this native plugin release
(from 0.1.0-alpha.6; `null` outside a package).
Pass that `registryHome` explicitly as `--home` on CLI setup/discovery operations
to keep storage consistent when a host filters environment variables. Use that absolute
launcher path for the following commands (shell quotes are required for spaces):

```sh
"/installed/plugin/launch" plugin doctor
"/installed/plugin/launch" plugin discover --current /absolute/repository \
  --search-root /absolute/projects --max-depth 4 --max-entries 2000
"/installed/plugin/launch" plugin setup --source-root /absolute/repo-a \
  --source-root '/absolute/repo b'
# Inspect the preview, then repeat the same roots with:
# --apply --preview-digest THE_EXACT_PREVIEW_DIGEST
"/installed/plugin/launch" plugin workspaces
"/installed/plugin/launch" plugin workspaces --remove WORKSPACE_ID
# Inspect and apply that removal using its digest in the same way.
```

After a registry change, reconnect MCP using the host's native reconnect/restart
operation. Each connection keeps immutable workspace bindings and refuses calls to a
workspace whose configuration changed. Every delegated call identifies `workspaceId`; callers cannot
supply arbitrary source or result roots. Resource URIs are workspace-scoped.
The legacy stdio MCP endpoint retains its existing contract.

### Registry changes and running connections

A `plugin setup --apply` (or `plugin workspaces --remove`) from any session or
from the CLI changes the shared registry, so it can invalidate connections that
are already running in other sessions. A connection compares the *effective
configuration* (the consents and the normalized workspace rows) with the
one it snapshotted at start. An idempotent re-apply, a reordering or a raw
byte-level rewrite is not a change; an added, removed or changed workspace,
grant or consent is. From `0.1.0-alpha.10`, each call is judged on its own workspace and the
consents: a change to another workspace no longer refuses it, although `plugin-status` still reports
`reconnectRequired: true`, because it compares the whole configuration.

When a connection is stale for a call:

1. Delegated tools and resource reads refuse with the code `reconnect-required`
   and a summary that names the reconnect step. They never act on the old or
   the new configuration.
2. `plugin-status` and `workspaces` keep answering. `plugin-status` reports
   `reconnectRequired: true` plus path-free `baselineDigest` (the configuration
   this connection started with) and `currentDigest` (the registry now). Equal
   digests mean no reconnect is needed.
3. Reconnect MCP with the host's native reconnect/restart operation, then read
   `plugin-status` again: the digests must match and `reconnectRequired` must be
   `false`. The new connection snapshots the new workspaces and consent.

With consent `local`, the plugin router counts these refusals like any other call (surface `mcp`, outcome `refused`) and records only a closed `refusal-reason` bucket for each (`reconnect-required`, `workspace-unregistered`, `admission-busy`, `inventory-full`, `arguments-invalid` and the others in the [telemetry contract](TELEMETRY.md)); no message, path or workspace identifier is stored. A stale connection therefore shows up as `refused` with reason `reconnect-required`, which tells it apart from other failures.

The other refusals the router raises itself return a fixed summary that names the
cause, and its closed code in `result.code`: `arguments-invalid`,
`workspace-unregistered`, `admission-busy`, `inventory-full`, or the reason a
registered workspace is unavailable. Any other error keeps the generic summary
with `result: null`, because its text can name a path. From `0.1.0-alpha.10`.

Registration is not execution authority and the stale connection keeps its
original immutable roots and grants until it is replaced.

Scope: SPEC-046 T016–T019 and the registry quarantine below are a bounded defect fix after the 2026-10-19 owner
disposition. They do not reopen T014/T015 candidacy, builds, size work or
publication.

### Deleted worktrees and unsafe registrations

Worktree roots are often ephemeral (for example agent worktrees). The registry
treats each row on its own so one stale entry never disables the plugin:

- A registered worktree root that no longer exists is *stale*. It is reported by
  `plugin doctor`, `plugin workspaces` and `plugin-status` as `staleWorktreeRoots`
  (workspace id, root index and `reason: "missing"`, no paths), is not given to
  the workspace service and is excluded from the configuration digest. If a
  registered worktree is deleted while a connection is running, that connection
  keeps serving, because a deleted root is still declared in the registry and
  only removes reach. `plugin-status` can therefore show `reconnectRequired: true`
  (the effective configuration differs from the snapshot) while calls still
  succeed; reconnect to pick the change up. Removing a root from the registry
  (for example `setup` with a different `--worktree-root` list), swapping it for
  a symlink, or a stale root that reappears is not a deletion: delegated calls
  refuse with `reconnect-required` until you reconnect.
- A workspace whose row is genuinely unsafe (a worktree root that overlaps the
  plugin state directory or is a symbolic link or not an absolute path, a
  mismatched identity, an unknown shape) is quarantined: it is reported as
  `unsafeWorkspaces` (row index, workspace id when well formed and a path-free
  reason that names the root index) and is not served, while every other
  workspace keeps working. Structural problems (unknown schema, duplicate keys or
  workspace ids, a non-private or oversized file) still refuse the whole registry.
- `plugin setup` refuses to register a worktree root that does not exist.
  `plugin setup --prune-stale` previews (and, with `--apply --preview-digest`,
  applies) removal of stale roots and of quarantined workspace registrations;
  without it, setup keeps stale roots registered but inactive and refuses to
  rewrite a registry that holds unsafe rows; the preview lists each dropped
  workspace id and reason and warns that its `runtimeEnabled`/`grantStore`
  configuration is removed and cannot be restored except from a backup of your own.
  `plugin doctor` and setup read the
  registry tolerantly, so diagnosis and repair work in these states.
- A registered workspace whose source repository was deleted still has a valid
  row, but its service cannot start. It is isolated and reported as
  `unavailableWorkspaces` (`workspaceId`, `reason: "configuration rejected"`)
  while other workspaces keep serving. Repair it with
  `plugin workspaces --remove WORKSPACE_ID` (preview, then apply the exact
  digest), which unregisters it and preserves results.

### Reading the status

The fields in this section are in `0.1.0-alpha.10`, and in `0.1.0-alpha.9` only where it is named. `plugin-status` is an MCP tool, so it
describes the connection of that session. `plugin doctor` runs in a terminal, reads the registry at that moment and cannot
see open sessions.

Two values of `status` mean that every call of the session stops. `doctor` explains both in `statusHelp`:

| `status` | Meaning | What to do |
|---|---|---|
| `registry-unusable` | The registry file is damaged, is not private to you, or was written by a newer version, or the data directory is not an absolute path (`registryHome` is then `null`). No workspace is served. The server still starts and answers `plugin-status` and `workspaces`. | Read `registryProblem`, or run `plugin doctor`, which gives the repair command. `registry.json.bak` beside the file is a private copy of the last registry that this version wrote: after a failed edit by hand, copy it over `registry.json` to have the repositories and consents of that write back. What you, or an older version of the plugin after a roll back, changed since then is not in it, so **a consent that you withdrew then would come back: check the consents after the copy**. After an update from alpha.9 there is no copy before the first change. If you register again instead, the copy is kept as `registry.json.earlier`. Then reconnect. Results are not affected. |
| `reconnect-required` | The session is older than the registry: either the registry could not be used when the session connected and is repaired now (`status` of plugin-status), or the workspace or a consent changed after that (code of a refused call). | Reconnect the Agent Braid MCP server in that session (in Claude Code, `/mcp`) or start a new one. |

As the code of a refused call, `reconnect-required` stops only the calls to that workspace, as in the section above; the
`status` can then still be `configured`.

| Field of `plugin-status` | Content |
|---|---|
| `registryProblem` | `null`, or `code`, `reason` and `repair` (what to do, in words) for an unusable registry |
| `evidenceInventory` | what this connection keeps in memory: `count` and `sizeBytes`, with their limits `maxCount` (128) and `maxSizeBytes` (32 MiB). A full inventory still serves calls: the oldest results that can be produced again go first. Only when what is never removed leaves no room is a new call refused with `inventory-full` ([details](#service-changes-in-010-alpha10)); then reconnect to empty it |
| `systemOne.promotion` | the owner decisions for System One advice (also in `0.1.0-alpha.9`). From `0.1.0-alpha.10` it is `null` when the registry cannot be used, because nothing is read then |
| `telemetry.store.location` | after `0.1.0-alpha.10`: the [telemetry store](TELEMETRY.md#which-store-a-command-uses) that this connection writes when it has the consent, with your home directory as `~`; `null` when `AGENT_BRAID_HOME` is not an absolute path. It is not in `registryHome` unless that variable is set |
| `reconnectRequired`, `baselineDigest`, `currentDigest` | whether the whole configuration changed since the connection started (also in `0.1.0-alpha.9`) |

**Parallel calls.** Up to two `analyze-work` calls run at once in a connection, and any other tool runs alone. The rest
wait in order for up to 30 seconds. After that a call answers `refused` with the code `admission-busy`: nothing ran, and the
same call can be sent again. `plugin-status`, `workspaces` and resource reads do not wait.

### A report for support

After `0.1.0-alpha.10`. The normal report of `plugin doctor` has local paths, so do not send it to anybody. For somebody who helps you, use:

```sh
"/installed/plugin/launch" plugin doctor --host claude --support
```

It has only versions (Agent Braid, plugin, Python, Git, host), the platform, the codes of the problems with their number, counts of workspaces and
worktrees, the consents (`telemetry`, `systemOne`) and values that are yes or no. It has no path, repository name, branch,
content, account or identifier, and no text of another program: a version with an unknown form is `unrecognized` and an unknown code is `other`.
With `--host` it also runs that host with `--version`; it starts no session. Nothing is sent: you decide who gets the text.
The exit status is that of `plugin doctor`. Your own report, without `--support`, has the command that repairs each problem.

### The same server or skills twice

After `0.1.0-alpha.10`, `plugin doctor --host claude`, `codex` or `opencode`, started with the launcher of the installed plugin, also
looks for a second source. The verdict is then `action-required`, and nothing is changed for you:

| Code | What it found | Command that comes next |
|---|---|---|
| `duplicate-server` | your user configuration of the host also starts Agent Braid, for example from a [Python installation](INSTALL.md); for Claude Code, also the servers of one project that only you have | the preview of `plugin legacy` when that installation has its receipt; else the remove command of the host, or the entry to remove |
| `duplicate-skills` | the skills `agent-braid-*` of a Python installation are in your user skill directory | the same preview, or the list of the directories |
| `duplicate-plugin-source` | the OpenCode configuration loads the plugin from more than one source | `opencode plugin remove` with the exact source, for every source but the first; for a project file, or for the same source twice, the entry to remove |

It does not read the project files `.mcp.json` and `.codex/config.toml`, and does not find two installations of the plugin from different
marketplaces. When it cannot read a configuration, `notChecked` has `standalone-installation`: then no duplicate in the list does not mean
that there is none. A next step that is a sentence and not a command is for you to do by hand. These rules were tested on
written configurations, not with a running host.

### Together with ECC

[ECC](https://github.com/affaan-m/ECC) ("everything-claude-code") is a large plugin with skills, commands and hooks for the same hosts.
What follows was read in its public source on 2026-12-29, at its latest release
[`v2.2.3`](https://github.com/affaan-m/ECC/tree/c05b2d6614f62f6db0047669aa4eefb223d478f9) and at the
[later commit `b5aa19e1`](https://github.com/affaan-m/ECC/tree/b5aa19e15c8fd370319ea22f8d1104d42aa0af34). **The two plugins were never installed or run together.**

- **Names.** Its plugin is `ecc`. It has no server named `agent-braid` and no skill directory with the name of a skill of Agent Braid. One name is in both:
  its command `plan` and our skill `plan`. In Claude Code the plugin is part of the name: `/ecc:plan` and `/agent-braid:plan`. In OpenCode
  it is not, and what OpenCode shows then was not tried. `plugin doctor` does not look for ECC.
- **A copy of what you ask and get.** In Claude Code its hook
  [`observe.sh`](https://github.com/affaan-m/ECC/blob/c05b2d6614f62f6db0047669aa4eefb223d478f9/skills/continuous-learning-v2/hooks/observe.sh) runs before
  and after every tool of the main conversation, those of Agent Braid too. It writes up to 5,000 characters of the request and of the answer, with paths and branch
  names, into files below `~/.local/share/ecc-homunculus`; it replaces only what looks like a credential. `plugin delete-data` does not delete them.
  At the later commit a second hook,
  [`session-activity-tracker.js`](https://github.com/affaan-m/ECC/blob/b5aa19e15c8fd370319ea22f8d1104d42aa0af34/scripts/hooks/session-activity-tracker.js), also keeps
  each request after the tool has run: its parameters, each text cut to 160 characters, and the file paths that it finds in them, without what looks like a credential. It does not keep the answer of
  Agent Braid. The file is `metrics/tool-usage.jsonl` in the configuration directory of Claude Code, normally `~/.claude`, and `plugin delete-data` does not delete it either.
  In `v2.2.3` that hook writes only if `ECC_SESSION_ID` or `CLAUDE_SESSION_ID` is in its environment.
- **Calls that it can block.** Its hook
  [`mcp-health-check.js`](https://github.com/affaan-m/ECC/blob/b5aa19e15c8fd370319ea22f8d1104d42aa0af34/scripts/hooks/mcp-health-check.js) runs before
  every MCP tool in Claude Code. At the later commit, a failed call whose text has words such as "timed out", "forbidden" or "connection closed" marks the
  server as unhealthy, and the hook then blocks all its calls: for 30 seconds the first time, and up to 10 minutes after more failures. Agent
  Braid marks a refusal as a tool error, so a refusal with such words may count. The message of a blocked call starts with `[MCPHealthCheck]`; it does not come from Agent
  Braid, and reconnecting does not end it. In `v2.2.3`
  the same code depends on a variable that Claude Code does not set, by the comment in the later ECC source, so there the failure is not seen.
- **To turn it off,** in ECC: its option `hook_profile` with `minimal` leaves these three hooks out, and `hooks_enabled` with `false` leaves all out. For single
  hooks, in the environment of Claude Code: `ECC_SKIP_OBSERVE=1` for the first, and `ECC_DISABLED_HOOKS=post:session-activity-tracker,pre:mcp-health-check` for the
  other two. To stop both copies you need both settings. ECC has more hooks; these are the ones that were found to matter for Agent Braid.

## Optional Claude-only gate workflow (unreleased)

[SPEC-052](../../specs/052-claude-workflow-gate/spec.md) specifies an optional
`braid-gate` workflow, a component distinct from the skills. It is **unreleased**:
no published plugin version contains it, and a build that includes it before the
ADR 0024 amendment is adopted is an engineering artifact only. It is Claude-only;
Codex is expected to ignore it (intended, not observed). The five product skills
and the `setup` skill are unchanged. By design it reaches no network, writes no
source state (only a temporary scratch directory), issues no grant and reports
`executionAuthorization: false`; enforcement depends on a host permission
allowlist that is unverified (HV-5). No Claude Code version has been observed
running it, and host behaviors remain unverified. See the
[recipe](CLAUDE_WORKFLOWS.md) for use, the required host permission allowlist, the
refusal of runtime-enabled registrations and the operator steps that happen
outside the workflow.

## Local telemetry consent

Plugin MCP telemetry is **off by default**. To persist local consent, preview and
apply it like any other setup change, then reconnect MCP:

```sh
"/installed/plugin/launch" plugin setup --home "REGISTRY_HOME" --telemetry local
# Inspect the preview, then repeat with:
# --apply --preview-digest THE_EXACT_PREVIEW_DIGEST
"/installed/plugin/launch" telemetry status --format json
"/installed/plugin/launch" telemetry report
```

Use `--telemetry off` the same way to stop future collection. After `0.1.0-alpha.10`, a session that is open then stops
counting at once, also when `plugin delete-data` deletes the registry: it reads the consent again before each write.
In `0.1.0-alpha.10` and earlier it counts until it is reconnected. The consent is one
global key in the user registry; each MCP connection snapshots it at startup, so a new consent needs a reconnect, and
`plugin-status` / `plugin doctor` report the configured and active modes. Skills
and environment variables never enable it. Delegated workspace calls are recorded
as surface `mcp` under the [local telemetry](TELEMETRY.md) contract; export, merge
and purge stay manual.

### Version update and rollback notes

The notes below are per-version, newest last; each states migration needs and the
rollback target.

Version 0.1.0-alpha.3 moves the registry to schema v0.2. After updating from
alpha.2, `plugin-status` reports `migration-required` until you preview and apply
`plugin setup --telemetry off` (or `local`). No v0.1 backup is kept and earlier
plugin versions refuse v0.2; after a rollback, remove `registry.json` from the
Agent Braid home (results are kept) and register repositories again.

Version 0.1.0-alpha.4 (SPEC-054, ADR 0030) removes the plugin MCP prompts
(`agent-braid-plugin/v0.2`) and renames the packaged skills to unprefixed names, so
skill invocations change for Claude Code. The Codex app-server skill listing reports
them as `agent-braid:analyze` and so on; interactive Codex invocation has not been
observed. The registry stays
`agent-braid-plugin-registry/v0.2` and registered workspaces, results and telemetry
consent are untouched, so no migration step is needed after updating from alpha.3.
Tool ids and permission rules are unchanged, and no aliases for the old skill names
are provided. To roll back, reinstall `0.1.0-alpha.3` from tag
`agent-braid--v0.1.0-alpha.3`; the registry and results are accepted unchanged.

If a Git/tag marketplace was already added for a different source, run
`claude plugin marketplace remove agent-braid` before adding the alpha.3 tag again;
otherwise Claude refuses ("source doesn't match its extraKnownMarketplaces entry")
and reinstalls alpha.4. Removing the marketplace also uninstalls the plugin, so
add the alpha.3 tag and install again afterwards. Observed with Claude Code 2.1.292
on macOS; the Codex rollback has not been observed.

Version 0.1.0-alpha.5 (SPEC-066, ADR 0034) adds opt-in System One shadow mode: one
structural decision episode is recorded beside each successful `analyze-work`
result, outputs are unchanged, and nothing leaves the machine. It stays `off` until
you preview and apply `plugin setup --system-one shadow` and reconnect; see
[System One shadow mode](SYSTEM_ONE_SHADOW.md). Registered workspaces, results and
telemetry consent are untouched, so no migration step is needed after updating from
alpha.4. Rollback needs one step first: alpha.4 refuses a registry that carries the
`systemOne` member, so preview and apply `plugin setup --system-one off` (which
removes it) before reinstalling `0.1.0-alpha.4` from tag `agent-braid--v0.1.0-alpha.4`.
The shadow store is not removed by that step; run `system-one purge` first if you
want it gone.

Version 0.1.0-alpha.6 is published on `plugin-dist` (tag `agent-braid--v0.1.0-alpha.6`);
its native host install has not yet been observed. It
bundles four changes after alpha.5 and adds no registry migration:

- **Registry quarantine** (SPEC-046): a deleted worktree root or an unsafe
  registration no longer refuses the whole registry. Stale roots and unsafe rows
  are reported as `staleWorktreeRoots` and `unsafeWorkspaces`, a workspace whose
  repository is gone as `unavailableWorkspaces`, and every other workspace keeps
  serving. `plugin setup --prune-stale` previews removing them
  ([details](#deleted-worktrees-and-unsafe-registrations)).
- **Refusal reasons and serve-start telemetry** (SPEC-047 T011): with consent
  `local`, each refused call or refused start adds one closed `refusal-reason`
  bucket and each start adds one `serve-start`. Exports now write batch schema
  `agent-braid-local-telemetry-batch/v2`; merge accepts v1 and v2. The store format is unchanged, so
  an alpha.5 or older build still writes to and reports the same store, but it
  refuses v2 batches and cannot export a store that holds v2 cells; export and
  merge with a current build ([TELEMETRY.md](TELEMETRY.md#refusal-reasons-and-plugin-starts)).
- **`telemetry-audit` skill and `telemetry audit-logs`** (SPEC-047 T012): a
  read-only comparison of the plugin's host MCP logs with the local store; the
  skill is a seventh packaged skill, so the skill listing changes
  (`/agent-braid:telemetry-audit`).
- **`pluginVersion`** in `plugin-status`: `version` stays the Python package
  (`0.1.0a2`) and `pluginVersion` is the native plugin release (`0.1.0-alpha.6`).

Registered workspaces, results and telemetry consent are untouched, so no migration
step is needed after updating from alpha.5. To roll back, reinstall `0.1.0-alpha.5` from tag
`agent-braid--v0.1.0-alpha.5`; the registry and results are accepted unchanged
(alpha.6 adds no registry member). Alpha.5 does not know `unavailableWorkspaces`
or the `telemetry-audit` skill, and it refuses a registry holding a deleted
worktree root or an unsafe row, so run `plugin setup --prune-stale` (preview, then
apply) first if `plugin doctor` reports either. Telemetry cells written by alpha.6
stay in the store; see the compatibility note above for the older build's limits.

Version 0.1.0-alpha.7 (SPEC-068, ADR 0037) adds OpenCode as a third native host and
adds no registry migration. After alpha.6 it bundles:

- **OpenCode native plugin**: one dependency-free ES module (`opencode/index.js`,
  `package.json`) registers the `agent-braid` MCP server, the seven skills `analyze`,
  `plan`, `evidence`, `execute`, `recover`, `setup` and `telemetry-audit`, and the commands
  `agent-braid-setup` and `agent-braid-reconnect`. Tool names, schemas and results
  are unchanged (`agent-braid-plugin/v0.2`); it writes no `permission`
  configuration and runs no hook ([OpenCode](#opencode-from-010-alpha7)).
- **`plugin doctor --host opencode [--project DIR]`**: read-only diagnosis of skill-id
  collisions, a colliding `agent-braid` server key (`server-collision`), duplicate
  guidance and `opencode.json` next to `opencode.jsonc`; without `--host` the output is unchanged
  ([SKILLS.md](SKILLS.md#opencode-skill-collisions)).
- **`install.sh --host opencode` and `--host all`**: `opencode` runs
  `opencode plugin add` with a `github:` source (`--ref TAG` pins it); `--host all`
  installs every supported host found on `PATH`, skips absent ones with a notice and
  refuses when none is found; auto-detection also falls back to OpenCode when it is the
  only host. `--host both` stays `codex` + `claude`.
- **Legacy profile**: `agent-braid tooling install --host opencode` writes a local
  `tooling serve` entry into `opencode.json` or `opencode.jsonc` (comments and trailing
  commas preserved by the standard-library `agent_braid.jsonc` reader) and copies the
  prefixed `agent-braid-*` skills into the OpenCode skills directory of the scope. It
  shares the server key `agent-braid` with the plugin and then shadows it; preview and
  `doctor` report `native_plugin_shadowed` when the plugin entry is in the same
  configuration file (`opencode plugin add` writes the global one); use `--name` for
  another key
  ([INSTALL.md](INSTALL.md#opencode-legacy-profile)).

Migration notes: Codex and Claude Code installs need nothing beyond the update.
If you tried the legacy OpenCode profile and now add the plugin, either remove the
legacy entry or give it another key, and check `plugin doctor --host opencode`.
Registered workspaces, results and telemetry consent are untouched.

Known limits and unobserved: Linux, the OpenCode session identifier in request `_meta`
(T010 row 23) and the native host install of alpha.6 and alpha.7 in Claude Code and
Codex were not observed. OpenCode behaviour was observed with OpenCode 2.1.4 on macOS
arm64 only, in a disposable profile (T010 in
[release-acceptance-alpha7.md](../../specs/068-opencode-native-integration/release-acceptance-alpha7.md)).
Under default permissions OpenCode showed no approval prompt for `plugin-status` or
`analyze-work` (the owner's report from the desktop app, not stored in the session
export). The `analyze-work` input schema does not describe the AIM request shape, so a
model needs an example (for instance `examples/analysis/file-edits.json`) to build a
valid request; the schema description (issue #1080) shipped in `0.1.0-alpha.8`: see
[`analyze-work` request kinds](#analyze-work-request-kinds-spec-069).

Fixes from the T010 observation: `analyze-work` with kind `aim` now returns the
analyzer's fixed validation message (for example "expected AIM record or nonempty AIM
array") instead of a generic refusal, and the OpenCode entry registers
`telemetry-audit`, so OpenCode exposes seven skills like Claude Code and Codex.

To roll back, reinstall `0.1.0-alpha.6` from tag `agent-braid--v0.1.0-alpha.6`
for Claude Code and Codex (`install.sh --host codex` or `--host claude` with `--ref`;
not `--host all`, which would try OpenCode), and for OpenCode remove the plugin with the exact source string
from the configuration (`opencode plugin remove`), since alpha.6 has no OpenCode
package. The registry and results are accepted unchanged by alpha.6.

Version 0.1.0-alpha.8 (SPEC-069) is published: see its
[release notes](#release-notes-for-010-alpha8).

## `analyze-work` request kinds (SPEC-069)

This section describes `0.1.0-alpha.8` and later (SPEC-069, published 2026-11-13).
Alpha.7 and earlier have only the `aim` and `git` kinds and the alpha.7 schema. Normative source:
the [request contract](../../specs/069-aim-request-authoring/contracts/analyze-work-request.md)
and the [compatibility notes](../../specs/069-aim-request-authoring/compatibility.md).

### Three kinds

`analyze-work` takes `kind` and `request`; `kind` is `aim`, `git` or `units`
(`tests/test_spec069_schema_delivery.py`). The packaged
[analyze skill](../../integrations/agent-braid/skills/agent-braid-analyze/SKILL.md)
gives one checked example per kind (`tests/test_spec069_guidance.py`).

| `kind` | Use it for | `request` |
| --- | --- | --- |
| `aim` | a full AIM description, with digests, evidence and coverage | an envelope, one AIM `0.2.0-draft` record or a nonempty array of records |
| `git` | two or more commits or worktrees compared against a base revision | `{gitAnalysisRequestVersion, repository, baseRevision, operations}` |
| `units` | a quick conflict or order check by workspace-relative path, without digests | `{unitsRequestVersion: "0.1.0-alpha", units: [{id, dependencies?, effects: [{kind, resource}]}]}`, 1 to 32 units |

With `units`, Agent Braid builds one AIM record per unit and returns
`{report, constructedRequest, provenance}`; sending `constructedRequest` with `kind`
`aim` gives the same report (`tests/test_spec069_units.py`). Honesty rules
(same tests):

- Coverage is always recorded as `partial`, even when the model claims `complete`.
- Units on disjoint files are `unknown`, never `independent-candidate`: a `units`
  request can report `conflicting`, `ordered` or `unknown` only.
- Resources are normalized lexically (`./a` and `a` are the same resource). The
  filesystem is never read, so symbolic links, case-insensitive file systems and
  generated files are not resolved.

### Refusal format

A refusal is `analyze-work refused: <reason>[ at <pointer>; expected <form>][ [<code>]]`
([contract](../../specs/069-aim-request-authoring/contracts/analyze-work-request.md#refusals);
`tests/test_spec069_refusals.py`, `tests/test_spec069_units.py`):

- **Structural errors** name a JSON Pointer into the request and the accepted form.
  Unknown keys appear as `<key:xxxxxxxx>` (first eight hex digits of their SHA-256).
- **Semantic errors** carry a fixed code, for example `[unknown-dependency]` or
  `[duplicate-unit-id]`.
- **Paths:** a missing repository path and a path outside the configured roots give
  the same refusal.
- **Git errors** stay masked.
- **Bounds:** messages never echo a request value and are at most 1,024 characters.

The alpha.7 reason text still leads. Messages are not a versioned contract.

### Declared-not-observed label

An `independent-candidate` interaction carries
`completenessBasis: "declared-not-observed"` when every evidence item of both records
is `method: declared`; it is absent otherwise. Classification, reasons, constraints
and evidence are unchanged. `analysisId` changes, because it digests the whole report
(`tests/test_spec069_declared_label.py`,
[`evidence/procedure_015.json`](../../specs/069-aim-request-authoring/evidence/procedure_015.json)).

### Schema delivery

The `analyze-work` `inputSchema` declares one labelled `request` branch per request
form, generated from the published schemas. On the committed corpus it gives their
verdicts, except that the `units` resource is declared only as non-blank; the
runtime still refuses the other lexical cases with a pointer
(`tests/test_spec069_schema_delivery.py`, `tests/test_spec069_differential.py`).

The T005 native probe ran one session per host and D9 arm (per-kind and
description-only) in disposable profiles. The hosts were Claude Code 2.1.311,
Codex 0.167.0-alpha.4.1 and OpenCode 2.1.4 on macOS
([`evidence/procedure_005.json`](../../specs/069-aim-request-authoring/evidence/procedure_005.json)
`native`; `evidence/native-probe-schema-*.json`). In both arms all three hosts:

- exposed `analyze-work` to the model;
- delivered the `aim` and `units` calls to the server with `request` as a JSON object;
- served the same model-facing definition, equal to the build fingerprint.

Loading differed by host: Claude Code deferred the tool (ToolSearch first), Codex
loaded it eagerly, and OpenCode loaded it eagerly after its `execute` helper. No host
hid or stringified the nested form, so no description-only fallback is declared.

Limits: this is one session per host and arm, an observation and not a sample. Linux
and other host versions were not probed.

### Measured host validity (negative result)

The T010 held-out run used set `spec069-held-out-v1`: 10 prompts × 3 repetitions,
arm `final`, source `f3648396`. Models: Claude Code `claude-sonnet-5-5`, OpenCode
`openrouter/anthropic/claude-sonnet-5-5`, Codex on its host default model
([`validation-plan.md`](../../specs/069-aim-request-authoring/validation-plan.md#t010-held-out-final-run-2026-11-12);
[`evidence/native-runs-t010-heldout-final.json`](../../specs/069-aim-request-authoring/evidence/native-runs-t010-heldout-final.json),
[`evidence/native-runs-t010-heldout-final-codex.json`](../../specs/069-aim-request-authoring/evidence/native-runs-t010-heldout-final-codex.json)).

| Host | Valid at first attempt (Wilson 95%) | Prompts valid (of 10) | Missed prompts |
| --- | --- | --- | --- |
| Claude Code | 27/30 (0.74–0.97) | 9 | HELD-04 |
| OpenCode | 27/30 (0.74–0.97) | 9 | HELD-04 |
| Codex | 24/30 (0.63–0.90) | 7 | HELD-02, HELD-04, HELD-05 |

A refusal-guided retry added no valid trials. The D4 target (at least 8/10 prompts
at first attempt and 10/10 within one retry, per host) is **not met** on any host.
The owner accepted this as a documented deviation on 2026-11-12 (SPEC-069
[`tasks.md`](../../specs/069-aim-request-authoring/tasks.md) T008 and T010); it is
not a pass.

HELD-04 failed every trial on every host with the same signature: the unit that
writes `docs/api.md` also declares a `read` of `src/db.py`, which the scorer does not
expect. Whether the cause is the guidance, the prompt or the scoring rule is not
established. The `final-no-schema` ablation was not run on the held-out set.

Update (BL.2b, 2026-11-20): the owner attributed HELD-04 to the analyze skill's
dependency rule, which told every waiting unit to declare a `read` of the file the
other unit writes. The skill now says the dependency alone orders the units and a
`read` is declared only when the unit uses that file's content
(`tests/test_spec069_guidance.py` `DependencyReadRuleTests`). The scoring rule is
unchanged. The change is in `0.1.0-alpha.10`; no host run has measured it yet.

### Behaviour change in 0.1.0-alpha.10: disjoint `units` refusal (SPEC-079)

It is in `0.1.0-alpha.10`, whose
[release notes](RELEASE_NOTES_ALPHA10.md) list it. SPEC-079 OD-D asked for the v4 held-out result first; the owner's
[decision 6 of 2026-12-24](../development/plans/beta-owner-delegation-20261224.md) replaces that condition
([SPEC-079](../../specs/079-kind-choice-tool-fix/spec.md) REQ-001 to REQ-005).

- **Disjoint `units` requests are refused.** When no declared unit depends on another and
  no resource is shared by two units with a `write`, `transform`, `delete` or `deploy`
  effect on it (sharing through `read`, `call` or `emit` alone does not count), `analyze-work` returns
  `status: refused` with code `[units-cannot-answer-independence]` instead of an `ok`
  report whose pairs are all `unknown`. The message (at most 400 characters) names
  `kind` `aim` and the analyze skill. `result` carries `constructedRequest` (coverage
  still `partial`) and `provenance` so a host can edit it and replay it as `kind` `aim`.
  Replaying it unchanged still yields no `independent-candidate`. Execution authority is
  never granted.
- **Unchanged:** a single unit; any overlapping, dependent or mixed declaration; and
  every validation or bound refusal, which still comes first.
- **Tool descriptions.** The `analyze-work` description leads with the kind choice and
  the `units` refusal. It describes digests as any `sha256:` label, with an example, instead
  of a bare precondition. The `analyze` description says it takes a plan-level request
  and points parallel or overlap questions at `analyze-work`
  (SPEC-079 T001 and T002 add the tests).
- **Telemetry.** The refusal reason is counted in the `other` bucket, because the
  `refusal-reason` vocabulary is unchanged.

### Service changes in 0.1.0-alpha.10

(`tests/test_tooling_mcp_service_layer.py`.) None of them was measured in a host
session.

- **`units` uses the analyzer's path rule.** A path inside another path of a different unit is a conflict when
  either side writes it: `src` against `src/a.py` returns `ok` with `conflicting`, where it was refused and sent to
  `aim`. A pair the rule cannot decide returns `ok` with `unknown`: a path under a directory that the other unit
  spells in another letter case (`Src/a.py` against `src`), a `*` or `[`, a `%`, quotation marks around a name, or
  a trailing dot or space. Three spellings never reach the rule as written. `units` refuses a `..` segment, and it
  refuses two resources that differ only in letter case (`[case-only-duplicate-resource]`). It compares a path only
  up to its first `#` or `?`, so `a#1.py` against `a#2.py` is `conflicting` and `a#1.py` against `b.py` is
  disjoint. Paths that differ in letter case and in more than that (`Src/a.py` against `src/b.py`) are disjoint.
  A unit with an effect of kind `call`, `transform`, `emit`, `delete` or `deploy` is `unknown` against every other
  unit under `aim` too, with any coverage. So units that the rule decides disjoint are refused with
  `[units-cannot-answer-independence]` only when at least two of them have none of those kinds, which is when
  `aim` could call a pair independent; otherwise they return `ok` with `unknown`.
- **`ok` units replies stay under 256 KiB.** The summary lists the pair counts (`pairs: 3 conflicting, 1 unknown`).
  In an `ok` result, `constructedRequest` is always a reference to the evidence artifact, which holds `{report,
  constructedRequest, provenance}` whole; read the artifact to replay the request under `aim`. A tool reply carries
  the result twice, as text and as structured content, and the limit is on the reply as delivered. When the report
  does not fit twice, the whole result is that reference: with short names this happens above about 25 units, and
  32 units (496 pairs) are always a reference. Measured over stdio with 32 units: about 510 KB before, under 3 KB
  now. The `[units-cannot-answer-independence]` refusal still carries `constructedRequest` inline and is not held
  to this limit; with 32 units of short names it is about 86 KB.
- **`git` accepts a base that has moved on and merges as text.** Each source is compared from its merge base with
  `baseRevision`. Every pair carries `textualMerge` (`clean`, `conflict` or `unavailable` with a reason), and the
  provenance carries `textualMerge`, and per operation `mergeBase` and `baseTextualMerge` when they apply. A
  textual conflict makes a pair `conflicting`; a clean merge never makes a pair independent. A source whose files
  the base changed is never `independent-candidate`, and neither is one that adds a file to a directory that the base
  has removed. Two sources that start at different commits of the base are `unknown` when what the base did since
  the first of them can hide a conflict: for example, it changed a file that the earlier one changes, and put it back. A commit source that is `baseRevision` itself is now
  `unknown`. The textual merge applies no `.gitattributes` and no merge driver.
- **A cancelled or timed-out Git analysis** returns `status: unknown` with
  `Git observation failed (<cause>); no relationship was determined`.
- **Path refusals name the field.** `... at /repository; expected the configured source root (sourceRoot in
  plugin-status)` or `... at /operations/<i>/source/path; expected the source root or a registered worktree root
  (worktreeRoots in plugin-status)`. The text is the same for a missing path and for one outside the roots.
- **A registered worktree that was deleted says so.** A worktree root of the registry with nothing there any more is
  answered `The registered worktree no longer exists at /operations/<i>/source/path; expected a worktree that
  exists: create it again, or remove it from the registry with plugin setup --prune-stale (plugin doctor prints the
  whole command)`, whether it was deleted before or after the connection started. Only a root that the registry
  lists is told apart, so the answer still says nothing of a path that nobody registered.
- **A working tree is asked for what Git does not compare.** An ignored file, an index entry marked assume-unchanged
  or skip-worktree (with its file there, deleted or renamed), a change that only the index holds (staged, then
  undone or deleted on disk), and a repository or worktree below the working tree are not changes of the source.
  When another source of the request changes such a path, the pair is `unknown` and never `independent-candidate`,
  its first reason names the cause and the remedy, and `sharedResources` holds the resource of the other source,
  which is the path. The reason does not say which of two working trees hides the path. A path that the other
  source holds in its index only (a mark, or a staged change that its files do not show) counts like a path it
  changes: two worktrees that hide one path in their indexes are answered the same way, and so is an ignored file
  or a nested repository of one worktree on such a path of the other. Ignored files of two worktrees are not
  compared with each other. A hidden file on a path that no other source changes is not looked at, so a build
  directory in every worktree changes no answer. A marked file that is not on disk, and a path that the commits or
  the index delete while the files hold it, make every pair of that worktree `unknown`, because a directory may have
  been renamed. Inside a directory that is ignored as a whole (`node_modules/`,
  `.claude/`), a path is hidden only when something is there on disk; no link is followed for that look, and a name
  in another letter case or normalization form where the path stops counts as there, on every file system (a
  directory with more than 100,000 entries is not compared name by name and counts as holding it). In a sparse
  checkout (`core.sparseCheckout` true and a pattern file of the worktree, `info/sparse-checkout` in its Git
  directory) a skip-worktree entry with no file is the normal state and is not counted, so a file deleted behind
  its mark there is not observed; the setting alone, left over or set for another worktree, is no sparse checkout.
  Stat settings of the repository (`core.trustctime`, `core.checkStat`) and its submodule ignore settings do not
  hide a change. Not observed: a change of the executable bit alone where `core.fileMode` is false, and a hidden
  file where nothing else writes. The hidden paths are listed once for each worktree, between its two observations,
  so ignored files that appear or go while agents work do not fail a call, and a mark or an ignore rule that is
  taken away in that moment shows as a change of the source (`Git source changed during observation; ask again when
  nothing writes to it`). One that is not there at that moment is not observed. Two
  worktrees that both have one submodule checked out, or one nested repository or unreadable directory on the same
  path, are `unknown`, or `conflicting` when both change one path: commit the work and ask about the commits. Cost: up to seven
  more Git commands for each worktree source, two more when a pair of it is independent until then, and time in Python that grows with the ignored names outside any
  ignored directory (about 0.3 s for 20,000 of them) and with nothing else: the names are indexed once, whatever the
  other sources change below an ignored directory. The index listing is read as a stream and only marked entries
  are kept, so the size of the index is no limit; a list of ignored names past 8 MB (about 200,000 ignored files
  outside any ignored directory) is answered `Git observation failed (output-limit)`.
- **A worktree in the middle of a merge, a rebase, a patch series, a cherry-pick, a revert or a bisect is
  never `independent-candidate`**: it is `unknown`, or `conflicting` or `ordered` where the paths or the history already show it, with a reason that says so and its remedy: finish the command or abort
  it, then ask again. A merge that is not committed has the merged commit as a parent to be, and a rebase that
  stopped has commits it has not replayed; no diff shows either. The state is read from what the command leaves in
  the Git directory of the worktree (`MERGE_HEAD`, `rebase-merge` and the like), so a history changed by other
  means is not told apart.
- **Sources that share history are ordered or `unknown`, never `independent-candidate`.** Every source is compared
  from `baseRevision`, so a branch made on another branch of the request, which undoes a change of it, shows no path
  in common with it. A source whose tip is the other's tip or one of the commits the other has past the base makes
  the pair `ordered`, first reason `One source commit is an ancestor of the other.`, constraint
  `serialize-or-isolate`; for a worktree the tip is its `HEAD`. The sentence also stands for two sources at one
  commit and for a worktree checked out on the commit source. The pair does not say which source is the earlier
  one: `resolvedSource` of the provenance gives the commit of each, and `git merge-base --is-ancestor <one>
  <other>` tells it. Its reasons do not include `Complete path-aware footprints are disjoint.`. Any other pair
  with a commit in common that the base does not hold (two branches on one unmerged commit, a commit made on the
  `HEAD` of a worktree) is `unknown` with its reason. One more Git command for each request, `git rev-list`, lists
  those commits, and two more ask whether the repository rewrites its history. With a grafts file or a replace ref,
  no pair of sources with commits past the base is `independent-candidate`: it has the reason `The Git history needed
  to compare a source with the base is incomplete.`, and it is `unknown` unless a conflict or a declared dependency
  gives it another class. In a shallow clone the same holds for a pair of which one source reaches a commit whose
  parents are missing, unless the history that is there already relates the two sources.
- **A Git analysis writes no index, and hides less.** No analysis writes the index of a working tree: each command reads
  a private copy. A setting that hides a submodule does not hide a change of it, in a branch, a working tree or the base.
  A name that is both a tag and a branch is refused: give `refs/heads/<name>`. A directory of a working tree that Git
  cannot open counts as hidden: the answer says so, with the path of the other source.
- **A checkout with a worktree inside it is answered.** The main checkout as a worktree source, with an untracked
  repository or worktree below it such as `.claude/worktrees/<name>`, was refused with no reason. That path is now
  one of those that Git does not read.
- **A worktree with no change yet is `unknown`**, with the reason `A working-tree source shows no change yet`, as a
  commit source that is `baseRevision` itself is. An empty footprint says nothing of the work that will be written.
- **A refusal of the Git adapter shows its reason** when the text is made of constants of the adapter, for example
  `changed file exceeds 8 MB`, and says what to do where it knows it. What Git printed is never passed on: such a failure is answered `Git observation
  failed; no relationship was determined`.
- **A worktree source of a repository that defines a hook in its own configuration (`hook.<name>.command` or `hook.command`) is refused**, as one with a
  `clean` or `process` filter: Git would start that program when it writes its index. Its commits are analysed.
- **Paths in too many nested directories are refused** with that reason, when the estimate of one index passes 500 MB. 100,000
  files 8 directories deep, in shared directories, took 131 and 166 MB in two layouts.
- **`launch` keeps only the absolute entries of `PATH`**, before it starts the first program and for all that it starts: a
  relative or empty entry could name a `git` that the opened repository carries. With none left it uses `/usr/bin:/bin`.
  On an unsupported platform it names the platform and the [Python installation](INSTALL.md).
- **Kind and argument refusals say what is accepted**: the three kinds, or the argument names of the tool. Names
  the caller sent are not echoed.
- **A malformed `aim` request names the place and the accepted form.** A missing `analysisInputVersion` is
  `invalid analysis input envelope at /; expected an object with exactly the properties ... (missing
  analysisInputVersion)`; a wrong one is `unsupported analysis input version at /analysisInputVersion; expected the
  constant 0.1.0-alpha`; a `units` or `git` request sent as `aim` is `the request has the form of kind units at /;
  expected kind units for this request, ...`; text is `the AIM request is a string`, and text that holds a JSON
  object or array is told so. One refusal names up to five structural errors, the first as before and each other
  after `; also:`: one for each field of a record, and across records. No value of the request is repeated.
- **A frame with a lone surrogate is answered.** A request written with half of a surrogate pair, as an escape or as
  bytes that are not UTF-8, gets the error `Invalid Request` for its id (`frame-malformed`) where it got no reply.
- **Read-only evidence no longer fills the inventory.** When the 128 artifacts or 32 MiB of a connection are
  used, the oldest evidence that can be produced again is removed to admit the next call: that of `analyze-work`
  and `analyze`, and that of `status` and `verify` except the newest of each per run. Reading removed evidence
  answers `Owned evidence expired`; repeat the call to produce it again. Three things are never removed: evidence
  of `prepare`, `execute` and `recover`, which belongs to a run; the evidence of a call that is still running; and
  the newest evidence of each workspace, which is the result it answered last. `inventory-full` is answered only
  when what is never removed leaves no room.
- **A full inventory still serves calls side by side.** Beside running calls, one more of the oldest removable
  artifacts goes for each call that is really running, so every running call has its place among the 128. A call
  that has stored its evidence and not returned yet still counts as running, so one more old artifact may go. When
  fewer artifacts can go than calls are running, nothing goes for them and the call waits its turn or is refused as
  below.
- **Evidence is not removed for the bytes that running calls reserve.** Each running call reserves 8 MiB. A call
  whose bytes would fit alone but not beside the running ones removes nothing for them: on the plugin it waits its
  turn, up to the 30 s queue limit, and on the portable server it is refused with `admission-busy` (`Evidence space
  is reserved by the active calls`); the same call fits when one of them has returned. So the plugin
  serves one call at a time once more than 8 MiB is stored, and the portable server once more than 16 MiB is; there,
  a fourth simultaneous call is admitted only while nothing is stored. A result delivered only as a reference should
  be read before later calls fill the inventory: about a hundred small results, or three of the 8 MiB maximum.
- **Refused frames are answered.** A JSON-RPC request that is nested too deep, repeats a member, holds a
  non-finite number or exceeds 1 MiB gets an error reply for its `id`: code `-32600` (Invalid Request), a message
  that says why, and the cause in `data` (`frame-too-deep`, `frame-duplicate-member`, `frame-non-finite-number` or
  `frame-too-large`). Before the handshake the reply is the SDK's `-32602`. A frame over 1 MiB is read to its
  newline (up to 16 MiB) and dropped, and the server keeps serving; the `id` of such a frame is read only when it
  is the first member, the member after `jsonrpc`, or the last one. A frame whose `id` cannot be read, or is not a
  number or a short printable string, still gets no reply, and neither does an oversize frame that starts as a
  response does (`result` or `error` before any `method`).
- **Skill name.** The plugin's `analyze-work` description and the `units` refusal name the skill `analyze`, as the
  plugin packages it. The portable server keeps `agent-braid-analyze`. The plugin description therefore differs by
  that word from the text SPEC-079 measured.

### Release notes for 0.1.0-alpha.8

Release notes for the plugin release that ships SPEC-069, version `0.1.0-alpha.8`
(SPEC-069 T012), published on 2026-11-13 as tag `agent-braid--v0.1.0-alpha.8` after the
owner's explicit yes ([release record](../../specs/069-aim-request-authoring/release-acceptance-alpha8.md),
[`evidence/release-alpha8.json`](../../specs/069-aim-request-authoring/evidence/release-alpha8.json)).

> **Version 0.1.0-alpha.8: `analyze-work` request authoring (SPEC-069), closes #1080.**
> Adds no registry migration.
>
> - **New `units` kind.** `analyze-work` now accepts `kind` `units`. List units with
>   an `id`, optional `dependencies` and `effects` of `{kind, resource}`, where
>   `resource` is a workspace-relative path. Agent Braid builds the AIM records,
>   always records coverage as `partial`, and returns the report with the
>   constructed AIM request, which can be sent again with `kind` `aim`.
> - **Schema in the tool definition (#1080).** The `analyze-work` input schema now
>   declares each request form instead of only `object | array`. It was observed
>   exposed to the model, with `request` received as a JSON object, in Claude Code
>   2.1.311, Codex 0.167.0-alpha.4.1 and OpenCode 2.1.4 (macOS).
> - **Analyze skill guidance.** The packaged analyze skill gives one checked example
>   per kind. It supersedes the interim guidance of PR #1099, which described the AIM
>   envelope in the tool description and gave a complete AIM example in the skill
>   because hosts had to guess the request shape. That guidance stays valid for
>   `kind` `aim`; `units` is the simpler path for simple requests.
> - **Nothing else changes for existing kinds.** The `aim` and `git` kinds, their
>   reports and `analysisId` are unchanged, except for the label below.
> - **Refusals** name a JSON Pointer and the expected form, or a fixed code for
>   semantic errors. They never echo request values.
> - **Declared-not-observed label.** `independent-candidate` pairs backed only by
>   declared evidence carry `completenessBasis: "declared-not-observed"`. Because
>   `analysisId` digests the whole report, it changes for those reports.
> - **Accepted requests.** All 103 recorded `aim` requests that alpha.7 accepted are
>   still accepted, with an identical report apart from that label. The 214 it
>   refused are still refused.
> - **Schema notes.** The published AIM and git request schemas now state with
>   `pattern: "\S"` the blank strings the runtime already refused. The new
>   `analysis-input` schema describes the envelope, a single record and a nonempty
>   array. No contract version changes; `units` adds its own request version
>   `0.1.0-alpha`.
> - **Shadow episodes.** System One shadow episodes use `analysisKind` `units` for
>   these calls.
> - **Activity viewer (bundled CLI, SPEC-061 VIS.1d).** `view serve` adds a dashboard,
>   a live Loom, a plan map, Explore 3D, an audit view and four-state evidence;
>   `view open` opens the viewer in another browser. `view serve --telemetry local`
>   is a new opt-in (default off) that counts viewer use by calls only
>   ([viewer guide](VIEWER.md#usage-telemetry)). Telemetry exports are now batch v3;
>   all earlier batch versions still merge.
> - **Braid Lightning consent (experimental, default off).** `plugin setup --lightning
>   lab|off` records consent for the Braid Lightning optimization laboratory, and the
>   bundled CLI gains `lightning init|validate|status|purge|run|report`. The MCP server
>   never starts a run and nothing is promoted without a human decision. The setup
>   skill describes it only when the user asks.
> - **No build paths in the package.** The bundled runtime no longer ships the unused
>   console scripts in `site-packages/bin` or the `direct_url.json` of the Agent Braid
>   wheel. In earlier versions both carried the builder's local paths. The plugin
>   starts only through `launch`, so nothing that worked before changes. The build now
>   stops if a packaged file contains the checkout, build folder or build environment
>   path (`tests/test_native_plugin_build.py`).
>
> **Limits.**
>
> - **Measured host validity, D4 not met.** In held-out runs, Claude Code made 27/30
>   valid requests at first attempt, OpenCode 27/30 and Codex 24/30 (Codex valid on
>   7 of 10 prompts). This is below the project's own target (at least 8/10 prompts at
>   first attempt and 10/10 within one retry, per host), which no host meets. The owner
>   accepted it as a documented deviation on 2026-11-12; it is not a pass.
> - **HELD-04.** One held-out prompt failed every trial on every host: the unit that
>   writes `docs/api.md` also declares a `read` of `src/db.py`, which the scorer does
>   not expect. Whether the guidance, the prompt or the scoring rule causes it is not
>   established.
> - **Schema delivery is one observation.** The T005 probe is one session per host and
>   arm on macOS, an observation and not a sample. Linux and other host versions were
>   not probed.
> - **Platforms.** Windows path semantics are tested for normalization only.
>
> **Rollback.** Reinstall `0.1.0-alpha.7` from tag `agent-braid--v0.1.0-alpha.7`.
> It refuses a saved `units` request with `analyze-work refused: Unsupported
> analysis kind`. A saved `constructedRequest` still replays through `kind` `aim`
> there, and saved `aim` and `git` requests are unaffected. If you recorded Braid
> Lightning consent, apply `plugin setup --lightning off` first: alpha.7 refuses a
> registry that records it. Alpha.7 cannot merge a v3 telemetry batch exported by
> alpha.8.

Sources for the notes:

- `units`, the #1099 transition, shadow and Windows: the T014 text in
  [compatibility.md](../../specs/069-aim-request-authoring/compatibility.md#release-note-text-replacing-the-interim-guidance-of-pr-1099)
  ([`evidence/procedure_014.json`](../../specs/069-aim-request-authoring/evidence/procedure_014.json)).
- Schema notes and rollback: T009
  ([`evidence/procedure_009.json`](../../specs/069-aim-request-authoring/evidence/procedure_009.json),
  [`evidence/alpha7-replay.json`](../../specs/069-aim-request-authoring/evidence/alpha7-replay.json)).
- Refusals: T007
  ([`evidence/procedure_007.json`](../../specs/069-aim-request-authoring/evidence/procedure_007.json)).
- Label: T015. Schema delivery: T005. Measured validity, D4 and HELD-04: T010.
- Viewer: SPEC-061 VIS.1d (#1086, #1094, #1095, #1098). Braid Lightning consent: SPEC-070
  BL.0 (#1164); its registry check is in `agent_braid/plugin_registry.py`.

## Storage, updates and removal

Both hosts share Agent Braid's registry and results outside plugin caches:

- macOS: `~/Library/Application Support/AgentBraid`.
- Linux: `$XDG_DATA_HOME/agent-braid`, or `~/.local/share/agent-braid` when that variable is unset, empty or not absolute.
- Override: `AGENT_BRAID_HOME`, which must be an absolute path, or an explicit `plugin ... --home PATH`.
  A native host must forward custom environment variables to its MCP process
  for an environment override to take effect there; inspect the returned
  `registryHome` instead of assuming a shell variable survived host filtering.
  After `0.1.0-alpha.10` the variable also moves [local telemetry](TELEMETRY.md#which-store-a-command-uses); `--home` does not.

The home and registry are private, owned paths. Each workspace has a stable ID,
explicit canonical source root and its own fixed result root. No global active
repository or implicit filesystem permission is introduced. Removing a workspace
only changes the registry; source files and results survive.

Use each host's native plugin update and uninstall commands or UI. Removing the
plugin turns it off and unregisters it. Claude Code can leave its files in the plugin cache
([how to remove them](../pilot/EXAMPLES.md#after-you-leave)). Shared Agent Braid configuration and results
remain for reinstall/migration. Inspect `codex plugin --help`,
`claude plugin --help` and `opencode plugin --help` for commands supported by your
exact host version. OpenCode's own cache behavior is described in the OpenCode section above.

### Delete all local data

From `0.1.0-alpha.10`. For `0.1.0-alpha.9`, use the manual steps that the
[data note](DATA_AND_LICENSE_NOTE.md#4-known-defects-of-alpha9) links. Close every session that uses Agent Braid, and run
it **before** you uninstall the plugin, because the command is part of the plugin. The first line shows only the list. The second shows it, asks one
question and then deletes:

```sh
"/installed/plugin/launch" plugin delete-data --dry-run
"/installed/plugin/launch" plugin delete-data
```

`--yes` deletes without the question. The deletion cannot be undone. The list always has everything: what goes, what stays
and what blocks the deletion.

| Data | Deleted |
|---|---|
| Registry with its backup copy: repositories, worktrees, consents, execution settings; and the owner decisions on System One (`system-one-promotion.json`) | yes |
| Results: analysis reports and execution runs of every repository | yes |
| Local telemetry and the tokens of the activity viewer | yes. After `0.1.0-alpha.10`, when `AGENT_BRAID_HOME` or `--home` selects a home that is not the default one, only the telemetry in that home goes. The telemetry written without the variable, also by a server started with `--home`, and the viewer tokens are listed and stay: they go with the default home. To delete that home with everything in it, run the command without the variable and without `--home` |
| The record of the companion (`notify/notices.log` and its rotation files), if there is one | yes |
| Temporary directories that a stopped check of the companion left (`agent-braid-hook-check-*` in the system temporary directory) | yes, when they are older than 10 minutes and in no registered repository; any other is listed and stays, and so are all of them when the registry cannot be read. Registered means in the registry of the home that is deleted: a repository that only another home has does not count. After `0.1.0-alpha.10`, they go only with the default home; for any other home they are listed and stay, because the temporary directory is one for all homes |
| Temporary directories that a killed analysis left, maybe with repository content (`agent-braid-merge-*`, `agent-braid-analysis-*`, `agent-braid-index-*` with a copy of the index, and `agent-braid-config-*` in the system temporary directory) | after `0.1.0-alpha.10`: yes, with the same conditions as the line above, and any that holds something else than files of this user is listed and stays. In `0.1.0-alpha.10`: no, and not listed: delete them by hand |
| The settings of the companion, in the directory of its record | no: without them, a companion that you turned off would be on again |
| Laboratory stores: System One shadow, harness spans, Braid Lightning | only with `--include system-one`, `--include otel-spans` or `--include lightning`. System One has one place for the user, so it goes whatever home is selected. After `0.1.0-alpha.10`, the spans follow the rule of the telemetry above |
| Execution grant stores, forecasting state, receipts of the capture laboratory (`~/.agent-braid`) and another Agent Braid home | no: listed with their paths when they are found |
| `.DS_Store` files that macOS Finder left in these directories | with their directory: listed, and deleted or kept as it is |
| Your repositories, files that you exported, receipts of an old Python installation | no |
| The plugin, and the caches, logs and transcripts of the host | no: the host owns them |

- **It deletes only what it listed.** A symbolic link, a file of another user, a path that cannot be read or a name that
  Agent Braid does not write in one of these directories blocks the whole deletion. The status is then `blocked`, and the
  list and `blockers` have every such path with its reason. The dry run ends with exit status 0; without `--dry-run` the
  command asks nothing, deletes nothing and ends with 2. Look at each path, move or remove it, and run the command again.
  Inside one analysis or run directory of the results, every regular file counts as a result.
- **After `0.1.0-alpha.10`, a directory that other users can write** also blocks the deletion, unless a directory above it keeps
  them out: they could have changed what is in it. Each file is removed relative to the open directory that was listed, so
  a directory that somebody exchanges after the list is shown loses nothing.
- **It refuses while Agent Braid is writing,** or when the data changed after the list was shown.
- **If a file cannot be removed,** the answer is `incomplete` with the paths in `remaining` and exit status 1. The registry
  goes first, so no consent stays configured. Run the command again after you solve the cause.

Then remove the plugin with the host's own commands. The output has them in `removePlugin`:

```sh
claude plugin uninstall agent-braid@agent-braid --scope user && claude plugin marketplace remove agent-braid
codex plugin remove agent-braid@agent-braid
opencode plugin remove '<the exact source in its configuration>'
```

### Legacy Python installation

For a legacy Python installation, setup offers receipt discovery and an explicit
migration preview:

```sh
"/installed/plugin/launch" plugin legacy --host codex
"/installed/plugin/launch" plugin legacy --host codex --receipt /absolute/receipt.json
# Repeat with --apply --preview-digest DIGEST only after inspecting the preview.
```

Legacy removal delegates to the existing receipt-owned lifecycle. Matching owned
entries/skills are removed; modified/shared bytes and results are retained and
reported. Registration in the new plugin is a separate preview. Unreceipted
configuration is not adopted. Existing Python environments can remain installed.

## Check a release before you install it

**For versions after `0.1.0-alpha.10`.** That version and the earlier ones have no attestation, and the check fails for them.

Each release has two files: the source archive, and an inventory with the SHA-256 of every file of the tag. The
[plugin build workflow](../../.github/workflows/plugin-build.yml) attests both: GitHub signs that this workflow of this repository made them from one commit.
The commands below verify that statement, and then compare the tag with the inventory.

You need Git, `shasum`, `bash` and the [GitHub CLI](https://cli.github.com/) with a login of any account (2.108 has these options; older versions were not looked at). Put this in a file, in a new empty
directory, with the version and the source commit, and run it with `bash`.

**Take the source commit from `develop`, not from the release page.** Whoever can write to the repository can change the page, but `develop` changes only by a pull request. The
[list of releases](plugin-releases.json) has the `sourceCommit` of each attested release and the path of its acceptance record, which names the same commit. This prints the entry:

```sh
gh api 'repos/jayanez/agent-braid/contents/docs/tooling/plugin-releases.json?ref=develop' -H 'Accept: application/vnd.github.raw' \
  --jq '.attested[] | select(.version == "<version>")'
```

If the release page, the list and the record do not name one commit, or the entry has `withdrawn`, do not install the release. If the list has no entry, there is only the release page, and the check
proves less: that the files were built from the commit that the page names.

<!-- step: check-release -->
```sh
set -euo pipefail
VERSION=<version, such as 0.1.0-alpha.11>
SOURCE=<source commit, 40 characters>
REPO=jayanez/agent-braid
INVENTORY=agent-braid-$VERSION-files.sha256
ARCHIVE=agent-braid-$VERSION-source.tar.gz
gh release download "agent-braid--v$VERSION" --repo "$REPO" --pattern "$INVENTORY" --pattern "$ARCHIVE"
for FILE in "$INVENTORY" "$ARCHIVE"; do
  gh attestation verify "$FILE" --repo "$REPO" --signer-workflow "$REPO/.github/workflows/plugin-build.yml" \
    --source-ref refs/heads/develop --source-digest "$SOURCE" --deny-self-hosted-runners
done
git -c advice.detachedHead=false clone -q --depth 1 --branch "agent-braid--v$VERSION" "https://github.com/$REPO.git" package
(cd package && find . -path ./.git -prune -o ! -type d -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256) | diff "$INVENTORY" -
grep -q "\"sourceCommit\": \"$SOURCE\"" package/plugins/agent-braid/provenance.json
grep -qxF "  \"version\": \"$VERSION\"," package/plugins/agent-braid/provenance.json
echo 'the tag is what the workflow attested'
```

Only the last line means that it passed. A changed, missing or added file is shown by `diff`; a changed inventory or archive, or another commit, is refused by `gh`.
When the package says another version than the release, as an older build under a new name does, it stops without a message.
Afterwards `package/plugins/agent-braid/launch plugin doctor` also compares the executable bits.

**What it does not prove.**

- It is not a signature of the owner. It says which workflow and which commit made the files, not that a person approved them or that the code is good.
  Whoever controls the repository can have other files attested, from another commit.
- It does not say that this build is the one that was chosen for the release. Every build on `develop` is attested, also several commits with the same version, and
  each commit in three variants: without the [notices companion](#notices-companion-experimental-unreleased), with its inbox only, and with all of it. The check does not say
  which variant a release has; `scripts/check_notices_release.py` does.
- Your host does not do this check, and it downloads the package again. `plugin-dist`, which the default installation follows, is a branch that the host
  reads without verifying and that can move. A [daily workflow](RELEASE_RUNBOOK.md#the-watch-of-plugin-dist) compares it with the attested releases, which notices a change afterwards
  and prevents none. To install exactly what you checked, give your host the absolute path of `package` as the marketplace, without `--ref`.
  An installation from a directory gets no updates from GitHub.
- It trusts GitHub, which runs the workflow and keeps the attestation.

## Build a local distribution (maintainers)

Use an isolated **Python 3.12** environment with the hash-locked build tools, a clean
source commit and an output outside the checkout:

```sh
.venv/bin/python -m pip install --require-hashes -r requirements-build.txt
.venv/bin/python scripts/build_native_plugin.py \
  --output /absolute/private/plugin-candidate --cache /absolute/private/runtime-cache
```

The build downloads only pinned runtime archives and hash-locked wheels. It emits
both host catalogs, one plugin with both runtime targets, a complete file
inventory and dependency/license metadata, with a list of the components in CycloneDX JSON (`sbom.cdx.json`). Build
outputs and executables belong in a dedicated reviewed distribution branch with
versioned tags, never in development branches. `--allow-dirty` explicitly labels
an engineering artifact and cannot establish clean release provenance. How a build becomes
a published tag is in the [release runbook](RELEASE_RUNBOOK.md). The clean
check does not list files that Git ignores, so the skills, the workflows, the
companion and the licence texts are copied from tracked regular files only: an
ignored file in a source directory is not packaged, and a tracked link stops the
build. The wheel is built from the source archive below, so an old `build/lib` of the checkout does not enter it.

**The source archive is beside the package, not in it** (from the first build after `0.1.0-alpha.10`,
[decision of 2026-12-29](../development/plans/beta-package-split-20261228.md)). The build writes
`agent-braid-<version>-source.tar.gz`, with the tracked files of the source commit, into the directory of `--output` with
`-source` after its name. `correspondingSource` in `provenance.json` has its SHA-256 and its address in the release of the
same version, and the README of the package gives the address and the source commit. The build stops when the README has not both.

**Each runtime has one copy of the interpreter,** `bin/python3.12`. `bin/python`, `bin/python3` and `lib/libpython3*` stay out, and the
build stops if one comes back.

The package has a list of the [libraries inside the Python runtimes](../development/THIRD_PARTY.md#libraries-inside-the-python-runtimes-of-the-plugin)
and of the Rust crates inside the wheels, with their license texts, in `LICENSES/runtime`. The build stops when a library or a
crate has no text there, or when a text is not the one of the list. `sbom.cdx.json` is made from the same lists. The build leaves out the parts of the
runtime that nothing uses: Tcl/Tk with `tkinter`, IDLE and `turtle`, `_dbm` and `ensurepip`.

`--include-notices` adds the experimental [notices companion](#notices-companion-experimental-unreleased) as a second
plugin, `plugins/agent-braid-notify`, with its own inventory and a second entry in the Claude Code catalog. The bytes of
`plugins/agent-braid` are the same with and without it. `--include-notices inbox` adds the same companion without the notice
and the end-of-turn report: H1 and H2 are not in its `hooks/hooks.json`, and its description and README say so.

The command prints `treeSha256`, one digest over every path, content hash and executable
bit of the build. Two builds of one commit with the same interpreter build must print the
same value; `provenance.json` records the compiler string of the build interpreter, so
builds made on macOS and on Linux differ in that file and in the inventory that hashes it.
The build refuses an output that contains the builder's home, checkout or
output path. On a CI runner set `HOME` to a temporary directory, because upstream runtime
files contain the runner's own home path. The
[plugin build workflow](../../.github/workflows/plugin-build.yml) builds twice on macOS arm64
and Linux x86_64, compares the digests and the source archives, and uploads the build with its source archive beside it. It does so for each of the three
variants of the notices companion: `none`, `inbox` and `full`. It publishes nothing. On `develop` it also attests the inventory and the source archive of the Linux
builds, for the [check of a release](#check-a-release-before-you-install-it).

The candidate for a publication is one artifact, `agent-braid-plugin-ubuntu-24.04-VARIANT`, uploaded by
the run of that workflow on the release commit and kept there for 14 days. It carries both
runtimes, and its `treeSha256` is in the summary of the run. Every platform is qualified on those
bytes, and the publication must use them: compare the digest again when you publish. A build made
with another interpreter build, for example on macOS, has another digest.

`scripts/qualify_beta_candidate.py` checks one exact build, given by its path, its `treeSha256` and its source archive,
in isolated profiles, and writes one JSON record: installation, registration, analyses, parallel
and long calls, update from the published version, rollback and data deletion. The data is compared
after each change of version and again after that version was used. A check that did not run is
`not-run` with its reason and is never counted as passed. Its `--help` lists the parameters, and
the first lines of the file give the exit statuses and the limits.

Four of its checks start a model session of Claude Code, and they are off unless you add
`--run-host-sessions`. One complete run spends exactly 4 sessions of the subscription; the plan has
12, for three runs. They use the route of the seeded measurement, so they also need `--ledger` (the
session ledger of the plan), `--preflight` (the receipt that confirmed the route) and a copy of the
installed host. When an analysis comes back without the result of the server, no other session
starts, because the host may have answered in its place. Add `--list` to see what a command would run: it starts and writes nothing. Do not
run the script inside another sandbox; on macOS it refuses. Without a signed-in host, for example on
a Linux runner, the four checks are `not-run`.

The manual [qualification workflow](../../.github/workflows/plugin-qualification.yml) runs the
checks that need no host on macOS arm64 and Linux x86_64. Give it the number of the run, the variant
and the digest of the candidate: other bytes fail. Without them each platform builds the commit for
itself, and the record says that this build is not the candidate. Each platform updates from each published version in the
list `baseline` of the workflow, now alpha.9 and alpha.10, and the name of the record has that version. The version of the build itself
is left out, or fails for a candidate. With the input `host` set to
`claude-code`, the Linux job also installs, updates, goes back and uninstalls with the command line of
Claude Code, in the version that the workflow pins by its checksum. That uses no login, no secret and no session, and the
name of its record ends with `-claude-code`. For a local run with a host,
take the same artifact, and give its digest and the number of its run:

```sh
gh run download RUN_ID --repo jayanez/agent-braid --name agent-braid-plugin-ubuntu-24.04-VARIANT
tar -xzf agent-braid-plugin.tar.gz
python3 scripts/qualify_beta_candidate.py --build "$PWD/build" --build-sha256 DIGEST \
  --source-archive "$PWD/build-source/agent-braid-VERSION-source.tar.gz" --candidate-run RUN_ID ...
```

`scripts/check_notices_release.py` is the release check of the notices companion (SPEC-094 T015). Run it on the same bytes, before
you publish, and name the variant that the release is meant to have:

| Variant | The build has | Also needed |
|---|---|---|
| `none` | no companion | no pilot text names `--with-notices` |
| `inbox` | a companion that registers only the inbox events | release notes in which a line begins with "No notice is sent because" and the reason |
| `full` | a companion that also checks for conflicts | `--measurement` and `--ledger`: the work directory and the session ledger of the [seeded measurement](../../specs/094-companion-notices/measurement-protocol.md) of exactly these two plugins |

```sh
python3 scripts/check_notices_release.py agent-braid-plugin.tar.gz --variant none
```

It ends with 64 and the reason when the build has another variant, a catalog that names another place than these plugins, a hook
outside the closed table, a `braid-gate` command, or a companion that does not say that it is experimental. For `full` it computes
the answer of the measurement from the results themselves and takes no printed summary. It prints the `treeSha256`, which must be the one that was qualified. It does
not replace the reviews and host observations that SPEC-094 asks for.

Use the resulting absolute catalog path with the commands above, omitting `--ref`
for local directories. Installed diagnostics verify file inventory and executable
modes; that detects drift, not publisher authenticity. [Check the release](#check-a-release-before-you-install-it)
before installing. See [submission readiness](plugin-submissions/README.md)
for official ecosystem constraints and [SPEC-046](../../specs/046-native-ai-plugins/spec.md)
for requirements, validation boundaries and remaining acceptance.


For offline reproduction, run `scripts/reproduce_native_plugin.py` using the
candidate's bundled Python with an explicit new state root, output and, for the native host
controls, native host executable paths. The build workflow runs it without a host on both systems. The script restricts PATH to Git and shell utilities,
creates disposable host profiles, runs actual native install/reinstall/remove and
Claude component inventory, then exercises both MCP protocols and simultaneous
workspace connections. It never starts a model/provider session. Linux container
observations must be labelled as such; they do not establish physical Linux or
interactive host acceptance. Record source, inventory/provenance hashes, exact
host versions and retained state. A version-changing native upgrade remains a
separate release test; repeating installation cannot substitute for it.


The generated Git marketplace includes a root `.gitattributes` that preserves
runtime/wheel bytes without text or filter conversion. All bundled Python sources
are precompiled with checked-hash caches; this keeps the complete inventory stable
when an existing core subprocess invokes the interpreter after relocation. Test
the committed distribution via a new Git clone, not only the build directory.
For container reproduction, the disposable plugin-cache filesystem must allow
execution (for example `--tmpfs /tmp:rw,exec,mode=1777`); a noexec mount should
refuse native MCP startup and must not be reported as plugin acceptance.

The alpha.2 release candidate materializes validated, contained CPython aliases
before inventory creation so native host caches retain every required file.
Reproduction checks `doctor` in each host's actual installed cache as well as in
the source package. See the [current release acceptance record](../../specs/046-native-ai-plugins/release-acceptance.md)
for both native interactive journeys, the version-changing update and clean
public Git/curl installation. The historical expired Claude login was resolved
through native login before publication; no API fallback was used.
