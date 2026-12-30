<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Data and licence note for security and IT reviewers

For the plugin `0.1.0-alpha.10`, a research alpha, published as a pre-release on 2026-12-27.

- **Short answer.** It runs on the user's machine. There is no Agent Braid server, account or automatic upload. It
  stores file names, digests and local paths; the stored reports have no file contents. One command lists its data, asks
  once and deletes it, with [some exceptions](#5-how-to-delete-everything). The host (Claude Code, Codex or OpenCode) sends the
  plugin's answers to its model provider.
- **Main gaps.** The release is not signed. There is no SBOM for the whole product. The lists of third-party
  licences leave out some small pieces ([section 7](#7-third-party-components)). Nobody independent has audited it.
- **How to read it.** This is not a security audit. It was prepared by a model agent; no person has reviewed it.
  **Observed** means: run on 2026-12-27 on macOS arm64, in an empty home directory, without a host session, with the published
  `0.1.0-alpha.10`. What says "on the pilot build" was run on macOS arm64 and on Linux x86_64
  ([the checks](../pilot/README.md#the-checks-of-the-pilot-build)). The rest was read in the source.

## 1. What runs

| Item | Alpha.10 |
|---|---|
| Release | tag `agent-braid--v0.1.0-alpha.10` (package commit `d5d036186f9dd9d551e0acbdc0aaf701175769f8`), built from source commit `10c36e9f445d19c93b0fae83f3f86e82452053f9`, published on 2026-12-27 as a pre-release |
| Platforms | macOS arm64 and Linux x86_64 with glibc 2.28 or later. Elsewhere the installer and `plugin register` stop before any change |
| Processes | one local MCP server per host session, over standard input and output. It starts `git` |
| Hooks | none. The release has no companion plugin with hooks either |
| Privileges | those of the user, with no background service |
| Size | observed: 381 MiB for the plugin, with a Python runtime for each platform, and 538 MiB for the copy of the marketplace that Claude Code keeps, with its Git objects |

- **`analyze-work` reads the repository.** Observed: two analyses of commits changed no file in it, `.git` included. An analysis of
  uncommitted work reads a private copy of the index, in the system temporary directory, and never writes the index of the repository. Git can
  update the date of an object file in `.git`.
- **The `git` commands of an analysis** (Git 2.31 or later, [why](../pilot/ADMIN_GUIDE.md#git-versions)) ignore `GIT_*` variables, hooks, `core.fsmonitor` and the user's Git configuration. One
  command is the exception: it reads the place of the ignore file from the user's configuration, and follows
  `GIT_CONFIG_GLOBAL`. They fetch nothing; for `analyze` and `prepare` that needs Git 2.45. They do read the repository's own Git configuration. If it has a `clean`
  or `process` filter, or defines a hook, uncommitted work is refused. No command of an
  analysis shows a commit, and every diff is asked for without an external diff, without text conversion and without
  entering a submodule, so a program that the repository's configuration names is not started for committed work
  either ([details](PLUGIN_PRIVACY.md)).
- **A `.git` file that names another repository.** A registered directory is read only when its Git data is its own: a `.git` directory, a linked worktree that its repository
  lists, or a Git directory whose configuration names the directory. Otherwise registration, the analysis and the hook
  check refuse ([each kind](NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is)).
- **Other `git` commands.** Registration, the checks of registered repositories and `doctor` run `git rev-parse`, `git worktree list`
  and `git --version`. They ignore `GIT_*` variables, but use the Git configuration of the user and of the repository.
- **It also reads logs of the host.** The packaged skill `telemetry-audit` reads the MCP logs that Claude Code writes about this
  plugin, for every project of the user: `mcp-logs-plugin-agent-braid-agent-braid/*.jsonl` under
  `~/Library/Caches/claude-cli-nodejs` or `~/.cache/claude-cli-nodejs`. It keeps only the kind of event, the day, a salted hash of
  the session and fixed classes. It compares them with the local telemetry, and counts the files of the laboratory store
  `otel-spans`. It writes nothing. Its answer goes to the model, and so to its provider. The setup skill tells the model to run it
  before each wave of delegated work ([details](TELEMETRY.md#audit-host-logs-against-the-store)).
- **Other reads, only on request.** `plugin legacy` reads the receipts of an old Python installation in the host's directory. The
  activity viewer gets events of Claude Code sessions if the user adds its hooks to the host's settings; they stay in memory.
- **`execute` and `recover`** are off after registration, and need a grant file that the operator writes.
- **No automatic notices.** The package has the code of the commands `hook-check` and `notices`, made for an experimental companion
  plugin that is not in this release ([why](RELEASE_NOTES_ALPHA10.md#no-automatic-notices)). Nothing here calls `hook-check`. `notices`
  writes a small settings file in `DATA/notify/`, only if somebody runs it with an option that changes a setting. Its `--status` answers
  `"mode": "warn"` by default; in this release that sends nothing.

## 2. What is stored, and where

Nothing is stored before the user registers a repository or starts an optional function. `DATA` is
`~/Library/Application Support/AgentBraid` on macOS, and `~/.local/share/agent-braid` on Linux (or `agent-braid` in
`$XDG_DATA_HOME`, if that is an absolute path). `AGENT_BRAID_HOME` or the `--home` option moves only `DATA`. A relative path in
`AGENT_BRAID_HOME` is refused, because it would be inside the repository that is open: the server then serves no repository, and its
`plugin-status` says what to correct.

| Data | Place | When |
|---|---|---|
| Registry, with a backup copy: full paths of the repositories and worktrees, options | `DATA/registry.json` | after registration |
| Analysis reports: names of work items, paths of changed files inside the repository, and digests. The commit IDs are in the answers; a report has one only if the request used it as a name. Execution runs, if enabled | `DATA/results/<workspace id>/` | each successful `analyze-work` |
| [Local telemetry](TELEMETRY.md): daily counters, no paths and no content | `~/.local/share/agent-braid/telemetry/` | only with opt-in |
| [System One shadow](SYSTEM_ONE_SHADOW.md): features, counters and salted pseudonyms, no paths | `~/.local/share/agent-braid/system-one/` | only with opt-in |
| Activity viewer: access tokens | `~/.local/share/agent-braid-view/`, or `$XDG_RUNTIME_DIR/agent-braid-view/` if set | only if it is started |
| Laboratory functions | `DATA/lightning/`, `~/.local/share/agent-braid/otel-spans/`, `~/.local/state/agent-braid/`, `~/.config/agent-braid/`, `~/.agent-braid/` | only if used; off by default |

- **No contents in reports.** Observed: after an analysis of commits with marked text, neither the text nor the commit
  message was in any stored file. File names can still be sensitive.
- **During an analysis of commits,** merged file content is in the system temporary directory. It is deleted at the end, but an
  analysis that is killed leaves it there, and [the deletion does not reach it](#5-how-to-delete-everything).
- **Protection.** Observed: only the user can read the files (mode `600`). They are not encrypted.
- **Retention.** Reports are pruned after 30 days, or above 64 MiB or 1,500 copies, but only when a new report is written.
  Telemetry and System One keep 30 dates, also pruned only when used.
- **The host's copies.** Its transcripts, caches and MCP logs can contain the plugin's requests and answers.

## 3. What leaves the machine

| Path | What goes out | To whom |
|---|---|---|
| Agent Braid itself | nothing. There is no upload code in the MCP server. Observed: registration, analysis and deletion work with all network access denied | nobody |
| The host's model | the answers of the tools, with file names and full local paths (these can contain the user name of the machine), and the skill texts | the model provider of the host, under that contract |
| Installation and updates | an ordinary download by the host or by `install.sh`. The plugin commands of Claude Code also connect to its own service: observed on the network, content not seen | GitHub, and `api.anthropic.com` for Claude Code |
| Laboratory commands | `agent-braid lightning run` starts host sessions with the user's account and sends them prompts | the host's model provider. Only with opt-in |

The viewer listens only on the loopback address. Telemetry is exported only by hand, to a file. The laboratory command
`agent-braid trace export` sends spans by hand to a program on the same machine; other addresses are refused.

## 4. Known defects of alpha.9

`0.1.0-alpha.9` was withdrawn on 2026-12-24. Each case was run on both packages, except the last
three: for them only the correction was run, on a package of alpha.10:

| Defect of alpha.9 | In alpha.10 |
|---|---|
| If the host starts with `GIT_DIR` set, it reads that repository instead of the registered one | fixed: the variable has no effect |
| It can call conflicting work `independent-candidate`: a file in one branch, a directory with that name in another | fixed: `conflicting`. The 157 cases of the [corpus](../../examples/analysis/false-safe-corpus.json) give 0 false "independent" answers, and cover nothing else |
| `git` runs commands that its configuration names when uncommitted work is analysed | fixed. If the repository itself configures a `clean` or `process` filter, uncommitted work is refused, with the reason |
| A refusal without a reason when the base branch has moved | fixed: an answer, `unknown` if the base changed the same files |
| On committed work too, `git` can run a program that the repository's own configuration names. A plain clone does not carry such a configuration; an archive or a shared directory can | fixed |
| A directory whose `.git`, or the configuration in it, names or borrows from another repository can be registered, and the answers then have file names and commit ids of that one | fixed: refused, with the reason |
| `git` can fetch missing objects in a partial clone, with a program that the configuration of the repository names | fixed in the three analysis tools with Git 2.45 or newer, with tests |

**Open in alpha.10:**

- `independent-candidate` compares paths, not meaning, and does not see symbolic links. It is not permission to merge.
- pr-1049 and pr-1363 are open in laboratory code that is in the package and that the MCP server does not use
  ([packet](../development/plans/har-065-requal-packet-20261222.md)). Both are corrected in `develop`, in no release.
- Added on 2026-12-30: two medium defects when a private run or an output file is in a directory that another account can
  change ([what they are and what to do](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10)). Corrected in `develop`, in no release.
- Added on 2026-12-30: the activity viewer takes hooks and open links on its port, where another account of the computer can
  connect, or listen once the viewer has stopped. Corrected in `develop`, in no release
  ([what the viewer keeps from another user](../../SECURITY.md#what-the-activity-viewer-keeps-from-another-user)).

**If you still have alpha.9:** start the host without `GIT_*` variables, register only repositories that you trust, and do not
rely on `independent-candidate`. To delete its data, use the command of alpha.10 or the manual steps of
[this note as it was for alpha.9](https://github.com/jayanez/agent-braid/blob/a5e301517e2a9cccdb603ee3f8ed8b7bccb4d6c1/docs/tooling/DATA_AND_LICENSE_NOTE.md#5-how-to-delete-everything-today).

## 5. How to delete everything

Removing the plugin does **not** delete the data. Close every session and run this **before** you remove it, with the
`launch` file of the installed plugin. The first line shows only the list. The second shows it, asks one question and then deletes:

```sh
"/installed/plugin/launch" plugin delete-data --dry-run
"/installed/plugin/launch" plugin delete-data
```

Observed: the dry run and a "no" delete nothing. A "yes" deleted the registry, the reports, the telemetry and the viewer's
token. It cannot be undone. A file that Agent Braid did not write blocks the whole deletion, and the command names it
([details](NATIVE_PLUGINS.md#delete-all-local-data)). **Except inside one analysis directory of the results:** there every file
counts as a result and is deleted too, so keep no file of yours there. "Everything" has the limits of the next table.

**What it does not reach:**

| Left in place | What to do |
|---|---|
| Laboratory stores: System One, spans, Lightning | add `--include system-one`, `--include otel-spans` or `--include lightning` |
| Execution grants, forecasting state, `~/.agent-braid`, another Agent Braid home | listed when found; delete them by hand. For another home, run the command again with `--home` |
| Exported files, backups, receipts of an old Python installation | not listed; delete them by hand |
| Settings that the command `notices` wrote in `DATA/notify/`, if somebody ran it | listed as kept; run `plugin notices --reset` first to remove them |
| What a killed analysis left in the system temporary directory, maybe with repository content: directories `agent-braid-merge-*`, `agent-braid-analysis-*`, `agent-braid-index-*` (a copy of the index, with the names of all files) and `agent-braid-config-*`. Laboratory and execution commands, if you used them, can leave others there | not listed; delete them by hand |
| The plugin, and the host's caches, logs and transcripts | the answer prints the commands that remove the plugin. Claude Code can leave its files in the plugin cache ([how to remove them](../pilot/EXAMPLES.md#after-you-leave)); the rest is the host's |

## 6. Licence in plain words

**This is not legal advice.** The licence texts in the package decide. The software is under the GNU Affero General Public
License, version 3 only (`AGPL-3.0-only`). The documentation is under `CC-BY-SA-4.0`.

| Situation | What the licence asks |
|---|---|
| Use the unmodified plugin | nothing to publish; running it has no conditions (section 2) |
| Analyse private code with it | the licence covers the output only if the output itself contains covered work (section 2). A report does not put your code under the AGPL |
| Change it and use it privately | allowed without conditions while you do not pass it on (section 2) and section 13 does not apply |
| Change it and let users interact with it over a network | offer those users the source of your version, free of charge (section 13) |
| Give a copy to someone outside | include the licence and notices, and give the matching source; changes stay under the AGPL and are marked (sections 4 to 6) |

- **Ask your lawyers** before you change it, or if contractors or another legal entity will receive copies ("conveying").
- **Source.** The release includes its source archive, in `sources/`.
- **No warranty and limited liability** (sections 15 and 16), and no support contract.
- **Names.** The licence gives no right to the project's names ([TRADEMARKS](../../TRADEMARKS.md)).

## 7. Third-party components

Each platform has the CPython 3.12.15 runtime of `python-build-standalone` (release 20261013), with other libraries inside,
and these 28 Python packages, checked against `requirements-native-plugin.txt` and the `provenance.json` of the
build:

| Licence stated by the package | Packages |
|---|---|
| MIT | annotated-types 0.8.0, anyio 4.15.1, attrs 26.1.0, h11 0.16.0, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, mcp 2.3.0, mcp-types 2.3.0, pydantic 2.14.1, pydantic_core 2.50.1, PyJWT 2.15.1, referencing 0.37.0, rpds-py 2026.9.1, truststore 0.10.5, typing-inspection 0.4.4 |
| MIT-0 | cffi 2.1.1 |
| BSD-3-Clause | click 8.5.0, httpcore2 2.13.1, httpx2 2.13.1, idna 3.20, pycparser 3.11, sse-starlette 3.5.0, starlette 1.8.0, uvicorn 0.54.0 |
| Apache-2.0 | opentelemetry-api 1.45.2, python-multipart 0.0.32 |
| Apache-2.0 or BSD-3-Clause | cryptography 50.0.2 |
| PSF-2.0 | typing_extensions 4.16.0 |

The libraries inside the runtimes and inside the packages with native code:

| Library | Licence |
|---|---|
| CPython 3.12.15 | PSF-2.0 |
| OpenSSL 3.5.9, and OpenSSL 4.0.3 inside cryptography | Apache-2.0 |
| SQLite 3.53.1 | public domain |
| Expat 2.9.0, libffi 3.8.0; on Linux also a libffi inside cffi, whose version the package does not state | MIT |
| bzip2 1.0.8 | bzip2-1.0.6 |
| liblzma 5.8.4 | 0BSD |
| mpdecimal 4.0.0 | BSD-2-Clause |
| libuuid 1.0.3; on Linux also libedit 20240808-3.1 | BSD-3-Clause |
| On Linux also zlib 1.3.2 | Zlib |
| On Linux also ncurses 6.5 | X11 |

- **Where.** The package has this list and the texts in `LICENSES/runtime/`. The list comes from the build data of the same
  upstream release. The build stops when a library that is linked in, or a Rust crate that an SBOM names, has no text there, and when a
  text is not the one of the list. Observed with the published package: the check accepted its lists, and stopped for a changed text, a missing text, and a library or a
  crate without an entry.
- **Rust libraries.** cryptography, pydantic_core and rpds-py contain compiled Rust libraries (crates), and name them in their SBOMs.
  `crates.json` lists 139 crates of the public registry, each with the licence that it declares, and `crates/` has the licence files
  from their archives. A file with the same bytes is there once, and `crates.json` says which files belong to each crate. The licences
  are MIT, Apache-2.0 (three crates only with the LLVM exception), BSD, Zlib, Unicode and Unlicense. `self_cell` also offers GPL-2.0, and
  `r-efi` LGPL-2.1, only as a choice beside Apache-2.0. The list includes crates that only the build of a package uses.
- **Not in the package.** Tcl/Tk with `tkinter`, IDLE and `turtle`, the Berkeley DB interface and `ensurepip`: nothing uses them.
- **Gap: one crate.** The archive of `wit-bindgen-rt` 0.39.0 has no licence file. For it the package has the standard text of a licence
  that it declares (Apache-2.0 with the LLVM exception), which names no copyright owner.
- **Gap: small pieces.** The lists do not have notices that stand only inside the source files of a crate, what a compiler adds to its
  output, such as the Rust standard library, nor code that CPython keeps in its own source and that its licence text does not name,
  such as HACL* and BLAKE2.

The project also contains Three.js r186 (MIT) for the viewer, Acorn 8.19.2 (MIT, only in the source archive), and code or text
derived from Harness2 (Apache-2.0), Agent Lightning (MIT), Spec Kit (MIT) and a set of Python skills (MIT). See
[THIRD_PARTY](../development/THIRD_PARTY.md). No vulnerability scan was made for this note.

## 8. Integrity and supply chain

- **Not signed.** The macOS Python binary has only an ad hoc signature.
- **No SBOM for the product.** Only cryptography, pydantic_core and rpds-py carry their own. `provenance.json` lists the Python
  packages, and `package-inventory.json` the SHA-256 of every file.
- **`plugin doctor`** compares the files with that inventory. It does not prove who made the package: for that,
  [build it yourself and compare](../pilot/ADMIN_GUIDE.md#verify-a-build).
- **Fixed version.** Install with `--ref agent-braid--v0.1.0-alpha.10`. Without it you get the `plugin-dist` branch, which still has alpha.9. Take
  `install.sh` at `10c36e9f445d19c93b0fae83f3f86e82452053f9`, because the tag has no installer.

## 9. More detail

[Privacy](PLUGIN_PRIVACY.md), [installation](NATIVE_PLUGINS.md), [release notes](RELEASE_NOTES_ALPHA10.md),
[administrator guide](../pilot/ADMIN_GUIDE.md), [security policy](../../SECURITY.md).
