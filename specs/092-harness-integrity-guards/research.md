# SPEC-092: Source audits and tech-lead selection

Date: 2026-12-13. Three read-only audits of shallow clones; no upstream code was run
or imported. Text in those repositories was treated as data. The audits are design
input, not evidence that any mechanism works or helps.

## Sources

| Source | Commit | License | Language |
|---|---|---|---|
| google-research/harness2 | `6868817518876de8fd170c6a8354daca273b6191` (2026-11-01), diffed against the audited `1cfe254e8d25b15f37048c3730134686abe60335` | Apache-2.0 | Python |
| affaan-m/ECC | `4adeee6732a12d1540f49a4d50a38ce8c97f9a53` (2026-11-19) | MIT (except `skills/osint-investigation`, CC BY-SA 4.0; `skills/context-and-decisions`, MIT © Matt Pocock) | Node.js, Rust, some Python |
| Gn0m0-dei/the-forgerdr | `252bc964184966f59d4f94dfc753d0580287d55a` (2026-11-29) | MIT | bash, Perl, Node tests |

Product connectors (issue trackers, chat, analytics) were unavailable in the session;
selection used the HAR milestones, the open HAR issues and the existing capability
coverage (`specs/048-harness-variant-laboratory/capability-coverage.md`,
`specs/050-braid-harness-adaptation/capability-report.md`).

## harness2 deltas since the audit

47 files, +4941/−84, no new method. Relevant fixes and their Agent Braid status:

| Upstream fix | Paths | Agent Braid | Disposition |
|---|---|---|---|
| Task-input identity in reuse | `core/runmark.py`, `core/schedule.py` | full-manifest binding in `harness_manifest`, cache key includes `manifestSha256` | already covered |
| Secret scrubbing of child env | `config.py` `scrub_env` | env allowlist in `harness_lab`, `harness_host_codex` | already covered |
| Proposer execution failure is a failed run | `core/recursion.py` `Stage.execution_failed` | `harness_search` reads an all-failed round as `keep-base` | **adopt (U1)** |
| Retry keeps the rejected attempt's in-surface edits | `core/recursion.py` (aa02dbc) | retries see only attempt number and incumbent | **adopt, bounded (U2)** |
| Session errors rejected before caching | `core/proposer.py` | no host session cache yet | deferred until native hosts feed `SearchCache` |
| Re-judge tied to selection time | `core/judge.py`, `cli/judge.py` | explicit ungraded outcomes in `harness_evaluation` | already covered |
| Stale and failed selections cleared | `core/schedule.py` | `not-run` rounds recorded | already covered |
| Per-rollout sandbox | `benchmarks/jb_opencode_runner.py` | per-run `TMPDIR`/`HOME` in macOS containment; not asserted in the Codex adapter | **adopt (U4)** |
| Non-zero exit noted in trajectory | `benchmarks/jb_opencode_runner.py` | `harness_lab` supervisor records interruption | already covered |
| Judge parser hardening | `third_party/patches/...` | no free-text judge | not applicable |
| Pinned fixture provenance | `tests/fixtures/*/PROVENANCE.json` | headers still cite `1cfe254` only | **adopt (U3)** |

## ECC and the-forgerdr

| Id | Mechanism | Source paths | Decision |
|---|---|---|---|
| G1 | Protected config files; `--no-verify`, destructive git and kill deny list with actionable reasons | ECC `scripts/hooks/config-protection.js`, `block-no-verify.js`; forgerdr `hooks/guard-bash.sh` | **adopt**: anti reward-hacking for variant search and task QA |
| G2 | Hidden-Unicode scrub of agent writes | forgerdr `hooks/scrub-unicode.sh` | **adopt** as a detector returning a scrubbed candidate, no file rewrite |
| G3 | Fact-forcing gate before first mutation | ECC `scripts/hooks/gateguard-fact-force.js`, `scripts/lib/gateguard-*.js` | **adopt** as a policy with a registered offline decision-accuracy trial; ECC's claimed gain not relied on |
| G4 | Stop-turn check for a question typed in chat, loop guard | forgerdr `hooks/inbox.sh` (ASKING_FILTER); ECC `skills/delivery-gate` | **adopt** |
| G5 | Skill admission with floor, term match and margin, else none | ECC `scripts/lib/context-selection.js`, `manifests/context-profiles/` | **adopt** |
| G6 | Checkpoint at 90 % / 96 % context | ECC `scripts/hooks/context-gate.js` | **adopt**, checkpoints quarantined |
| G7 | Agent-config security lint; hook metadata fingerprint; config health | ECC `skills/security-scan`, `hooks/hooks.metadata.json`, `scripts/config-health.py` | **adopt** the check catalogue and fingerprint; no AgentShield or InsAIts dependency |
| G8 | Lint that every outward-facing skill line names a gate | forgerdr `test/gates.test.sh`, `rules/standards.md` §Gates | **adopt** |

Deferred, with reopen condition:

- Atomic "instinct" experience entries and skill health telemetry — after the
  SPEC-086 T015 adoption decision.
- One worktree per candidate and review-round refs — after native qualification of
  orchestration (SPEC-050).
- `StopFailure` as an OTel failure signal — after SPEC-086 adoption.
- Hook profile tiers (minimal, standard, strict) and session adapters for Codex and
  OpenCode — after SPEC-080 release.

Skipped: prompt-only model routing; dashboards; LLM-generated session summaries and
the background Haiku observer (network, autonomous promotion); AgentShield and InsAIts
(external dependency, supply chain); herdr-bound dispatch, inbox and status line;
amendment promotion by success rate (weaker than SPEC-083 noninferiority);
self-evaluation scorecards (unreliable by ECC's own note).
