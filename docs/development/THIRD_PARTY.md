# Spec Kit provenance and adaptations

Source: [GitHub Spec Kit v1.0.7](https://github.com/github/spec-kit/tree/v1.0.7),
commit `fe1d00e3ccaf495880aaf90fb0e17679e82f065b`, copyright GitHub, Inc.
The full [MIT notice](../../LICENSES/Spec-Kit-MIT.txt) is retained.

Unmodified `.specify/scripts/python/` and `.specify/scripts/bash/` helpers are
copied from the pinned official scaffolding.
Integration state and skill frontmatter are produced with its official adapters.
Base templates are generated copies of our overrides. Commands are complete
Agent Braid replacements with shared gates inserted before command actions; no
upstream constitution-editing workflow is retained. The bundled automated workflow
is not installed. No third-party trademark license or endorsement is implied.

Our generator/validators/tests are AGPL-3.0-only. Our editorial overrides and
generated policy bodies are CC-BY-SA-4.0 under the repository license map.
Copyright © 2026 Juan Antonio Yáñez García. Generated metadata's `github-spec-kit`
identifies adapter provenance, not authorship of our command instructions.
`generation.json` records the exact source/output hashes. Regenerate rather than
editing generated outputs; preserve upstream MIT notices on redistribution.

## Market trends report template

An earlier private revision of `reports/agent-braid-market-trends-2026.pptx` was
derived from **Market Industry Trends Report**, distributed in OpenAI Templates
plugin 0.1.1 with a `Proprietary` plugin license. The source template was not
copied into this repository, but the derivative remains in historical Git objects.
This notice records provenance; it does not grant additional rights or imply
OpenAI endorsement.

The current PPTX and PDF were recreated from a blank presentation with an
independently designed visual system and no template layouts or metadata. Their
cover artwork was generated specifically for Agent Braid. They are governed by
the repository license map. This replacement does not by itself authorize
redistribution of the earlier historical derivative.

Until applicable rights are documented or a separately approved history
operation resolves the historical object, public research-preview distribution
must use the clean-export procedure in
`docs/releases/RESEARCH_PREVIEW_PROPOSAL.md`. The existing private repository
must not be made public merely because the current tree is redistributable.

## Braid Harness offline foundations

Pinned source: `google-research/harness2` at
`1cfe254e8d25b15f37048c3730134686abe60335`, Copyright 2026 Google LLC,
Apache-2.0. The complete upstream license is retained in
[`LICENSES/Harness2-Apache-2.0.txt`](../../LICENSES/Harness2-Apache-2.0.txt).
The inspected root source tree has no NOTICE file. Preserve applicable upstream
notices on adapted source portions and prominent changed-file notices. File-level
Apache terms are exceptions under the existing repository license map, not a
relicensing of unrelated Agent Braid code or documentation.

The [reviewed inventory](../../specs/048-harness-variant-laboratory/kickoff-decision.md)
binds complete original file hashes. Selected seams are `core/spec.py` typed
views and `core/runmark.py` fingerprint/completion identity for
`agent_braid/harness_manifest.py`; `core/tree.py` bounded surface/import structure
for `harness_surface.py`; and `core/ledger.py` stage/accounting concepts for
`harness_admission.py`. SPEC-050 adds one Apache-2.0 adapted file,
`agent_braid/harness_search.py`, which adapts the `core/recursion.py`
run_sequential/run_parallel stage structure, the `core/selection.py`
base-inclusive pool and the `core/ledger.py` reservation identity; its header
and `_PROVENANCE` record the upstream notice and the changes. The other SPEC-050
harness modules are original AGPL-3.0-only code with no upstream bytes. Adaptations replace upstream assumptions with full
SHA-256 manifests, positive inventories, protected layers, zero-launch offline
limits and operator-owned reservation semantics. Each module identifies its
actual adaptation; task evidence records the implemented portions and deltas.
Original project tests retain their stated project license.

No benchmark stack, bundled dataset, third-party runner patch, bypass launcher,
upstream documentation/artwork or branding is imported. Other upstream assets
have no rights or execution clearance from this bounded inventory.

## Braid Harness integrity guards (SPEC-092)

SPEC-092 adapts ideas only; no upstream code, text or data is copied. Each
guard, lint and policy is original AGPL-3.0-only code written from the
specification in `specs/092-harness-integrity-guards/`, and uses only the Python
standard library. The sources below were read at the pinned commits to design the
rule catalogues and thresholds:

- [affaan-m/ECC](https://github.com/affaan-m/ECC) at
  `4adeee6732a12d1540f49a4d50a38ce8c97f9a53`, MIT. Ideas adapted: the protected
  configuration and no-verify deny list (G1), the fact-forcing pre-mutation gate
  (G3), the context-selection floor and margin (G5), the context-threshold
  checkpoint (G6), and the security-scan catalogue and hook fingerprint (G7). The
  `skills/osint-investigation` folder is CC BY-SA 4.0 and was not used.
- [Gn0m0-dei/the-forgerdr](https://github.com/Gn0m0-dei/the-forgerdr) at
  `252bc964184966f59d4f94dfc753d0580287d55a`, MIT. Ideas adapted: the Bash guard
  (G1), hidden-Unicode scrubbing (G2), the question-in-chat stop check (G4) and the
  gate lint over skills (G8).
- `google-research/harness2` reviewed range `1cfe254..6868817`
  (`6868817518876de8fd170c6a8354daca273b6191`), Apache-2.0. The dispositions are
  recorded in
  `specs/048-harness-variant-laboratory/research-evidence/source-identity.json`
  (`reviewedThrough`) and `upstream-adaptation.md`. SPEC-092 implements the
  adopted behaviours as original code (for example an all-failed proposer round
  is inconclusive and carries a `proposerFailed` count, bounded retry feedback in
  `SearchContext`, and a per-attempt isolation environment in the Codex adapter). The existing header of
  `agent_braid/harness_search.py` keeps the Apache-2.0 notice for the SPEC-050
  adaptation; no new upstream bytes are added.

Because no MIT code is ported, no upstream MIT notice is carried in the source
files, and no new file is added under `LICENSES/`. If code is ever ported from the
MIT sources, its notice must be retained in the file and listed here first.
The SPEC-050 Apache-2.0 adaptation in `agent_braid/harness_search.py` is recorded in
the Braid Harness offline foundations section above.

## Three.js (activity viewer)

Pinned source: npm package `three` 0.186.0 (r186), tarball
`https://registry.npmjs.org/three/-/three-0.186.0.tgz`, registry integrity
`sha512-cr/fIM2ddMSVbYVgkfD4jLJv7Fh/8ZTjvo+7gQeSVGUZHxpx9FDwoL5iC7hUz/LiRA8wMbqfnb90xKfm1/HHkQ==`,
Copyright © 2010-2026 three.js authors, MIT. The upstream license is retained in
[`LICENSES/three-MIT.txt`](../../LICENSES/three-MIT.txt) and next to the files.
Decision: [ADR 0033](../adr/0033-vendored-threejs-mit-boundary.md).

Exactly three prebuilt ES module files are vendored, byte-identical to the
tarball, under `integrations/agent-braid-view/web/vendor/three/`: `three.module.js`
and `three.core.js` (from `build/`) and `addons/controls/OrbitControls.js` (from
`examples/jsm/controls/`), plus `LICENSE`. `OrbitControls.js` keeps the bare
specifier `three`, resolved by the import map that T025 adds to the viewer page. The
SHA-256 of every file is in `integrations/agent-braid-view/web/vendor/manifest.json`;
the provenance receipt
[`specs/061-activity-viewer/evidence/vendor-threejs-20261102.json`](../../specs/061-activity-viewer/evidence/vendor-threejs-20261102.json)
records that the tarball matches the registry integrity and that the vendored
bytes equal the extracted files. Other upstream files, post-processing addons and
other third-party web code are not vendored; updates repeat the manifest and the
receipt and require review.

## Braid Lightning (microsoft/agent-lightning)

Pinned sources: `microsoft/agent-lightning` `main` at
`bc3a9e80417d731744040df5d37117f9cc48005f` (v1.0.3) and `v0.x` at
`6db3c73dc0af2e50fe80e56873a57c1703f1b2a7`, Copyright (c) Microsoft Corporation,
MIT License. The complete upstream license is retained in
[`LICENSES/Agent-Lightning-MIT.txt`](../../LICENSES/Agent-Lightning-MIT.txt).
Every adapted module keeps `SPDX-License-Identifier: AGPL-3.0-only` and a
prominent notice naming the upstream path, commit, copyright holder and MIT
license, plus a summary of changes. MIT terms apply to the adapted upstream
portions; they do not relicense unrelated Agent Braid code or documentation.
The licensing record is [ADR 0040](../adr/0040-braid-lightning-mit-vendoring.md)
(Proposed).

The [reviewed inventory](../../specs/070-braid-lightning-foundations/third-party-inventory.md)
binds complete original file hashes and maps each upstream file to its Agent
Braid module. Adaptations replace Pydantic, FastAPI, Hydra and Kubernetes with
standard-library dataclasses, private JSON-lines files and a closed JSON
configuration; content-bearing payloads become digests. No verl, vLLM, torch,
Ray, tracer, `.poml` tooling, example, dataset, documentation, dashboard or
branding is imported. The name "Braid Lightning" credits the upstream project
and implies no endorsement by Microsoft.

## Acorn (Codex code-mode cell parser)

Pinned source: npm package `acorn` 8.19.2, tarball
`https://registry.npmjs.org/acorn/-/acorn-8.19.2.tgz`, registry integrity
`sha512-UlXz1bm+5jr58+6wbIbp2doUeFW8j+aQzLQjdP5o3jymYJ4GzQcYgqEKrMXG+4GSaQ3UB6pF6TmtxQwLmLq6gA==`,
Copyright (C) 2012-2022 by various contributors (see AUTHORS), MIT. The upstream license
is retained in [`LICENSES/acorn-MIT.txt`](../../LICENSES/acorn-MIT.txt) and next to the
files. Decision: [ADR 0048](../adr/0048-vendored-acorn-cell-parser.md) (founder decision
of 2026-12-18).

Exactly two files are vendored, byte-identical to the tarball, under
`scripts/vendor/acorn/`: `acorn.js` (from `dist/`) and `LICENSE`. Their SHA-256 are in
`scripts/vendor/acorn/manifest.json`, which also records the downloaded tarball's SHA-512
(equal to the registry integrity, checked before extraction). The parser is used only by
`scripts/spec080_js_cells.py` to parse Codex code-mode cells under node 18 or newer; the
module pins the file's SHA-256 and the Acorn version. Other upstream files, the command
line tool and the ES module build are not vendored; updates repeat the manifest and the
provenance check and require review.

## Libraries inside the Python runtimes of the plugin

The plugin carries CPython 3.12.15 of `python-build-standalone`, release 20261013, for macOS arm64 and Linux x86_64. The
archives and their SHA-256 are in `integrations/agent-braid/plugin/runtime-lock.json`. They contain other libraries, for
example OpenSSL, but only the license text of CPython. The list of those libraries and their texts are in
`integrations/agent-braid/plugin/runtime-licenses/`, and the package has them in `LICENSES/runtime/`.

- **Source.** `libraries.json` names, per platform, the full archive of the same release and its SHA-256, which is also in
  the `SHA256SUMS` file of that release. Nothing of it was executed. The texts are unmodified copies of its
  `python/licenses/`, which are the same for both platforms. The libraries linked into each extension module are from
  `build_info` in its `python/PYTHON.json` (the entries that have `path_static`).
- **Versions.** They are from the build data of that release (`downloads.json`). All except libuuid and libedit also write
  their version into the binary, and it was the same there.
- **Not in the package.** Tcl/Tk with `tkinter`, IDLE and `turtle`, the interface to Berkeley DB (`_dbm`) and `ensurepip`.
  Nothing in the package imports them, and the build stops if a package starts to. X11 and Berkeley DB leave with them.
  Since 2026-12-29 the build also leaves out the other copies of the interpreter (`bin/python`, `bin/python3`,
  `lib/libpython3*`). `bin/python3.12` contains the same libraries, so every text stays.
- **List of components.** Since 2026-12-29 the build writes `sbom.cdx.json` (CycloneDX 1.6) into the package, from these two lists,
  the metadata of the Python packages and the manifest of the vendored Three.js. It repeats `notListed`.
- **Rust crates.** The wheels of cryptography, pydantic_core and rpds-py name the crates compiled into them in
  `dist-info/sboms`, the same ones on both platforms, but carry no text of them. `crates.json` lists those 139 crates, and
  `crates/` has their 72 different license files. Each archive came from `static.crates.io`, was only read, and has the
  SHA-256 that both the SBOM and the index of the registry give. The files are unmodified copies: all with a name such as
  `LICENSE`, `COPYING`, `COPYRIGHT` or `UNLICENSE`, and the `AUTHORS` file of `r-efi`, which holds its license. One archive,
  `wit-bindgen-rt` 0.39.0, has no license file. It is marked so, with the license that it declares and the standard text of
  Apache-2.0 with the LLVM exception, and no copyright line was added. The SBOMs also name crates that only the build of a
  wheel uses; they are listed too. The crates of the wheels themselves are under `ownCrates`; the license files of each wheel
  cover them.
- **Not covered.** `notListed` in `libraries.json` says it: notices that stand only inside the source files of a crate, what
  a compiler adds (compiler-rt, libgcc, the Rust standard library), and some code in the source tree of CPython.

The build compares the lists with the runtime that it has assembled. It stops when the archive is another one, when a linked
library has no text, when there is a native file that the list does not know, and when a Python package has no license file.
It also stops when an SBOM names a crate that `crates.json` does not have with the same version and archive SHA-256, when a
wheel has other SBOM files than the list says, and when a text does not have its SHA-256. Only files that Git tracks are
copied, and the check reads the copies. To change the runtime or a wheel with native files, read the new archives in the
same way and update the lists; the message of the build names the first part that is missing.
