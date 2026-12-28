<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# One package for each platform: decision draft of 2026-12-28

**Decided by the tech lead agent under the owner's delegation of 2026-12-24.** A second agent reviewed the first version.
No product code changed.

Line T10-2a of the [acceptance lines](pilot-acceptance-lines-20261227.md) asks for this, because everybody downloads both runtimes.

**Decision (option A): one Git ref for each platform, made from one build, with the same plugin and marketplace names. The package with
both runtimes stays on today's refs.**

## What weighs

MiB, from the tag of alpha.10: `git pack-objects` for the download, file sizes for the rest. "Disk" is plugin, marketplace copy and Git
objects in Claude Code; `NATIVE_PLUGINS.md` says 920 because it counts disk blocks (the plugin: 381, not 365).

| Package | Download | Plugin | Disk |
|---|---|---|---|
| Today, both runtimes | 108.9 | 365 | 882 |
| Both, without the copies below | 92.0 | 192 | 518 |
| macOS; Linux | 81.1; 88.8 | 140; 227 | 405; 585 |
| Also without `sources/` | 38.5; 46.2 | 140; 227 | 319; 500 |
| **Also without the copies** | **31.3; 36.3** | **88; 105** | **208; 247** |

- `sources/` is 42.6 of the 108.9; the macOS runtime is 38.0 and the Linux one 45.7.
- The copies are `bin/python`, `bin/python3` and `lib/libpython3*`. `launch` uses only `bin/python3.12`, and no other binary links
  `libpython` (on Linux only the link tables were read). A macOS package without them passed `plugin doctor`, with a new inventory, and the
  corpus: 157 cases, 0 false "safe".

## What the hosts do

Tried on macOS in isolated homes, with a local Git fixture and no session: Claude Code 2.1.358, Codex 0.170.0 and `plugin add` of OpenCode
2.1.4.

- **Claude Code** makes a shallow clone of one ref. It refuses another ref until the marketplace is removed; then the same
  version from that ref replaced the files.
- **Codex** fetches **every branch and tag**; with `--sparse`, only the files of the ref. Another ref: as Claude Code, also when only
  `--sparse` differs. The repository has 374 MiB (GitHub), so Codex always needs `--sparse`.
- **OpenCode** adds a **second** entry for another ref. Its download was not measured.

No documented catalog field chooses by platform. Two sources that only Claude Code has are not used: `command` runs a command on each
machine, and `disableCommandPluginSources` blocks it; `archive`, a zip whose `sha256` the host checks, is a second channel to qualify.

Documentation: Claude Code [sources](https://code.claude.com/docs/en/plugins/marketplace-reference),
[versions](https://code.claude.com/docs/en/plugins/loading), [renames](https://code.claude.com/docs/en/plugins/host-marketplace),
[policy](https://code.claude.com/docs/en/plugins/org); [Codex](https://developers.openai.com/codex/plugins/build);
[OpenCode](https://opencode.ai/v2/docs/plugins).

## Options

| | A. One ref per platform | B. One branch, a directory per platform | C. Launcher that downloads the runtime |
|---|---|---|---|
| User types | as today | another plugin name, also in managed settings | as today |
| First download | 31 or 36 | both in Claude Code, or one with `git-subdir` sources | small, then a runtime |
| Update, rollback, pin | as today, on another ref | `renames` maps an old name to one new name | we manage the runtimes |
| Shared home, second platform | use the package with both | two plugins, one server name | a second download |
| Offline, proxy | Git only; offline once installed | as A | the first start needs the network |
| Trust | a digest per package | a digest of more than is installed | our own verifier |
| Qualification | three packages of one run | two installs of one tree | also cut or changed downloads |
| alpha.9 and alpha.10 users | nothing changes until they choose | the installed name disappears | need the network |

- **C is refused** by SPEC-046 REQ-002 (self-contained, starts offline) and the owner's disposition of 2026-10-19 against "deferred runtime
  downloads".
- **D, only less weight in the present package:** 92, or 49 without `sources/`; all else as today. It does not meet the line.

## The design

- macOS arm64: tag `agent-braid-macos-arm64--v<version>`, branch `plugin-dist-macos-arm64`.
- Linux x86_64: tag `agent-braid-linux-x86_64--v<version>`, branch `plugin-dist-linux-x86_64`.
- Both, with `sources/`: `agent-braid--v<version>` and `plugin-dist`, as today.

None of the three has the copies.

**The package with both stays** for alpha.9 users, who follow `plugin-dist` on either system, for a home shared by two systems, and for one
managed marketplace on both.

**What the user types.**

- `sh install.sh --host claude` follows the branch of this platform; `--version <version>` pins its tag.
- `--ref REF` stays literal, for the package with both and for older versions.
- For Claude Code, `--version` and a literal tag of each kind keep today's check: exit 2 when the host reports another version or none.
- Without the installer: today's commands with the ref of the platform. For Codex, also in the installer:
  `codex plugin marketplace add <URL> --ref <ref> --sparse .agents/plugins --sparse plugins/agent-braid`.

**Lifecycle.** Update and uninstall do not change. To change ref or roll back, remove the marketplace and install again; user data stays.

**Wrong platform.** `launch` names both platforms and the ref with both runtimes. The installer checks that the installed plugin has the
runtime of this machine.

**One build, three packages.** The builder makes the runtimes once. Files outside `runtime/`, `sources/`, `provenance.json` and
`package-inventory.json` are equal in all three. One run gives three digests with one version; a change to one repeats all.

**Qualification,** by digest: a platform package on its system, with every check, sessions included; the package with both on both systems,
without a session. AXM-07 names the platform package, AXM-08 uses the platform tags, and AXM-09 clones three tags. No threshold
changes. The release page gives three digests; the attestation needs three subjects.

**Source code.** The README in every package says which tag has the source archive, and `provenance.json` gives its SHA-256. We read AGPL
section 6(d) as allowing this with clear directions; this is no legal advice.

## What can go wrong

- **An alpha.9 or alpha.10 user runs the new installer.** Claude Code and Codex refuse the other ref; it prints the removal and the rerun.
- **The same in OpenCode.** By our entry code, the old server can win, so the installer stops at the first entry with the removal command.
- **A Codex marketplace was added without `--sparse`.** The same ref is refused too, with the same message.
- **`install.sh` changes before the branches exist.** New installations fail, so the default changes last.
- **A managed setting names `plugin-dist`, or somebody goes back to alpha.10.** Both work.
- **One package is bad.** Withdraw all three.

## Acceptance checks

1. Two clean builds give equal digests; a test holds the equality rule.
2. A platform package has one runtime, and starts offline from a path with spaces.
3. On the other platform `launch` ends with 2 and names both; so does the installer check.
4. Installer tests with stub hosts: default, `--version`, literal `--ref`, the Codex options, another source on each host; exit 2 when
   Claude Code reports another version or none, for each kind of tag.
5. On each host: install, update from alpha.9 and alpha.10, roll back, uninstall; no data lost, files equal to the digest. In Codex also
   with `core.autocrlf=true`.
6. Alpha.9 on `plugin-dist` updates by the normal command on both systems.
7. The corpus gives 0 false "safe" on each package, on real Linux too.
8. Download, disk and time to a first answer are published for each package.
9. The public tags equal the builds, and the source archive has the digest in each package.

## Pull requests, in order

1. This decision, a SPEC-046 requirement and task, and an ADR that amends ADR 0024.
2. Three packages: `build_native_plugin.py` with `launch`, `PLUGIN_PACKAGE_README.md`, tests.
3. Without the copies: the builder and its licence check. Dropped if Linux fails.
4. Qualification: `plugin-build.yml`, `plugin-qualification.yml`, `qualify_beta_candidate.py`, `check_notices_release.py`,
   `reproduce_native_plugin.py`.
5. `install.sh` and its tests, with the default still `plugin-dist`; `measure_first_answer.py`, its test and `pilot-first-answer.yml`, which
   today refuse the `_` of `x86_64` (the script also a guide line with `--version`). A candidate branch is still measured with `--ref`.
6. `RELEASE_RUNBOOK.md`: three commits, tags, comparisons and withdrawals, with the parent rule below.
7. With the release texts: `docs/pilot` (install line, sizes, managed settings, `sources/`), `DATA_AND_LICENSE_NOTE.md` (sizes,
   `sources/`), and the tag in `try_managed_settings.py`.
8. After the platform branches exist: the default of `install.sh`; the README and `NATIVE_PLUGINS.md`, with the Codex command above.

PRs 1 to 6 precede the candidate. Until install, update and rollback pass without loss on the three hosts, only platform tags exist.

**Parent of a platform commit.** While its branch does not exist: none for the first, then the commit of the previous tag of that platform;
runbook steps 5 and 6 check that the branch is absent. Afterwards: the tip of the branch, as today.

## How to undo it

Before a publication: revert the pull requests. Afterwards: set the default back to `plugin-dist` and make the package with both the next
commit of the platform branches; tags stay.
