# SPEC-046 validation procedures

## procedure_001

Describe native plugins, immutable workspace bindings, runtime provenance and scope boundaries.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_002

Bundle relocatable CPython and hash-locked tooling dependencies for macOS arm64 and Linux x86_64.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_003

Require explicit workspace IDs and preserve fixed roots, evidence isolation and existing grant checks.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_004

Suggest the current/registered repositories and scan only explicitly selected directories with bounded work and no symlink traversal.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_005

Preview and apply selected workspaces atomically, default to analysis and report required reconnection.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_006

Generate a native Codex package with five canonical skills plus separate setup onboarding.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_007

Generate equivalent Claude Code metadata and user-scoped marketplace distribution.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_008

Use native plugin lifecycle and receipt-owned legacy removal while retaining modified/shared files and private results.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_009

Build versioned marketplace artifacts, provenance and licenses; record clean package and native host observations separately.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_010

Update English installation/README, additive M4.5 references and governed GitHub records.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_011

Prepare listing, support/privacy/review material and identify partner eligibility for local MCP without claiming approval.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_012

Prepare directory/official-marketplace material, identify binary/size restrictions and record external review separately.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_013

Offer a POSIX curl entrypoint that uses native user-scoped plugin managers, requires no Python or sudo, and never starts a provider session.

Run focused plugin tests and the applicable installed/native procedure. Capture command, candidate/artifact hashes, environment, expected and actual outcome, negative controls and limits. Missing native/Linux/approval evidence remains pending.

## procedure_014

Run `python -m unittest tests.test_plugin_register tests.test_plugin_doctor` from a clone whose history has the published `0.1.0-alpha.9` tag, so that its registry reader is not skipped. Planned native part: with a build that has the command, run it in a repository with worktrees under an isolated home, reconnect the host and read `plugin-status`.

## procedure_015

Run `python -m unittest tests.test_plugin_delete_data`. Planned native part: under an isolated home, fill the stores with an installed build, run the dry run and the deletion, and list what is left. Never on a real installation without its user's explicit decision.

## Required controls

Preview without writes; digest drift; symlink and ownership refusal; malformed/oversize registry; duplicate worktrees; cancelled/bounded discovery; two workspace isolation; corrupt artifact/chunk and unknown workspace refusal; read-only default; concurrent setup; relocated/offline runtime; native install/update/remove; unrelated settings; installer missing hosts/noninteractive/repeat install. Run quick after increments and PR on a stable candidate.


## Concrete controls and observation boundaries

| Procedure | Reproducible source/control | Obtained / remaining |
| --- | --- | --- |
| 001 | spec.md, plan.md, tasks.md, contracts/interface.md, m45-alignment.md; Spec Kit preflight | Structural pass; semantic/founder acceptance separate. |
| 002 | build_native_plugin.py; test_plugin_package.py; bundled doctor in reproduce_native_plugin.py | Both pinned runtimes and locked wheels, relocation/space paths, inventory and source provenance obtained. |
| 003 | test_plugin_mcp.py; actual SDK auto/legacy and simultaneous connections in reproduction script | Explicit IDs, core values, foreign-resource refusal, stale binding and analysis default controls obtained. |
| 004 | test_plugin_registry.py discovery/worktree/budget/cancellation cases | Empty, unavailable, symlink, worktree and deduplication controls obtained; no home scan. |
| 005 | registry preview/apply/digest/mode/lock controls and setup skill | Actual native Codex setup cancellation, bounded discovery, preview/digest/apply and reconnection obtained; no human usability rating. |
| 006 | isolated Codex marketplace add, plugin add/list/remove via reproduction script | Actual manager installation plus app-server MCP handshake, six skills and five analysis tools on both targets; native macOS interactive analyze skill/MCP resource use obtained; Linux interaction not observed. |
| 007 | isolated Claude strict validate/install/details/list/uninstall | Six skills and connected bundled MCP on both targets; actual native macOS setup/analyze/reconnect/evidence journey passed after native login renewal. |
| 008 | test_plugin_legacy.py; reproduction uninstall state sentinel | Modified legacy bytes and application state retained; alpha.1 to alpha.2 native update and byte-identical registry/results obtained on macOS and emulated Linux. |
| 009 | build sourceCommit/sourceDirty, inventory/provenance/source SHA; both native records | Clean candidate and installed caches verified; published branch/tag and fresh public Git inventory plus curl install for both hosts on macOS/emulated Linux obtained. |
| 010 | README, INSTALL, NATIVE_PLUGINS, alignment, source reconciler | Publication-aligned English documentation and source map obtained; prior integrated audit operations empty and 15 Project task memberships read back; final allowlisted closures require merged clean sources and independent post-apply readback. |
| 011 | plugin-submissions/README.md OpenAI route; privacy/listing/reviewer material | Documentary preparation obtained; eligibility/contact/submission/approval pending T014. |
| 012 | same shared material and Anthropic limits; candidate largest-file inventory | Documentary preparation obtained; binary/size exception/account/submission/approval pending T015. |
| 013 | test_plugin_installer.py; real native commands in isolated profiles | Host preflight, no-provider behavior, repeat install, explicit ref ordering and dry-run obtained. |
| 014 | test_plugin_register.py; alpha.9 registry module loaded from its published bytes | Focused controls pass; native journey with a build remains. |
| 015 | test_plugin_delete_data.py; link, foreign-file, other-owner, unreadable, Finder-file, busy, changed and partial-failure controls | Focused controls pass in a temporary home; native journey with a build remains. |

Raw private transcripts are hash-bound in the public sanitized observation
records. Engineering failures were not hidden: the first archive extraction
refused cyclic upstream terminfo links; the build now omits that unused subtree
without relaxing extraction filters. Actual SDK startup first exposed snake-case
attribute access differences, then passed after correction. Earlier dirty builds
are engineering-only and do not substitute for the recorded clean candidate.

Current release observations and the actual publication blocker are recorded in
[release-acceptance.md](release-acceptance.md). Alpha.2 native records supplement
the earlier alpha.1 observations without changing historical M4.5 evidence.
