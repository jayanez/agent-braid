<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# One package for each platform: decision draft of 2026-12-28

**Decided by the tech lead agent under the owner's delegation of 2026-12-24.** Draft by a model agent; no second agent has
reviewed it. No product code changed.

## Question and answer

Line T10-2a of the [acceptance lines](pilot-acceptance-lines-20261227.md) asks for one package for each platform. Its source
gives the reason: everybody downloads both runtimes. The message on other platforms is T10-2b, which is done.

**Decision: one Git ref for each platform, made from one build, with the same plugin name, marketplace name and layout. The package with
both runtimes stays on today's refs.** Two reductions go with it: the split alone leaves much of the weight.

## What weighs

MiB, from the files of the public tag of alpha.10: `git pack-objects` for the download, file sizes for the rest. "Disk" is what Claude
Code keeps: plugin, marketplace copy and Git objects.

| Package | Download | Plugin | Disk |
|---|---|---|---|
| Today, both runtimes | 108.9 | 365 | 882 |
| Both, without the copies below | 92.0 | 192 | 518 |
| macOS only / Linux only, nothing else changed | 81.1 / 88.8 | 140 / 227 | 405 / 585 |
| The same, without `sources/` | 38.5 / 46.2 | 140 / 227 | 319 / 500 |
| **The same, also without the copies** | **31.3 / 36.3** | **88 / 105** | **208 / 247** |

- `sources/` is 42.6 of the 108.9: more than one runtime.
- The copies are `bin/python`, `bin/python3` and `lib/libpython3*`. `launch` uses only `bin/python3.12`, and no other binary of the
  package links `libpython`. A macOS package without them passed `plugin doctor` (with a new inventory) and the corpus: 157 cases, 0
  false "safe". On Linux only the link tables were read.

## What the hosts do

Tried on macOS with Claude Code 2.1.358 and Codex 0.170.0: isolated homes, a small local Git fixture, no session. OpenCode was not
started; its row is from its documentation.

| | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Fetches | a shallow clone of one ref; `--sparse` made the checkout smaller, not the download | **every branch and tag**; with `--sparse`, only the files of the ref | not measured |
| Choice by platform in a catalog | none documented | none documented | none documented |
| Another ref for a known marketplace | refused until removed | refused until removed, also when only `--sparse` differs | another source string, so a **second** entry |
| Same version from another ref, after removal | the files were replaced | the files were replaced | not observed |

GitHub gives 374 MiB as the size of the repository, and each release adds to it. So Codex needs `--sparse` with any design.

Documentation: Claude Code [sources](https://code.claude.com/docs/en/plugins/marketplace-reference),
[versions and cache](https://code.claude.com/docs/en/plugins/loading),
[renames](https://code.claude.com/docs/en/plugins/host-marketplace) and [seeds](https://code.claude.com/docs/en/plugins/org);
[Codex](https://developers.openai.com/codex/plugins/build); [OpenCode](https://opencode.ai/v2/docs/plugins).

## Options

| | A. One ref per platform | B. One branch, a directory per platform | C. Launcher that downloads the runtime | D. Only less weight |
|---|---|---|---|---|
| User types | as today | another plugin name per platform | as today | as today |
| First download | 31 or 36 | both in Claude Code, unless each entry is a `git-subdir` source | small, then a runtime at the first start | 92, or 49 without `sources/` |
| Update, rollback, pin | as today, on another ref | `renames` maps an old name to one new name, not to one per platform | the host changes the launcher; we must manage the runtimes | as today |
| Shared home, second platform | a message; the package with both serves it | two plugins with one server name | a second download | works |
| Offline, proxy | Git only; offline once installed | as A | the first start needs the network and maybe a proxy rule | as A |
| Trust | a digest per package, of what is installed | one digest, but nobody installs the whole | we must write a verifier | one digest |
| Qualification | three packages of one run | two installs of one tree | also cut, changed or refused downloads | as today |
| alpha.9 and alpha.10 users | nothing changes until they choose | the installed name disappears | the network at the next start | nothing changes |

- **C is refused by existing rules:** SPEC-046 REQ-002 (self-contained, starts offline), its plan and the owner's disposition of 2026-10-19
  against "deferred runtime downloads".
- **B** changes the name that managed settings and the notices companion use.
- **D** does not meet the line, but its reductions are used here.

## The design

| Content | Tag | Branch |
|---|---|---|
| macOS arm64 | `agent-braid-macos-arm64--v<version>` | `plugin-dist-macos-arm64` |
| Linux x86_64 | `agent-braid-linux-x86_64--v<version>` | `plugin-dist-linux-x86_64` |
| Both, with `sources/` | `agent-braid--v<version>`, as today | `plugin-dist`, as today |

**Why the package with both stays.** Users of alpha.9, which is withdrawn, follow `plugin-dist` on either system and need the normal
update. It also serves a home shared by two systems, and an organization with one managed marketplace for both.

**What the user types.**

- `sh install.sh --host claude` follows the branch of this platform.
- `sh install.sh --host claude --version <version>` pins the tag of this platform.
- `--ref REF` stays literal, for the package with both and for older versions.
- Without the installer: today's host commands, with the ref of the platform.

**Lifecycle.** Update and uninstall do not change. To change ref, also to roll back, remove the marketplace and install again. For Codex
the installer adds `--sparse .agents/plugins --sparse plugins/agent-braid`. Registry, results and consents are outside the plugin.

**Wrong platform.** `launch` names the platform of the package, the one of the machine and the ref with both. The installer checks that
the installed plugin has the runtime of this machine.

**One build, three packages.** The builder makes the runtimes once and writes three trees. Files outside `runtime/`,
`provenance.json` and `package-inventory.json` must be equal in all three. The candidate is one run with three digests, all
published with one version. A change to one repeats all.

**Qualification.** Each package is checked by its own digest:

- a platform package on its system, with every check, sessions included;
- the package with both on both systems, without a session. The update by branch from alpha.9 is checked here.

The AXM-07 cells name the platform package. AXM-08 uses the platform tags, and the clone check of AXM-09 covers three tags. No
threshold changes.

**Trust.** The release page and record give three digests; the attestation, which is separate work, needs three subjects.

**Source code.** A platform package has no `sources/`. The README beside the binaries, the same in all three, says which tag has the
archive, and `provenance.json` gives its SHA-256. AGPL section 6(d) allows this with clear directions; that is a reading, not legal advice.

## What can go wrong

| Case | Answer |
|---|---|
| An alpha.9 or alpha.10 user reruns the new installer | Claude Code and Codex refuse the other ref. The installer prints the exact removal and rerun, and removes nothing itself |
| The same in OpenCode | By our entry code, the old server can win. The installer must find the first entry and stop with the removal command |
| `install.sh` on `develop` changes before the branches exist | Every new default installation fails. The default changes last |
| A managed setting names `plugin-dist`, or somebody goes back to alpha.10 | Both work, with both runtimes |
| One package is bad | Withdraw all three |

## Acceptance checks

1. Two clean builds give the same three digests, and the equality rule above holds in a test.
2. A platform package has one runtime, and starts offline from a path with spaces.
3. On the other platform `launch` ends with 2 and names both platforms; so does the installer check.
4. Installer tests with stub hosts: default, `--version`, literal `--ref`, the Codex options, and another source on each host.
5. On each host: install, update from alpha.9 and alpha.10, roll back, uninstall; no data lost, installed files equal to the digest. In Codex also with `core.autocrlf=true`.
6. Followers of `plugin-dist` with alpha.9 update by the normal command on both systems.
7. The corpus gives 0 false "safe" on each package, on real Linux too, without the copies.
8. Download and disk are measured and published for each package on each host.
9. The three public tags equal the three builds, and the source archive has the digest that each package gives.

## Pull requests, in order

1. This decision, a dated SPEC-046 requirement and task, and an ADR that amends ADR 0024.
2. Three packages: `build_native_plugin.py` with `launch`, `PLUGIN_PACKAGE_README.md`, tests.
3. Without the copies: the builder and its licence check. It can be left out alone if Linux fails.
4. Qualification: `plugin-build.yml`, `plugin-qualification.yml`, `qualify_beta_candidate.py`, `check_notices_release.py`,
   `reproduce_native_plugin.py`. Three digests; the source archive as an input; the companion variants on every package.
5. `install.sh` and its tests, with the default still `plugin-dist`.
6. `RELEASE_RUNBOOK.md`: three commits, tags, comparisons and withdrawals. A platform commit has the tip of its own branch as parent.
7. After the platform branches exist: the default of `install.sh`, the README and `NATIVE_PLUGINS.md`.

PRs 1 to 6 come before the candidate is fixed. The platform branches wait for the condition of a move of `plugin-dist`: install, update and
rollback without loss on the three hosts. Until then only tags exist.

## How to undo it

Before a publication: revert the pull requests. Afterwards: set the default of `install.sh` back to `plugin-dist` and put the package with
both on the platform branches as their next commit, so that their followers keep a working plugin. Published tags stay.
