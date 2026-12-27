<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Administrator guide for the pilot

For IT and security. It covers `0.1.0-alpha.10` with Claude Code on macOS arm64 and Linux x86_64. The product is an alpha of a
personal open-source project: no support contract, no service level, no independent validation.

Three marks say how far each statement was checked:

- **Observed:** run on 2026-12-27 with the published `0.1.0-alpha.10`, installed from its tag, on macOS arm64 and without a session of Claude Code
  ([what was run](README.md#what-was-run)). Where the text names Linux or the **pilot build**, it was run on
  [that build](README.md#the-checks-of-the-pilot-build), which has the same files.
- **Tried on a runner:** run with the published `0.1.0-alpha.10` on a disposable Linux machine, without a login and without a session.
  Only for the [managed settings](#managed-settings).
- **Documented:** read in the Claude Code documentation on 2026-12-24 and 2026-12-25, not tried.

## Processes

- Claude Code starts one process for each session: `launch plugin serve`, which runs the Python that is inside the plugin. It
  runs as the user and talks to Claude Code through standard input and output.
- Observed on an idle server: one process, no child process, no network socket, 57 to 72 MiB of memory in ten starts.
- During an analysis it starts `git`, version 2.31 or later ([an older one](#git-versions) is not safe here). It ignores the user's Git configuration, except for the place of the ignore file, and hooks and
  `core.fsmonitor`. It does not fetch missing objects, and it refuses uncommitted work when the repository itself configures a
  `clean` or `process` filter or defines a hook in its configuration (`hook.<name>.command` or `hook.command`). No program that the repository's own configuration names is started for committed work, and a registered
  directory is analysed only when its Git data is its own ([the rule](../tooling/NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is)). The separate
  command `agent-braid check-ownership`, which the pilot does not use, runs `git` with the user's own configuration. To compare commits, it merges them in a temporary repository outside yours ([what is stored](#what-is-stored)).
- There is no daemon, no login item and no hook. The release has one plugin. An experimental second one, with hooks, exists in the
  source and is **not in this release** ([why](README.md#no-automatic-notices)), so Agent Braid sends no automatic notice.
- The code of that second plugin's checks is in the package, as the commands `hook-check` and `notices`. Nothing in this release calls
  `hook-check`, and `notices` only shows or changes settings for a plugin that is not there. `notices --status` answers `"mode": "warn"` and
  `"inbox": "on"` by default; in this release that sends nothing.
- The package also contains laboratory commands. Nothing starts them unless somebody runs them. Execution of work is off after
  registration and needs a grant that an operator writes. The pilot uses none of this.

## Files

| Where | What |
|---|---|
| `~/.claude/plugins/` | the plugin and a copy of its marketplace, managed by Claude Code (documented). Observed: 538 MiB for the marketplace copy, with its Git objects, and 381 MiB for the plugin. The plugin files stay after `claude plugin uninstall` ([how to remove them](EXAMPLES.md#after-you-leave)) |
| the [data directories](#what-is-stored) | the registry and the reports |
| `mcp-logs-plugin-agent-braid-agent-braid/` of each project, in `~/Library/Caches/claude-cli-nodejs/` or `~/.cache/claude-cli-nodejs/` | the logs that Claude Code writes about this plugin. Only read, by the packaged skill `telemetry-audit`, whose answer goes to the model ([details](../tooling/DATA_AND_LICENSE_NOTE.md#1-what-runs)) |

An analysis changes no file of your work, no commit, no branch and no index: it reads a private copy of the index. Observed: `git status` was the
same before and after. Inside `.git`, Git can update the date of an object file, or of a shared index file where the index is split.

**Register only repositories that you cloned or made.** A directory that came with its own `.git`, such as an archive or a shared folder, has a
configuration that somebody else wrote. Agent Braid refuses or turns off the programs that we know such a configuration can start.

### Git versions

What Agent Braid turns off depends on the version of Git, and it does not refuse an old one. `git --version` shows yours, and so does `plugin doctor`, which says `ok` for any version.

- **2.45 or later:** all of the above holds. We ran it with 2.54 on macOS and 2.56 on Linux.
- **2.31 to 2.44, such as the Git of Ubuntu 24.04 (2.43) and Debian 12 (2.39):** `analyze` and `prepare` (not `analyze-work`) can start the program that the configuration names to fetch a missing object.
- **Older than 2.31: do not use it with Agent Braid.** That Git does not know the variables that turn off `core.fsmonitor` and hooks, so an
  analysis can start those of the repository. Seen in a simulation with a newer Git; no old Git was tried.

### Variables that stop the server

If the user's shell sets `OTEL_PROPAGATORS` to a propagator that the package does not have, such as `b3`, or sets `OTEL_PYTHON_TRACER_PROVIDER`, and the variable reaches the server,
the server ends at its start, while `plugin doctor` says `ok`. Claude Code 2.1.358 did not pass them on: with each of them set, `claude mcp list` showed the server as
connected (observed; not tried in a session). If your version shows it as failed, start Claude Code without these two variables.

## Network

- **For registration, diagnosis and analysis: none.** Observed: they worked with all network access denied by the macOS sandbox, and
  the server answered analyses in the same condition. The optional activity viewer listens on the loopback address only. The
  laboratory command `agent-braid lightning run` starts sessions of Claude Code; it needs its own opt-in, and the pilot does not use it.
- **At installation and updates:** `raw.githubusercontent.com` for `install.sh`, and `github.com` for
  the clone that Claude Code makes. The installer itself fetches nothing else. Observed through a proxy that wrote down host names: the `claude` commands that it runs, and the
  ones of an update, also connect to `api.anthropic.com`. With `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` the update did not. The Python runtimes are inside the package.
- **The installer is not in the release tag.** The tag holds only the built package (checked on the tag), so
  `install.sh` cannot be fetched at `agent-braid--v0.1.0-alpha.10`. The guide fetches it at `10c36e9f445d19c93b0fae83f3f86e82452053f9`, the full source commit of the release
  (`sourceCommit` in the `provenance.json` of the tag), and not from the `develop` branch, which moves.
- **Claude Code itself** sends the answers of the tools to the model provider that it is configured with. Those answers can hold the
  names of files and work items and full local paths, which can include the user name of the machine.

## What is stored

Observed on macOS; the Linux paths were read in the code.

| Data | macOS | Linux |
|---|---|---|
| Registry: paths of the registered repositories and worktrees, options, one backup copy | `~/Library/Application Support/AgentBraid/` | `$XDG_DATA_HOME/agent-braid/`, or `~/.local/share/agent-braid/` |
| Reports: names of work items, paths of changed files inside the repository, and digests. The commit IDs are in the answers; a report has one only if the request used it as a name | `results/` in that directory | the same |
| Usage counts, only if the user turns them on | `~/.local/share/agent-braid/telemetry/` | the same |
| Access tokens of the activity viewer, only if the user starts it | `~/.local/share/agent-braid-view/` | the same, or `$XDG_RUNTIME_DIR/agent-braid-view/` |

`XDG_DATA_HOME` counts only if it is an absolute path. `AGENT_BRAID_HOME` moves the registry and the reports; a relative path in it is
refused: the server then serves no repository, and its `plugin-status` says what to correct.

- **Contents of files are not in the stored reports.** Observed: after the example analyses, no text from the changed files and no
  commit message was in the stored files. File and branch names can still be sensitive.
- **During an analysis of commits,** merged file content is in the system temporary directory. It is deleted at the end, but an
  analysis that is killed leaves it there.
- **Protection.** Observed: files are readable only by the user (mode `600`), in directories with mode `700`. Agent Braid does not
  encrypt them.
- **Retention.** Reports are pruned after 30 days, or above 64 MiB or 1,500 copies. This happens only when a new report is
  written, so an unused repository keeps its reports. Usage counts keep 30 dates.
- **Deletion.** `plugin delete-data` lists the data of the table, asks once and deletes it. Add `--dry-run` to see only the list.
  Run it before the plugin is removed: removing the plugin does not delete this data. A file that Agent Braid did not write blocks
  the whole deletion, and the command says which one. **Except inside one analysis directory of the results:** there every file counts as a
  result and is deleted too, so keep no file of yours there.
- **Not covered by the deletion:**
  - transcripts and logs of Claude Code, and files that the user exported;
  - what a killed analysis left in the system temporary directory, maybe with repository content: directories `agent-braid-merge-*`,
    `agent-braid-analysis-*`, `agent-braid-index-*` (a copy of the index, with the names of all files) and
    `agent-braid-config-*`. The command does not list them; delete them by hand;
  - the stores of the laboratory features, unless you add `--include system-one`, `--include otel-spans` or `--include lightning`.
    These features are off, so a pilot user who turns nothing on has no such store;
  - execution grants, forecasting state, receipts of the capture laboratory and another Agent Braid home: listed as kept when they
    are found;
  - receipts of an old Python installation;
  - the settings that the command `notices` writes, if somebody ran it.

One repository can be taken out without the rest. Its reports stay until `delete-data`. The first `workspaces` line shows the workspace IDs. The
second shows the change and its `previewDigest`, which the third one needs:

```sh
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch
"$AB" plugin workspaces
"$AB" plugin workspaces --remove ID
"$AB" plugin workspaces --remove ID --apply --preview-digest DIGEST
```

## Managed settings

**Tried on a runner:** the files and results of this section, on 2026-12-27 with Claude Code 2.1.358 on Ubuntu 24.04 x86_64
([run](https://github.com/jayanez/agent-braid/actions/runs/52153145540), [script](../../scripts/try_managed_settings.py)). The script
takes the examples from this page and fails when a result differs. It used the published
`0.1.0-alpha.10`. It had no login and started no session, so some things [were not seen](#not-seen-without-a-session). The
statements outside the table that it also checks have the word "checked". What has the word "documented" was only read. Test your own
file on one machine first. Files:
`/Library/Application Support/ClaudeCode/managed-settings.json` on macOS (not tried) and `/etc/claude-code/managed-settings.json` on Linux.

**Allow only this marketplace, at one version.** The address and the tag must match exactly, so a different tag is refused. Add your
other marketplaces to the list, because the list blocks everything that it does not name.

<!-- managed: allow -->
```json
{
  "strictKnownMarketplaces": [
    {"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "agent-braid--v0.1.0-alpha.10"}
  ]
}
```

When you change the tag in this list, the plugin that a user installed from the old tag stops loading. The user then removes the old
marketplace and installs from the new tag (these last steps were not tried under managed settings).

**Install it for the users** (optional). Each user still registers their own repositories. A user cannot turn the plugin off, which does
not fit a voluntary pilot. Claude Code installs it when a session starts (documented). Until then
`claude plugin install agent-braid@agent-braid` fails, because the marketplace is declared and not yet added. (Checked.)

<!-- managed: install -->
```json
{
  "extraKnownMarketplaces": {
    "agent-braid": {
      "source": {"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "agent-braid--v0.1.0-alpha.10"},
      "autoUpdate": false
    }
  },
  "enabledPlugins": {"agent-braid@agent-braid": true}
}
```

**Block it.**

<!-- managed: block -->
```json
{"enabledPlugins": {"agent-braid@agent-braid": false}}
```

**Allow its server,** only if you have a list of allowed MCP servers. The command must match exactly and has the version in it, so
change it with each version. An entry with `serverName` cannot name the server of a plugin: that name has colons, which are not
accepted (documented).

<!-- managed: server -->
```json
{
  "allowedMcpServers": [
    {"serverCommand": [
      "${HOME}/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch", "plugin", "serve",
      "--plugin-root", "${HOME}/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10"
    ]}
  ]
}
```

### What each file does

The first columns are for a user who does not have the plugin. "Its server" is "yes" when `claude mcp list` shows it as connected.
"Add this tag" is the tag of this page. "Before" is for a user who installed it from that tag before the file was there. "Turns it off" is "yes" when `claude plugin disable`
succeeds and the list of plugins then shows the plugin as off, also in the rows where it did not load. In the row "block" it was off
already. The first four rows after "no file" are the examples above; the others are settings that you may already use.

<!-- managed results -->
| Managed file | Add this tag | Add another tag | Add another marketplace | Install | Its server | Before: loads | Before: its server | Before: user turns it off |
|---|---|---|---|---|---|---|---|---|
| no file | yes | yes | yes | yes | yes | yes | yes | yes |
| allow | yes | no | no | yes | yes | yes | yes | yes |
| install | yes | no | yes | yes | yes | yes | yes | no |
| block | yes | yes | yes | no | no | no | no | yes |
| server | yes | yes | yes | yes | yes | yes | yes | yes |
| `{"strictKnownMarketplaces": [{"source": "github", "repo": "your-org/plugins"}]}` | no | no | no | no | no | no | no | yes |
| `{"strictKnownMarketplaces": [{"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "<another tag>"}]}` | no | yes | no | no | no | no | no | yes |
| `{"blockedMarketplaces": [{"source": "git", "url": "https://github.com/jayanez/agent-braid.git"}]}` | no | no | yes | no | no | no | no | yes |
| `{"allowManagedHooksOnly": true}` | yes | yes | yes | yes | yes | yes | yes | yes |
| `managed-mcp.json` with `{"mcpServers": {}}` | yes | yes | yes | yes | no | yes | no | yes |
| `{"allowedMcpServers": [{"serverName": "your-server"}]}` | yes | yes | yes | yes | no | yes | no | yes |

With the last two files the plugin installs and loads without a message, but its server is missing, so Agent Braid gives no answers.
The commands give no reason.

The messages, with the setting behind each one:

<!-- managed messages -->
- `Marketplace source '<source>' (github.com) is blocked by enterprise policy. Allowed sources: <list>`: `strictKnownMarketplaces`, when a user adds or installs.
- `Marketplace source '<source>' is blocked by enterprise policy.`: `blockedMarketplaces`, when a user adds or installs.
- `Marketplace 'agent-braid' is not in the allowed marketplace list`: `strictKnownMarketplaces`, for a plugin that was installed before.
- `Marketplace 'agent-braid' is blocked by enterprise policy`: `blockedMarketplaces`, for a plugin that was installed before.
- `Plugin "agent-braid" is blocked by your organization's policy and cannot be installed`: `enabledPlugins` with `false`.
- `Cannot add marketplace "agent-braid": its source doesn't match its extraKnownMarketplaces entry`: `extraKnownMarketplaces` with another tag.
- `This plugin is managed by your organization. Contact your admin to disable it.`: `enabledPlugins` with `true`.

More about these settings:

- **`blockedMarketplaces`** is applied first, whatever the allow list says (documented).
- **`allowManagedHooksOnly`** has no effect on the plugin: Claude Code lists 0 hooks in it. (Checked.)
- **Fixed version.** With `--ref agent-braid--v0.1.0-alpha.10` or the `ref` above, updates do not move to another tag (documented). A tag can be moved by
  whoever controls the repository; from Claude Code 2.1.324 (documented), `ref` can be a full commit instead: adding it with an allow list
  that names the same commit worked. (Checked.) This fixes the plugin, not the installer: that one is fixed by the
  `10c36e9f445d19c93b0fae83f3f86e82452053f9` in its address ([network](#network)).
- **See what applies:** `claude doctor` names a managed file that has a wrong value. `/status` and `/plugin` inside Claude Code show the rest (documented).
- **Sources:** [plugins for organizations](https://code.claude.com/docs/en/plugins/org),
  [managed settings](https://code.claude.com/docs/en/managed-settings), [settings reference](https://code.claude.com/docs/en/settings-reference),
  [managed MCP](https://code.claude.com/docs/en/managed-mcp).

### Not seen without a session

- The installation that Claude Code does by itself when managed settings enable the plugin.
- Whether a hook runs or not under `allowManagedHooksOnly`. The package that was tried has no hook.
- `/status`, `/plugin` and the messages inside a session.
- macOS, settings from the Claude admin console and settings delivered by device management (MDM).

## Verify a build

**What the user has installed.** Observed answer: `"verdict": "ok"` after registration, with 7498
files checked:

```sh
~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch plugin doctor --host claude
```

This compares the files with the inventory in the same package. It finds a damaged or changed file. It does **not** prove who made it.

**That it is the package of the release.** The tag is only a name: whoever controls the repository could move it to other files. `plugin doctor` would not
show it, because it is itself a program of the package. This check uses only `git` and `diff`:

```sh
M=~/.claude/plugins/marketplaces/agent-braid
git -C "$M" rev-parse HEAD
git -C "$M" fsck --no-dangling
git -C "$M" status --porcelain --ignored
diff -r "$M/plugins/agent-braid" ~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10
```

- `rev-parse` must print `d5d036186f9dd9d551e0acbdc0aaf701175769f8`, the **package commit** of the release page: the commit that the tag names. It is not the source commit.
- `fsck` must report no error, and `status` must print nothing.
- `diff` may name only what Claude Code itself adds to the installed copy, such as `.in_use`.

A commit names the content of every file, so another package has another commit. The check is for a tag that was moved, and not for a change that somebody
makes on the machine itself. It does not help if the release page was changed too: keep the package commit when you approve the version, or build the
package yourself as below.

**That the package comes from the public source.** Build it yourself and compare. The [pilot build](README.md#the-checks-of-the-pilot-build) was
made twice on GitHub's Linux runners, and both have the `treeSha256` `8c380871…119a`. The build downloads pinned files with fixed hashes, so it
needs the network. Use Python 3.12, and no option of the build script beside the two below: the release is the default build. The commit below is the
`sourceCommit` in the `provenance.json` of the installed plugin.

```sh
git clone https://github.com/jayanez/agent-braid.git agent-braid-source
cd agent-braid-source && git checkout 10c36e9f445d19c93b0fae83f3f86e82452053f9
python3.12 -m venv ../braid-venv && ../braid-venv/bin/python -m pip install --require-hashes -r requirements-build.txt
../braid-venv/bin/python scripts/build_native_plugin.py --output "$PWD/../braid-build" --cache "$PWD/../braid-cache"
```

The result has a `treeSha256`. To compare with the tag:

```sh
git clone --depth 1 --branch agent-braid--v0.1.0-alpha.10 https://github.com/jayanez/agent-braid.git ../braid-tag
diff -r --exclude=.git ../braid-build ../braid-tag
```

Expect at most a `README.md` that exists only in the tag. A build with another Python 3.12 or on another system can also differ in
`provenance.json` and in the inventory that lists it.

**That the paths rule holds on this build.** From the source clone, with the Python of the plugin:

```sh
P=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10
"$P/runtime/macos-arm64/bin/python3.12" -I -B scripts/run_false_safe_corpus.py --installed
```

Observed on the [pilot build](README.md#the-checks-of-the-pilot-build), on macOS and on Linux: 157 synthetic cases, with 0 wrong
"independent" answers. It covers those cases only. On Linux the directory is `linux-x86_64`.

**What is missing:** the release is not signed by the publisher, and there is no complete software bill of materials.
`provenance.json` and `package-inventory.json` list the source commit, the dependencies and the files, and
`libraries.json` and `crates.json` in `LICENSES/runtime/` the libraries inside the Python runtimes and the Rust libraries inside the packages.

## Licence

These are facts, not legal advice. The software is under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). The
documentation is under `CC-BY-SA-4.0`. The package has the texts of these two licences and its own source, in `sources/`. For
third-party code it has the texts too, also for the libraries inside the Python runtimes and the Rust libraries inside three Python
packages, with [small gaps](../tooling/DATA_AND_LICENSE_NOTE.md#7-third-party-components). The
[data and licence note](../tooling/DATA_AND_LICENSE_NOTE.md#6-licence-in-plain-words) points to the sections of the licence. That note
also lists what is stored, what leaves the machine and the third-party components. Ask your legal team what applies to you.

## Known limits

- `independent-candidate` compares paths, not meaning. It is not permission to merge or to run work in parallel.
- `conflicting` means the same path, not a sure merge conflict. Expect some of these answers to merge cleanly.
- If the base branch has moved and changed a file that a branch also changes, the answer is `unknown`. If the user gives an older
  commit as the base, the tool does not see what the base branch changed after that commit, and it can say `independent-candidate`
  ([example](EXAMPLES.md#when-main-has-moved)).
- A plan (`units`) never answers "independent". A plan whose tasks share no file is refused, with the reason.
- Two security findings, pr-1049 and pr-1363, are open in laboratory code that is in the package. The plugin's server does not use
  that code.
- No automatic notices, and nothing tells a user that an agent waits: the panel for that in the activity viewer stays empty, because no
  released hook sends to it.
- Eight calls at the same time all answer only while the queue empties within 30 seconds. With long calls, some are refused with
  `admission-busy`; send them again.
- Not observed for this kit: a session of Claude Code, WSL, managed
  settings inside a session ([what was tried](#managed-settings)), and how long a person needs to a first answer. On Linux the package was checked on a
  runner with Claude Code and without a login, and nothing was observed in a session ([figures](README.md#the-checks-of-the-pilot-build)).
- Report a vulnerability in private: [security policy](../../SECURITY.md).
