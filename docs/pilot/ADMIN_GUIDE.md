<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Administrator guide for the pilot

For IT and security. It covers `0.1.0-alpha.10` with Claude Code on macOS arm64 and Linux x86_64. The product is an alpha of a
personal open-source project: no support contract, no service level, no independent validation.

Three marks say how far each statement was checked:

- **Observed:** run on a local build of a **pre-release commit**, on macOS arm64 only ([what was run](README.md#what-was-run)). Every observed value is
  pending a run on the published build and can change.
- **Documented:** read in the Claude Code documentation on 2026-12-24 and 2026-12-25, not tried.
- **Pending the published build:** cannot be run until the tag exists.

## Processes

- Claude Code starts one process for each session: `launch plugin serve`, which runs the Python that is inside the plugin. It
  runs as the user and talks to Claude Code through standard input and output.
- Observed on an idle server: one process, no child process, no network socket, about 73 MiB of memory.
- During an analysis it starts `git` for reading. It ignores the user's Git configuration, hooks and `core.fsmonitor`. It does not
  fetch missing objects, and it refuses uncommitted work when the repository itself configures a `clean` or `process` filter.
- There is no daemon, no login item and no hook in the main plugin.
- **Conditional, only if the pilot build has it:** an experimental companion with notices, a **separate** plugin with its own hooks, which the installer adds
  only with `--with-notices`. At the commit that was run it was not built ([details](EXAMPLES.md#notices)).
- The package also contains laboratory commands that are off. Execution of work is off after registration and needs a grant that
  an operator writes. The pilot does not use them.

## Files

| Where | What |
|---|---|
| `~/.claude/plugins/` | the plugin and a copy of its marketplace, managed by Claude Code (documented). Observed on the local build: 454 MiB for the marketplace copy, 411 MiB for the plugin |
| the [data directories](#what-is-stored) | the registry and the reports |

The plugin does not write in the repositories. Observed: `git status` was the same before and after an analysis.

## Network

- **When it runs: none.** Observed: registration, diagnosis and analysis worked with all network access denied by the macOS sandbox,
  and the server answered analyses in the same condition.
- **At installation and updates (pending the published build):** `raw.githubusercontent.com` for `install.sh`, and `github.com` for the clone that
  Claude Code makes. Nothing else is fetched by the installer. The Python runtimes are inside the package.
- **The installer is not in the release tag.** The tag holds only the built package (checked on the tag of `0.1.0-alpha.9`), so `install.sh` cannot be fetched at `<tag>`. The guide fetches it at
  `<commit>`, the full source commit of the release (`sourceCommit` in the `provenance.json` of the tag), and not from the `develop` branch, which moves.
- **Claude Code itself** sends the answers of the tools to the model provider that it is configured with. Those answers can hold the names
  of files and work items and full local paths, which can include the user name of the machine.

## What is stored

Observed on macOS; the Linux paths were read in the code.

| Data | macOS | Linux |
|---|---|---|
| Registry: paths of the registered repositories and worktrees, options, one backup copy | `~/Library/Application Support/AgentBraid/` | `$XDG_DATA_HOME/agent-braid/`, or `~/.local/share/agent-braid/` |
| Reports: names of work items, paths of changed files inside the repository | `results/` in that directory | the same |
| Usage counts, only if the user turns them on | `~/.local/share/agent-braid/telemetry/` | the same |

- **Contents of files are not stored.** Observed: after the example analyses, no text from the changed files and no commit message was in
  the stored files. File and branch names can still be sensitive.
- **Protection.** Observed: files are readable only by the user (mode `600`), in directories with mode `700`. Agent Braid does not encrypt them.
- **Retention.** Reports are pruned after 30 days, or above 64 MiB or 1,500 copies. This happens only when a new report is
  written, so an unused repository keeps its reports. Usage counts keep 30 dates.
- **Deletion.** `plugin delete-data` lists the data of the table, asks once and deletes it. Add `--dry-run` to see only the list. Run it before the plugin is
  removed: removing the plugin does not delete this data. A file that Agent Braid did not write blocks the whole deletion, and the command says which one.
- **Not covered by the deletion:**
  - transcripts and logs of Claude Code, and files that the user exported;
  - the stores of the laboratory features, unless you add `--include system-one`, `--include otel-spans` or `--include lightning`. These features are off,
    so a pilot user who turns nothing on has no such store;
  - execution grants, forecasting state, receipts of the capture laboratory and another Agent Braid home: listed as kept when they are found;
  - receipts of an old Python installation;
  - the settings of the companion with notices, if there is one, so that a companion that was turned off stays off.

One repository can be taken out without the rest. Its reports stay until `delete-data`:

```sh
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch   # path: pending the published build
"$AB" plugin workspaces                        # shows the workspace IDs
"$AB" plugin workspaces --remove ID            # shows the change and its previewDigest
"$AB" plugin workspaces --remove ID --apply --preview-digest DIGEST
```

## Managed settings

All of this section is **documented** and was **not tried** by this project. Test it on one machine first. Files:
`/Library/Application Support/ClaudeCode/managed-settings.json` on macOS and `/etc/claude-code/managed-settings.json` on Linux.

**Allow only this marketplace, at one version.** The address and the tag must match exactly, so a different tag is refused. Add your
other marketplaces to the list, because the list blocks everything that it does not name.

<!-- managed: allow -->
```json
{
  "strictKnownMarketplaces": [
    {"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "<tag>"}
  ]
}
```

**Install it for the users** (optional). Each user still registers their own repositories.

<!-- managed: install -->
```json
{
  "extraKnownMarketplaces": {
    "agent-braid": {
      "source": {"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "<tag>"},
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

**Allow its server**, if you already have a list of allowed MCP servers. The path has the version in it.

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

<!-- managed results -->
| Managed file | Add `<tag>` | Add another tag | Add another marketplace | Install | Server | Plugin installed before | Its server |
|---|---|---|---|---|---|---|---|
| no file | yes | yes | yes | yes | yes | yes | yes |
| allow | yes | no | no | yes | yes | yes | yes |
| install | yes | yes | yes | yes | yes | yes | yes |
| block | yes | yes | yes | no | no | no | no |
| server | yes | yes | yes | yes | yes | yes | yes |
| `{"strictKnownMarketplaces": [{"source": "github", "repo": "your-org/plugins"}]}` | no | no | no | no | no | no | no |
| `{"blockedMarketplaces": [{"source": "git", "url": "https://github.com/jayanez/agent-braid.git"}]}` | no | no | yes | no | no | no | no |
| `{"allowManagedHooksOnly": true}` | yes | yes | yes | yes | yes | yes | yes |
| `managed-mcp.json` with `{"mcpServers": {}}` | yes | yes | yes | yes | no | yes | no |
| `{"allowedMcpServers": [{"serverName": "your-server"}]}` | yes | yes | yes | yes | no | yes | no |

<!-- managed messages -->
- `Marketplace "agent-braid" is not in the allowed marketplace list`


| If you already use | Effect on the pilot |
|---|---|
| `strictKnownMarketplaces` without this source | the installation fails with `Marketplace "agent-braid" is not in the allowed marketplace list` |
| `blockedMarketplaces` with this source | blocked first, whatever the allow list says |
| `allowManagedHooksOnly` | no effect on the main plugin, which has no hook. The companion with notices, if the build has it, would not run |
| `managed-mcp.json` | servers of plugins do not load, so Agent Braid gives no answers |
| `allowedMcpServers` | can stop the plugin's server if no entry matches it |

- **Fixed version.** With `--ref <tag>` or the `ref` above, updates do not move to another tag. A tag can be moved by whoever controls the
  repository; from Claude Code 2.1.324, `ref` can be a full commit instead. This fixes the plugin, not the installer: that one is fixed by the
  `<commit>` in its address ([network](#network)).
- **See what applies:** `/status` and `/plugin` inside Claude Code.
- **Sources:** [plugins for organizations](https://code.claude.com/docs/en/plugins/org),
  [managed settings](https://code.claude.com/docs/en/managed-settings), [settings reference](https://code.claude.com/docs/en/settings-reference),
  [managed MCP](https://code.claude.com/docs/en/managed-mcp).

## Verify a build

**What the user has installed.** Observed answer on the local build: `"verdict": "ok"` after registration, with 8254 files checked.

```sh
"$AB" plugin doctor --host claude
```

This compares the files with the inventory in the same package. It finds a damaged or changed file. It does **not** prove who made it.

**That the package comes from the public source.** Build it yourself and compare. Observed: local builds of commit `a5ef9547`, from two clones with
separate caches, were identical (`treeSha256` `624073bc…a3c5`). The build downloads pinned files with fixed hashes, so it needs the network. Use Python 3.12.

```sh
git clone https://github.com/jayanez/agent-braid.git agent-braid-source
cd agent-braid-source && git checkout <commit>   # "sourceCommit" in provenance.json of the installed plugin
python3.12 -m venv ../braid-venv && ../braid-venv/bin/python -m pip install --require-hashes -r requirements-build.txt
../braid-venv/bin/python scripts/build_native_plugin.py --output "$PWD/../braid-build" --cache "$PWD/../braid-cache"
```

The result has a `treeSha256`. To compare with the tag (**pending the published build**):

```sh
git clone --depth 1 --branch <tag> https://github.com/jayanez/agent-braid.git ../braid-tag
diff -r --exclude=.git ../braid-build ../braid-tag
```

Expect at most a `README.md` that exists only in the tag. A build with another Python 3.12 or on another system can also differ in
`provenance.json` and in the inventory that lists it.

**That the paths rule holds on this build.** From the source clone, with the Python of the plugin:

```sh
P=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10   # path: pending the published build
"$P/runtime/macos-arm64/bin/python3.12" -I -B scripts/run_false_safe_corpus.py --installed
```

Observed: 96 synthetic cases on that build, and 105 from the source at `8fdfa405`, with 0 wrong "independent" answers in both. It covers those cases only. On Linux the directory is
`linux-x86_64`; that was not run for this kit.

**What is missing:** the release is not signed by the publisher, and there is no complete software bill of materials.
`provenance.json` and `package-inventory.json` list the source commit, the dependencies and the files.

## Licence

These are facts, not legal advice. The software is under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). The
documentation is under `CC-BY-SA-4.0`. The package has the licence texts and its own source, in `sources/`. The
[data and licence note](../tooling/DATA_AND_LICENSE_NOTE.md#6-licence-in-plain-words) points to the sections of the licence. That note describes
alpha.9; its lists of defects and of deletion steps are not the ones of this build. Ask your legal team what applies to you.

## Known limits

- `independent-candidate` compares paths, not meaning. It is not permission to merge or to run work in parallel.
- `conflicting` means the same path, not a sure merge conflict. Expect some of these answers to merge cleanly.
- If the base branch has moved and changed a file that a branch also changes, the answer is `unknown`. If the user gives an older commit as the base, the
  tool does not see what the base branch changed after that commit, and it can say `independent-candidate` ([example](EXAMPLES.md#when-main-has-moved)).
- A plan (`units`) never answers "independent". A plan whose tasks share no file is refused, with the reason.
- Two security findings, pr-1049 and pr-1363, are open in laboratory code that is in the package. The plugin's server does not use that
  code.
- Not observed for this kit: a real installation from the tag, a session of Claude Code, Linux, WSL, any managed setting, and how long the first
  answer takes.
- Report a vulnerability in private: [security policy](../../SECURITY.md).
