# ADR 0052: A lighter plugin package, with its source archive beside it

- **Status:** Proposed — decided by the tech lead agent under the owner's delegation of 2026-12-24 ([record](../development/plans/beta-package-split-20261228.md)), not by the owner. The owner accepted on that date new ADRs that do not touch the constitution (decision 9). That is not acceptance of this text.
- **Date:** 2026-12-29
- **Deciders:** the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24. Drafted by a Claude Opus 5.6 agent. That is evidence of authorship and decision by models, not a decision of the owner.
- **Constitutional articles:** 0, 13, 19, 20
- **Specification:** [SPEC-046](../../specs/046-native-ai-plugins/spec.md), amendment of 2026-12-29 and T024

## Context

[ADR 0024](0024-native-ai-plugins.md) decides that one native plugin ships with its own pinned CPython for macOS arm64 and Linux x86_64. It names download and storage as a cost. In `0.1.0-alpha.10` the package is a download of 108.9 MiB, and in Claude Code it takes 882 MiB of disk.

Two parts of that are not needed to run it: more copies of the interpreter in each runtime, and `sources/`, the archive with the corresponding source. The [decision of 2026-12-29](../development/plans/beta-package-split-20261228.md) has the measured sizes, the license reading, the acceptance checks and the risks.

## Decision

From the first build after `0.1.0-alpha.10`:

1. **What leaves the package.** `bin/python`, `bin/python3` and `lib/libpython3*` of both runtimes, and the directory `sources/`. Each runtime has one interpreter, `bin/python3.12`, which is the one that `launch` starts.
2. **Where the source is.** `agent-braid-<version>-source.tar.gz` is an asset of the GitHub release of the same tag. The build writes it beside the package. `correspondingSource` in `provenance.json` has its address and its SHA-256, and the README of the package gives the address and, as a second way, the source commit of the public repository. The asset stays while a tag or a branch serves the package, also after a withdrawal.

**What stays of ADR 0024.** Everything else: one plugin for both platforms, the hash-pinned runtime archives and wheels, the start without network, the complete inventory, the license texts, the workspace registry, the MCP contract, and no installation or session hooks. Its status does not change.

**What no longer describes the package.** ADR 0024 says "Include pinned relocatable CPython and tooling wheels". The CPython is still pinned and relocatable, but it is not the whole upstream runtime: the files of point 1 are missing, as Tcl/Tk and other unused parts already were in `0.1.0-alpha.10`. ADR 0024 does not say where the corresponding source is, so point 2 contradicts no sentence of it. Its text is not edited: the owner's decision 9 accepts edits under `docs/adr` for other items and new ADRs, and does not name this one.

## Alternatives considered

- **One package for each platform.** It saves 13 to 18 MiB more of download, for three packages, two more branches and a new installer default. Not chosen now; its design is in the appendix of the decision.
- **Leave out only the copies.** The download stays at 92.0 MiB, against 49.4 MiB with both changes.
- **Edit ADR 0024.** Not covered by decision 9.

## Consequences

- Positive: by the measurement of the decision, made on the files of `0.1.0-alpha.10`, the download goes to 49.4 MiB and the disk in Claude Code to 432 MiB. There is still one tag, one digest and one qualification.
- Negative: a person who has only the Git ref sees no source and must follow the README. A release needs one more asset, and it must stay available. Codex fetches every branch and tag, so its download hardly changes.
- Uncertain: this layout has not run on Linux. If Linux needs a copy, that copy stays.
- Compatibility: a script that calls the packaged `bin/python3` must call `bin/python3.12`. Published packages do not change, and those up to `0.1.0-alpha.10` keep their source in `sources/`.
- Security: the package digest covers `provenance.json`, and so also fixes the SHA-256 of the archive. A lost or replaced asset is detected by it, and a build of the source commit makes the archive again.
- Research: none.

## Validation

The six acceptance checks of the decision. SPEC-046 T024 stays open until they are recorded. The tests of the builder fail if a copy or `sources/` returns, or if the README lacks the address.

**The way back.** Before a publication, revert the change. After one, publish a new version with the old layout; a published tag is never moved.

## References

- [Decision on the weight of the package](../development/plans/beta-package-split-20261228.md) and [owner's delegation](../development/plans/beta-owner-delegation-20261224.md), decision 9
- [ADR 0024](0024-native-ai-plugins.md), [SPEC-046](../../specs/046-native-ai-plugins/spec.md), [release runbook](../tooling/RELEASE_RUNBOOK.md)
