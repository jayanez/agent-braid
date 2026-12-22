# ADR 0048: MIT boundary for a vendored Acorn parser and node in CI

- **Status:** Accepted — by explicit founder decision on 2026-12-18 (founder's answer, verbatim: "Vendored Acorn + ADR 0048 (Recomendado)")
- **Date:** 2026-12-18
- **Deciders:** Juan Antonio Yáñez García (founder)
- **Constitutional articles:** 21
- **Specification:** [SPEC-080](../../specs/080-harness-skill-every-host/spec.md) (task T010)

## Context

Codex 0.170 runs its current models in code mode: the model sees one freeform tool,
`exec`, whose input is JavaScript, and reaches every effect through nested
`tools.<name>(...)` calls. Most nested calls leave no item on the `--json` stream, so
the held-out run of SPEC-080 T010 can only score a Codex cell by reading the cell
itself. A first rule that checked the raw text lexically was shown unsound by two
independent reviews: a computed key in a destructuring pattern, a binding named `of`
or `await` before `[`, and property-descriptor access with names built by
`decodeURIComponent` each passed it and reached a hidden nested tool. A lexical rule
cannot decide which JavaScript is harmless; the owner decided (2026-12-18, decision 5)
to replace it with a positive list over the syntax tree of a real parser.

The repository has no Node toolchain. ADR 0033 vendored Three.js as static files and
rejected "npm and a bundler" because it adds Node to the toolchain and CI. Parsing the
cells needs a JavaScript parser, and writing one in Python would repeat the original
mistake (a hand-made approximation of the language). `GOVERNANCE.md` requires an
explicit founder decision and a permanent record for a license boundary change; ADR 0012
and ADR 0033 are the precedents for MIT material.

## Decision

1. Vendor exactly two files from the npm package `acorn` at the pinned version 8.19.2,
   unmodified:
   - `package/dist/acorn.js` as `scripts/vendor/acorn/acorn.js` (the CommonJS build);
   - `package/LICENSE` as `scripts/vendor/acorn/LICENSE`, with a byte-identical copy at
     `LICENSES/acorn-MIT.txt`.
   Any other file, including the ES module build, the command line tool and the type
   declarations, needs an amendment of this decision.
2. Pin the file twice. `scripts/vendor/acorn/manifest.json` records the package, version,
   tarball URL, the registry integrity, the SHA-512 of the downloaded tarball and the
   SHA-256 of both files. `scripts/spec080_js_cells.py` carries `ACORN_VERSION` and
   `ACORN_SHA256` as constants (so a change to the file also changes the rule's source
   hash) and checks the file's hash and the version reported by the parser on every use.
3. `scripts/spec080_js_cells.py` runs the parser under node (major 18 or newer) in a
   separate process: fixed argument vector with code generation from strings disabled and
   a 128 MiB heap, a temporary working directory and home, an environment of `PATH` and
   `HOME` only, a 20 second timeout, and a 16 MiB output cap. The cell text is data on
   standard input and is never executed. The `ast-allowlist/v1` rule then accepts a cell
   only if its syntax tree is made of allowed node types in allowed shapes; anything else
   stops. The `LICENSE` paragraph carves `scripts/vendor/acorn/**` out of the `scripts/**`
   AGPL mapping as MIT-covered third-party material; `NOTICE`, the license markers in
   `scripts/validate_repository.py` and `docs/development/THIRD_PARTY.md` gain entries, as
   for ADR 0012 and ADR 0033.
4. Relax the rejection in ADR 0033 ("adds Node to the toolchain and CI") for exactly this
   case: the `tests` job of `.github/workflows/validate.yml` sets up node 22 with
   `actions/setup-node` pinned by commit SHA, and sets `AGENT_BRAID_REQUIRE_NODE=1` so
   that the parser tests fail instead of skipping when node is missing. The owner command
   `scripts/spec080_t010_run.sh` requires node 18 or newer on `PATH`. This introduces no
   package manager, lockfile, bundler or other npm dependency, and it does not approve
   any other use of node.
5. Provenance receipt (obtained by the agent on 2026-12-18, no owner step): the tarball
   was downloaded from the URL above; its SHA-512 (`sha512-UlXz1bm+5jr58+6wbIbp2doUeFW8j+aQzLQjdP5o3jymYJ4GzQcYgqEKrMXG+4GSaQ3UB6pF6TmtxQwLmLq6gA==`,
   hex `5255f3d5b9bee63af9f3eeb06c86e9d9da147855bc8fe690ccb42374fe68de3ca6609e06cd071882a10aacc5c6fb8192690dd407aa45e939adc50c0b98baba80`)
   equals the npm integrity before anything was extracted; the two files were extracted
   into a fresh empty directory and are byte-identical to the vendored files (SHA-256
   `840268a5cb67a29a8a1e69db9fd1ed42bcb21f0ba9946c23e557c108247960dc` for `acorn.js`,
   `76a876cf886ff9be2a8b5e2e86514fed06223c8c9f0c1e9ee9606e93841e00b7` for `LICENSE`);
   nothing from the package was executed except loading `acorn.js` under node as the
   parser. A hash test alone cannot detect a change that edits both a file and the
   manifest; updates repeat the download, the receipt and a review.

## Alternatives considered

- **Keep and extend the lexical rule.** Rejected: two reviews found bypasses; each fix
  was another guess about what the language can express.
- **A parser written in Python or an existing Python JavaScript parser.** Rejected: a
  hand-written parser repeats the approximation problem; the published Python parsers
  are unmaintained, lag the language and would be a new runtime dependency.
- **Run the cell to see what it does (`vm`, `new Function`, a sandbox).** Rejected: it
  executes untrusted model output; the point of the rule is to decide before anything
  can run.
- **npm and a bundler.** Rejected as in ADR 0033: two vendored files and one pinned
  `actions/setup-node` step are the whole footprint.

## Consequences

- Positive: the rule rests on the language grammar as Acorn implements it, with a
  reviewable byte boundary, and fails closed on any node type or field it does not list.
- Negative: node is now a test and owner-command prerequisite; about 250 KB of
  third-party JavaScript is in the repository; the node version is not pinned (major 18
  or newer is required and the version is recorded in the evidence).
- Residual: Acorn and Codex's V8 isolate could disagree on a rare construct. The rule
  limits this with lexical preconditions (only `\n` ends a line, no `\u` or `\x`, no
  character above U+FFFF, non-ASCII only inside string and template text) and by parsing
  the cell twice when its first line is a comment (Codex strips a pragma line). It also
  stops, with false stops accepted, on any comment, string or template that contains the
  word `tools`, on `.trim()`-style method calls, on stored state and on loops with
  functions.
- Compatibility: the license map gains one MIT directory; the AGPL and CC-BY-SA
  boundaries are unchanged.
- Security: no cell is executed; the parser runs in a bare process; records keep only a
  cell hash and a reason code.

## Validation

`tests/test_spec080_js_cells.py` checks the manifest, the constants and the license copy
byte for byte, a flipped byte in a copy of the parser (`parser-hash`), a missing node,
an old node, a different Acorn version and every parser failure mode, a long list of
cells that must stop (including the bypasses of both reviews) and cells that must pass,
and that no allowed property name is a function on a built-in prototype.
`scripts/validate_repository.py` checks the license markers. The founder explicitly
approved this bounded decision on 2026-12-18; final review of the committed branch
remains separate and `executionAuthorization` stays false.

## References

- [Acorn 8.19.2 tarball](https://registry.npmjs.org/acorn/-/acorn-8.19.2.tgz)
- [Acorn license](https://github.com/acornjs/acorn/blob/master/acorn/LICENSE)
- [ADR 0012](0012-vendored-python-skills-license-boundary.md)
- [ADR 0033](0033-vendored-threejs-mit-boundary.md)
- [ADR 0044](0044-harness-portability-tiers-skill-surface.md)
- [Governance decision classes](../../GOVERNANCE.md)
