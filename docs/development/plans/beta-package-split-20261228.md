<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# The weight of the plugin package: decision of 2026-12-29

**Decided by the tech lead agent under the owner's delegation of 2026-12-24.** It replaces the draft of 2026-12-28, which chose a package
for each platform (option A). No product code has changed.

**Decision (option D): the beta stays one package with both runtimes. It loses the copies of the interpreter, and the source archive moves
to the GitHub release.**

**Line T10-2a of the [acceptance lines](pilot-acceptance-lines-20261227.md), "one package for each platform", is NOT met.** This decision
answers it in another way, and the owner will be told. Option A stays designed in the appendix.

## Sizes

MiB, from the tag of alpha.10: `git pack-objects` for the download, file sizes for the rest. "Disk" is plugin, marketplace copy and Git
objects in Claude Code.

| Package | Download | Plugin | Disk |
|---|---|---|---|
| Today | 108.9 | 365 | 882 |
| Without the copies | 92.0 | 191 | 518 |
| **D: also without `sources/`** | **49.4** | **191** | **432** |
| A: macOS; Linux | 31.3; 36.3 | 88; 105 | 208; 247 |

D keeps one tag, one digest and one qualification, and nobody changes ref. A saves 13 to 18 MiB more, for three packages, two more branches
and a new installer default.

The copies are `bin/python`, `bin/python3` and `lib/libpython3*`. `launch` uses only `bin/python3.12`, and no other native file names
`libpython`. On macOS, alpha.10 with this layout and a new inventory passed `plugin doctor` without network, and the corpus with 0 false
"safe" in 157 cases. Linux was not run.

## Hosts

- **Claude Code** makes a shallow clone of the ref, so it gets the whole saving.
- **Codex** fetches every branch and tag (374 MiB), so its download hardly changes.
- **OpenCode:** not measured.

## What changes

- **Builder.** It leaves the copies out, and its licence check no longer accepts them. The archive goes to `<output>-source/`, outside the
  tree and its `treeSha256`.
- **Provenance.** `correspondingSource` has the release address and the SHA-256, so the package digest also fixes the archive.
- **Launch.** No change.
- **Licence notices.** All stay in the package: `python3.12` still contains the same libraries.
- **Qualification.** `qualify_beta_candidate.py` takes the installer and the corpus from the archive inside the build. It gets
  `--source-archive`, checked against `provenance.json` before unpacking; baselines with `sources/` still pass, and a baseline without it needs no
  archive (a test covers both). `plugin-build.yml` and
  `plugin-qualification.yml` carry the archive beside the build. All this goes in the builder's pull request.
- **`RELEASE_RUNBOOK.md`.** Step 7 ("No assets") uploads the archive directly after the tag and checks an anonymous download. Step 9 gets a
  tracked `README.md` for `plugin-dist`, the only file that comparisons leave out. Step 10 keeps the asset, and returns a moved branch to
  the last good package by a new commit; whether hosts accept the lower version is untried.
- **Documents.** Dated notes in SPEC-046 and ADR 0024 (native plugins); `NATIVE_PLUGINS.md`; with the release texts, `DATA_AND_LICENSE_NOTE.md` and
  `docs/pilot`. **Note of 2026-12-29:** ADR 0024 gets no note, because point 9 of the owner's delegation does not cover an edit of it.
  The new [ADR 0052](../../adr/0052-lighter-plugin-package.md) records the change instead.

## Where the source is

`agent-braid-<version>-source.tar.gz` is an asset of the release of the same tag. The package README gives its full address, points to the
SHA-256 in `provenance.json`, and names a second way: this public repository at `sourceCommit`.

A person who gets only the Git ref sees no source, but finds these directions in `plugins/agent-braid/README.md`. The second way covers the
minutes between tag and release.

We read AGPL section 6(d) as allowing another server, with clear directions beside the object code, for as long as needed. So the asset stays
while a tag or branch serves the package, also after a withdrawal. This is no legal advice.

## Acceptance checks

1. Two clean builds give equal digests and archives.
2. Tests fail if a copy or `sources/` returns, or the README lacks the address.
3. On macOS and real Linux: offline start from a path with spaces, `plugin doctor`, corpus with 0 false "safe".
4. On the three hosts, with this digest: install, update from alpha.9 and alpha.10, roll back, uninstall; no data lost. Only then may
   `plugin-dist` move.
5. The public tag equals the build, and the anonymous download has the SHA-256 of the installed package.
6. Download, disk and time to a first answer are published.

Without a Linux session, Linux is not a claimed AXM-07 cell. No threshold changes.

## Risks and undo

- **The asset is lost or replaced.** The SHA-256 shows it; a build of `sourceCommit` makes it again.
- **Linux needs a copy.** Check 3 fails, and that copy stays.
- **A user's script calls the packaged `bin/python3`.** The release notes name `python3.12`.

**Undo:** before a publication, revert; afterwards, a new version with the old layout.

## Appendix: option A, for later

One build gives tags `agent-braid-<platform>--v<version>` and branches `plugin-dist-<platform>`; the package with both keeps today's refs.
`install.sh` follows the platform branch, `--version` pins its tag, `--ref` stays literal. Corrections from the review:

- The three tags are published together. A branch moves only when its own package passed check 4.
- `runtime/<platform>` is identical, with modes, in both packages that have it.
- A managed setting that names `plugin-dist` refuses the new default: without `--ref`, the installer keeps the existing ref, and a policy
  message never leads to advice to remove.
- After a withdrawal, each moved branch gets the last good package, at first the one with both. An undo needs a new version.
- Without a Linux session, the Linux tag says so, and its branch and default wait.
- Each branch has a tracked README.
- The version check covers every kind of tag, `measure_first_answer.py` accepts `_`, Codex gets `--sparse`, and the default changes last.
- Files outside `runtime/`, `sources/`, `provenance.json` and `package-inventory.json` are equal in all packages.
- The first commit of a platform branch has no parent, and the release checks that the branch is absent; later ones follow the last tag.
- Claude Code and Codex refuse another ref until the marketplace is removed. OpenCode adds a second entry and the old server can win, so
  the installer stops at the first one.
- On the wrong platform, `launch` and the installer name the platform of the package and the ref with both.
- The full draft of A is in the pull request of this decision.
