<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Data and licence note for security and IT reviewers

Written on 2026-12-24 for the published plugin `0.1.0-alpha.9`. It answers five questions: what is stored, what leaves the
machine, how to delete it, what the licence asks, and what is in the package. It is a research alpha.

- **Short answer.** The plugin runs on the user's machine. It has no Agent Braid server, account or automatic upload. It
  stores file names and local paths, not file contents. The host (Claude Code, Codex or OpenCode) sends the plugin's answers
  to its own model provider, like any other tool answer.
- **Main gaps.** There is no single command that deletes everything. The release is not signed. There is no SBOM for the
  product as a whole. Alpha.9 has known defects that matter to a security review ([section 4](#4-known-defects-of-alpha9)).
- **How to read it.** This is not legal advice and not a security audit. A model agent prepared it (Claude Opus 5.6); no
  person or external party has reviewed it. "Observed" means that the published package was run on 2026-12-24 on macOS
  arm64, in an empty home directory. The rest comes from reading the alpha.9 source and package.

## 1. What runs

| Item | Alpha.9 |
|---|---|
| Release | tag `agent-braid--v0.1.0-alpha.9`, commit `fb6db542f547db28df41ea34e7bbe997ed09c81a`, the head of the `plugin-dist` branch on 2026-12-24 |
| Built from | commit `1b9e15c9157efe97f269378991a84a42f20d28de` of the public repository |
| Platforms | macOS arm64 and Linux x86_64. The launcher stops with an error on any other. The Linux package was built but not run for that release |
| Processes | one local MCP server per host session, over standard input and output. It starts the `git` program of the machine |
| Hooks | none in this plugin |
| Privileges | those of the user who runs the host. No administrator rights and no background service |
| Size | the plugin directory is about 408 MB, with one Python runtime for each platform. The complete release tree, with the source archive, is about 446 MB |

`analyze-work` reads the repository. In the observed run on two commits it changed no file in the repository, `.git`
included. The execution functions (`execute` and `recover`) are off after setup, and they also need a grant file that the
operator writes.

## 2. What is stored, and where

Nothing is stored before the user registers a repository. Default places:

| Data | macOS | Linux | When |
|---|---|---|---|
| Registry: full paths of the repositories and worktrees, options | `~/Library/Application Support/AgentBraid/registry.json` | `~/.local/share/agent-braid/registry.json` (`$XDG_DATA_HOME` is used if set) | after setup |
| Analysis reports: names of work items and paths of changed files inside the repository | `results/<workspace id>/` next to the registry | the same | each successful `analyze-work` |
| Execution runs | same `results/` directory | the same | only if execution is enabled |
| Local telemetry: daily counters, no paths and no content | `~/.local/share/agent-braid/telemetry/` | the same | only with opt-in |
| System One shadow: features, counters and salted pseudonyms, no paths | `~/.local/share/agent-braid/system-one/` | the same | only with opt-in |
| Activity viewer: access token | `~/.local/share/agent-braid-view/` | `$XDG_RUNTIME_DIR/agent-braid-view/`, or as on macOS | only if the viewer is started |
| Laboratory functions (Lightning, forecasting) | `lightning/` next to the registry, `~/.local/state/agent-braid/`, `~/.config/agent-braid/` | the same | only if used; off by default |

`AGENT_BRAID_HOME` or the `--home` option moves the registry and the reports. They do not move the telemetry, System One or
viewer directories.

- **No contents in reports.** Observed: after an analysis of two commits with marked text, neither the text nor the commit
  message was in any stored file. File names can still be sensitive.
- **Protection.** Report, telemetry and System One files are readable only by the user. They are not encrypted by Agent Braid.
- **Retention.** Report copies are pruned after 30 days, or above 64 MiB or 1,500 copies. Pruning happens only when a new
  report is written, so an unused workspace keeps its reports. The telemetry and System One stores keep 30 dates and are
  also pruned only when used.
- **Copies that the host keeps.** Host transcripts, plugin caches and MCP logs can contain the plugin's requests and
  answers. Agent Braid does not control or delete them.

## 3. What leaves the machine

| Path | What goes out | To whom |
|---|---|---|
| Agent Braid itself | nothing. There is no upload code in the MCP server. Observed: setup and analysis work, and analysis also works with all network access denied by the macOS sandbox | nobody |
| The host's model | the answers of the tools: file names in reports, full local paths in `plugin-status` and `workspaces` (these can contain the user name of the machine), and the skill texts | the model provider that the host is configured with, under that contract |
| Installation and updates | an ordinary download by the host or by `install.sh` | GitHub |
| `git` in a partial clone | `git` can fetch missing objects from the repository's own remote during an analysis. Found by reading, not observed | the remote that is already configured |
| Laboratory commands | `agent-braid lightning run` starts host sessions with the user's own account and sends them task prompts | the host's model provider. It needs a separate opt-in and an explicit command |

The viewer listens only on the loopback address. Telemetry can be exported only by hand, to a file that the user chooses.

The package contains libraries that can use the network (`httpx2`, `starlette`, `uvicorn`). They come with the MCP library,
and the plugin's server does not open a port.

## 4. Known defects of alpha.9

All were observed on the published package, except where the text says otherwise.

- **It can read another repository.** If the host starts with the `GIT_DIR` environment variable set, a Git analysis reads
  that repository instead of the registered one, and returns its file names. Until this is fixed, start the host without
  `GIT_DIR` or other `GIT_*` variables.
- **It can call conflicting work independent.** One branch added a file and another added a directory with the same name.
  The answer was `independent-candidate`, and `git` reports a conflict for that merge. Do not use an
  `independent-candidate` answer as permission to merge or to run work in parallel.
- **`git` can run commands that its configuration names.** This happens when uncommitted work is analysed, as with a normal
  `git status`: for example `clean` filters, including user-level ones such as Git LFS that the repository's `.gitattributes`
  selects, and `core.fsmonitor`. The filter of a repository's own configuration was observed on the package; the other two
  with plain `git` and the commands that the package uses. Register only repositories that you trust.
- **A refusal can have no reason.** This happens when the base branch has moved. Found by reading, not observed here.

The fixes are planned for the next alpha and are not published. A
[separate record](../development/plans/beta-decision-alpha9-20261224.md) says how the project's withdrawal rule applies to this
build. Two more findings, pr-1049 and pr-1363, are in laboratory code that the package includes and the MCP server does
not use. They stay open ([packet](../development/plans/har-065-requal-packet-20261222.md)).

## 5. How to delete everything today

There is no single command for this in alpha.9. Uninstalling the plugin does **not** delete the data.

1. Close every host session that uses the plugin. An open server can write the data again.
2. If a grant file or an exported telemetry file exists, note where it is. The registry shows the grant path.
3. Uninstall the plugin with the host's own command, on every host ([instructions](NATIVE_PLUGINS.md)).
4. Look at these directories and delete them. Deletion cannot be undone, and it also removes the reports.
   - macOS and Linux: `~/.local/share/agent-braid`, `~/.local/share/agent-braid-view`, `~/.local/state/agent-braid`,
     `~/.config/agent-braid`
   - macOS only: `~/Library/Application Support/AgentBraid`
   - If they are set: `$AGENT_BRAID_HOME`, `$XDG_DATA_HOME/agent-braid`, `$XDG_RUNTIME_DIR/agent-braid-view`
   - After an old Python installation, the `agent-braid-receipts` directory inside each of these: `~/.claude`; `~/.codex`, or
     `$CODEX_HOME` if it is set; `~/.config/opencode`, or `$XDG_CONFIG_HOME/opencode` if it is set. If it was installed for one
     project only, look also in `.claude`, `.codex` and `.opencode` inside that project
5. Delete by hand the grant and export files, backups, and the host's caches, logs and transcripts.

What the existing commands leave behind (observed):

| Command | Removes | Leaves |
|---|---|---|
| `plugin workspaces --remove ID` (preview, then `--apply`) | the entry in the registry | all its reports |
| `telemetry purge` | the counters | an empty database file, and exported copies |
| `system-one purge` | the day files, the salt and the directory | exported copies |

The commands are run with the `launch` file of the installed plugin. The source after alpha.9 has one command that lists
everything, asks once and deletes it: `plugin delete-data` ([details](NATIVE_PLUGINS.md#delete-all-local-data)). It is not in
a published version yet.

## 6. Licence in plain words

**This is not legal advice.** The licence texts in the package decide. Ask your legal team before you change or pass on
the software.

The software is under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). The documentation, which includes
this note, is under `CC-BY-SA-4.0`.

| Situation | What the licence asks |
|---|---|
| Use the unmodified plugin | nothing to publish. Running it is allowed without conditions (section 2) |
| Analyse private code with it | the licence covers the output only if the output itself contains covered work (section 2). A report on your files does not put your code under the AGPL |
| Change it and use it privately | allowed without conditions while you do not pass it on (section 2) and section 13 does not apply |
| Change it and let users interact with it over a network | offer those users the source of your version, free of charge (section 13) |
| Give a copy to someone outside | include the licence and notices, and give the matching source; changes stay under the AGPL and are marked (sections 4 to 6) |

- **Ask your lawyers** if contractors or another legal entity will receive copies. The licence turns on whether that
  is "conveying" a copy.
- **Source.** The package includes its source archive, in `sources/`. The repository is public.
- **No warranty and limited liability** (sections 15 and 16). There is no support contract or service level.
- **Names.** The licence gives no right to use the project's names as a mark ([TRADEMARKS](../../TRADEMARKS.md)).

## 7. Third-party components

Each platform has the CPython 3.12.15 runtime of `python-build-standalone` (release 20261013), with OpenSSL 3.5.9 and other
libraries inside, and these 28 Python packages:

| Licence stated by the package | Packages |
|---|---|
| MIT | annotated-types 0.8.0, anyio 4.15.1, attrs 26.1.0, h11 0.16.0, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, mcp 2.3.0, mcp-types 2.3.0, pydantic 2.14.1, pydantic_core 2.50.1, PyJWT 2.15.1, referencing 0.37.0, rpds-py 2026.9.1, truststore 0.10.5, typing-inspection 0.4.4 |
| MIT-0 | cffi 2.1.1 |
| BSD-3-Clause | click 8.5.0, httpcore2 2.13.1, httpx2 2.13.1, idna 3.20, pycparser 3.11, sse-starlette 3.5.0, starlette 1.8.0, uvicorn 0.54.0 |
| Apache-2.0 | opentelemetry-api 1.45.1, python-multipart 0.0.32 |
| Apache-2.0 or BSD-3-Clause | cryptography 50.0.2 |
| PSF-2.0 | typing_extensions 4.16.0 |

The project also contains Three.js r186 (MIT) for the viewer and code or text derived from Harness2 (Apache-2.0), Agent Lightning
(MIT), Spec Kit (MIT) and a set of Python skills (MIT). See [THIRD_PARTY](../development/THIRD_PARTY.md). The exact list with
versions and licences is in `provenance.json` in the package. No vulnerability scan of these components was made for this
note.

## 8. Integrity and supply chain

- **Not signed.** The tag and the release commit have no signature. The macOS Python binary has only an ad hoc signature,
  with no developer identity.
- **No SBOM for the product.** Three components (cryptography, pydantic_core and rpds-py) carry their own.
  `provenance.json` lists the Python packages, and `package-inventory.json` lists the SHA-256 of every file.
- **What `plugin doctor` proves.** It compares the files with that inventory. This finds damage or a partial change. It does
  not prove who made the package, because the inventory comes with it.
- **Updates.** The default installation follows the `plugin-dist` branch, so an update installs whatever that branch
  has. To stay on one version, install from the tag `agent-braid--v0.1.0-alpha.9` and check the commit in section 1. The
  one-line installer downloads its script from the `develop` branch.
- **No independent validation.** No external person has reproduced or audited this release.

## 9. More detail

[Plugin privacy](PLUGIN_PRIVACY.md), [installation and hosts](NATIVE_PLUGINS.md), [telemetry](TELEMETRY.md),
[System One shadow](SYSTEM_ONE_SHADOW.md), [release notes of alpha.9](RELEASE_NOTES_ALPHA9.md),
[security policy](../../SECURITY.md).
