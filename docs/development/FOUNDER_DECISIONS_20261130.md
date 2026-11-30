# Founder decisions — 2026-11-30

Successor of [FOUNDER_DECISIONS_20261110.md](FOUNDER_DECISIONS_20261110.md). This record
holds the owner's (jayanez, founder) decisions of 2026-11-30 on a delivery wave for the
Braid Harness. The owner gave them interactively in a Claude Code planning session; each
question offered options, consequences and a recommendation. The transcript is not stored
in the repository. These are direction, scope and authorization decisions, not scientific
findings, reviews or acceptance.

## Context observed before the decisions

Read on `develop` at `e086c99b` and on GitHub the same day.

- Open issues by milestone: HAR.1 (#21) 2, HAR.3 (#23) 13, HAR.4 (#37) 67, Host parity
  (#39) 25, M4.9 (#38) 13.
- SPEC-048 and SPEC-065 have every task checked; their epics stay open on owner
  acceptance. The SPEC-065 issuance of 2026-11-17 expires on 2026-12-17.
- SPEC-080 T014 merged as #1659 with its checkbox still unticked. SPEC-082 and SPEC-083
  have T001 and T002 done; SPEC-084, SPEC-085 and SPEC-086 have no T002 output, and their
  Codex packets are pinned at `3c6f0eac`, before the later spec refinements. SPEC-081 has
  no T001 or T002.
- The merge authorization of [2026-11-07](FOUNDER_DECISIONS_20261107.md) (decision 5)
  covers milestones 26 and 28 only.
- Subscription use at the time of the questions: weekly limit for all models at 82 %,
  resetting about three hours later.

## Decisions

Decisions 1 to 4 quote the option the owner selected. Decision 5 records the delivery
authority the owner asked for in the request that opened the session and confirmed by
approving the wave plan.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 1 | Target | "HAR + 087 + Pi (Recomendado)" | The wave covers HAR.1, HAR.3, HAR.4, SPEC-087 and M4.9 (SPEC-081). SPEC-088 and SPEC-089 stay with the Braid Lightning orchestrator. |
| 2 | Codex availability | "Sí, hay cuota" | The Codex steps (T002 of SPEC-081, SPEC-084, SPEC-085 and SPEC-086; SPEC-082 T012; SPEC-080 T010 as a host) are scheduled early. The owner still launches each Codex command. |
| 3 | Start | "Ya, a plena carga" | The first wave starts at once, with the weekly limit at 82 %. |
| 4 | Parallelism | "3 tracks (Recomendado)" | At most three derived implementation tracks run at once, each in its own worktree with files no other track writes. |
| 5 | Delivery authority | Request: derived tracks on Opus that run the whole delivery cycle, with reviews on three vectors (code, simplification, quality), pull request creation, CI supervision, merge and archiving; wave plan approved. | A derived track may squash-merge its own pull request into `develop` once the `validate` aggregate passes on the exact head commit, after three independent reviews of the branch diff (code, simplification, quality). The orchestrator may run `sync_github_tracking.py audit` and `apply` scoped to milestones 21, 23, 37 and 38, and in milestone 39 only to the SPEC-087 records, with the reviewed digest, and archives finished tracks. The SPEC-088 and SPEC-089 records of milestone 39 stay with the Braid Lightning orchestrator. No tags, releases or `plugin-dist` pushes by the wave. No GitHub auto-merge. Commits and pull requests carry no AI attribution. |

## Second round, same day

The owner answered a second round of guided questions in the same session, each with
options, consequences and a recommendation. Each answer quotes the option selected.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 6 | SPEC-081 T001 (owner review of spec and plan; OD-1 to OD-7, OQ-1) | "Aprobar recomendadas (Recomendado)" | Spec and plan approved with the spec's recommended options: OD-1 (a) Git install from `plugin-dist` with the bundled runtime, no npm; OD-2 (a) unprefixed skill names with doctor warnings; OD-3 (a) if Pi has no core MCP reader, the fallback is skills plus the plugin `launch` CLI only; OD-4 (a) no TypeScript extension in the first release; OD-5 user and project scopes. OD-2, OD-3 and OD-5 are provisional and are confirmed against the owner's real capture (T004). OD-6 (Pi surface ADR) and OD-7 (release) are deferred. OQ-1 (check method for REQ-012): the track drafts a method for the owner's review; OQ-1 stays open until then. Authorized tasks: T003 only (the capture script with a dry-run mode); T004 needs its own owner yes. T002 (Codex review) was already scheduled by decision 2. Record: [SPEC-081 T001](../../specs/081-pi-thinkrail-host-integration/evidence/t001-owner-review.md). |
| 7 | SPEC-084 T003 owner go | "Sí, instalar aislado (Recomendado)" | Go for the isolated install the runtime and pinning gate needs: Harbor pinned in an isolated Python environment, pinned agent adapter versions, container images pulled by digest (no floating tags). Docker Desktop is already installed (OD-2, 2026-11-24), so no runtime is installed. No job runs and no quota is spent. A track writes the gate script and reduces the step to one command that the owner launches. This go does not decide OD-1 (ADR 0045) and does not close T001. |
| 8 | SPEC-065 re-qualification timing | "Dejar caducar, una sola pasada (Recomendado)" | The 2026-11-17 issuance is allowed to lapse on 2026-12-17. The pull request with the required fixes T012-01, T012-02 and T012-03 is prepared in an exclusive track but not merged (merging voids the current issuance). One re-qualification is done when SPEC-084 T012 is ready, and it includes the pinned helpers of SPEC-084 T015. Consequence shown with the option: without a valid issuance, no native Claude session can run between the lapse and that run. |
| 9 | SPEC-048 OQ-6 | "No, Codex va aparte (Recomendado)" | Codex qualification is not a condition of HAR.1 acceptance; it stays as tracked tasks in a later milestone, consistent with SPEC-050 owner decision E3 of 2026-11-16. This accepts neither HAR.1 nor SPEC-048: the review record and freeze are asked for separately. |
| 10 | SPEC-083 T008 | "Aprobar esa línea (Recomendado)" | The founder approves adding one dated cross-reference line to the frozen SPEC-049 protocol `specs/049-harness-evaluation-learning/evaluation-protocol.md`. Text approved (shown to the owner in Spanish): «2026-11-30: la distinción entre evaluaciones de capacidad y de regresión y la regla de decisión de regresión se especifican en SPEC-083; ningún valor congelado de este protocolo cambia.» The SPEC-083 track adds it in English: "2026-11-30: the distinction between capability and regression evaluations and the regression decision rule are specified in SPEC-083; no frozen value of this protocol changes." The frozen-section hashes must not change and that line must be the only change to the file. This record only approves; it does not edit the protocol. |
| 11 | SPEC-086 REQ-009 overhead limit | "Medir primero, decidir después (Recomendado)" | No limit is set now; T011 measures and brings the number; the owner then decides whether a limit applies and its value, before the T015 adoption decision. The question stays open with that order fixed. |
| 12 | SPEC-050 OQ-3 | "Sí, cumple la primera mitad (Recomendado)" | The 2026-11-24 review (GPT-6 through Codex; 2 findings, both confirmed and fixed) meets the first half of D5 as amended on 2026-11-26. The delta review after the native evidence stays pending; T012 stays open (delta review, D6 usability observation after alpha.10, portfolio approval OQ-4). |
| 13 | SPEC-082 T003: authority snapshot lines for the four new schemas | "Sí, los 22 ficheros (Recomendado)" | `schemas/` is an authority folder, so the four new SPEC-082 schema files stale every `current`-mode assurance record. The SPEC-082 T003 pull request may add the four authority hash lines to each of the 22 `current`-mode `assurance.json` files (SPEC-047, 051 to 053, 057 to 059, 068, 076, 077 and 080 to 091), as #1383 did for the SPEC-075 schema, and nothing else in them: no evidence hash, stage or review field. This includes SPEC-090 and SPEC-091; the Braid Lightning orchestrator was told beforehand. No `historical`-mode record is touched. |
| 14 | SPEC-084 OD-1 / OQ-8 (ADR 0045) | "Enmendar A1-A3 y aceptar (Recomendado)" | ADR 0045 amended with A1 to A3 of the T002 triage record and Accepted (A5 is the status line). A1: network policy is the fourth gate; runtime, Harbor and adapters pinned by version and digest; missing or inconclusive gate evidence counts as infeasible (confirms the fail-closed rules of SC-006 and SC-002). A2: the agent reaches only the host proxy, which alone reaches the provider API; any other host needs an owner decision. A3: acceptance authorizes no job and keeps ADR 0035's admission rules. A4 is not adopted into the ADR. Record: [SPEC-084 T001 part 2](../../specs/084-harbor-evaluation-substrate/evidence/t001-owner-review-part2.md). |
| 15 | SPEC-084 OQ-1 (gate order) | "Red y cuota antes (Recomendado)" | Gate order T003, T006 (network), T005 (quota), T004 (credential), T007. No gate runs without the owner's yes. |
| 16 | SPEC-084 OQ-2 (quota unit) | "Un ensayo = una unidad (Recomendado)" | Each container trial is one D2 unit, read before and after and bound to the account the container's credential uses. The quota record's account field lands in the SPEC-065 re-qualification pull request (decision 8), not before. |
| 17 | SPEC-084 OQ-3 (agreement rule) | "3 por lado, dudoso bloquea (Recomendado)" | 3 trials per task per side; a tie or a missing outcome is `inconclusive`, which blocks promotion like a disagreement. |
| 18 | SPEC-084 OQ-4 (who clears a block) | "Solo tu registro firmado (Recomendado)" | Only a dated record signed by the owner, bound to task, candidate and evidence, clears a shadow block; no agent can clear it. |
| 19 | SPEC-084 OQ-5 (shadow fidelity) | "Añadirlo a la re-cualificación (Recomendado)" | Effort and the tools the tasks need on the native path are folded into the single SPEC-065 re-qualification (decision 8); an unmatched task, model or effort makes the shadow outcome `blocked`. |
| 20 | SPEC-084 OQ-6 (T015 adoption evidence) | "Solo corrida SPEC-065 (Recomendado)" | Only a run inside SPEC-065 containment adopts SPEC-050 §13; a Harbor run is supplemental. |
| 21 | SPEC-084 OQ-7 (what one go covers) | "Uno por tarea (Recomendado)" | One owner yes per task, naming the config hash, the scope and the maximum number of runs. |

Spec texts (the open-question sections of SPEC-048, SPEC-050, SPEC-065, SPEC-083 and
SPEC-086) are synced to these answers at the close of the wave, not by this record.

## Fourth round, same day

Later the same day the owner answered the owner questions and confirmations of the
SPEC-081, SPEC-085 and SPEC-086 T002 Codex triages, through guided questions with
options, consequences and a recommendation; every answer was the recommended option.
Some questions were asked together, so one label answers several rows; "Aceptar las
cinco (Recomendado)" was one combined question covering SPEC-085 OQ-5 and OC-1 and
SPEC-086 OQ-4, OQ-5 and the loopback confirmation. Numbering continues after
decisions 14 to 21 (SPEC-084) above. The spec texts are amended
in the same change as this round.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 22 | SPEC-081 OQ-T002-1 (fallback without MCP) | "Esperar a la captura T004 (Recomendado)" | Wait for T004; only if Pi has no core MCP reader, T005 adds a Pi-only setup scenario before T007. [SPEC-081 record](../../specs/081-pi-thinkrail-host-integration/evidence/owner-decisions-20261130.md). |
| 23 | SPEC-081 OQ-T002-2 (shared bytes under REQ-011) | "Solo la entrada de hosts.json (Recomendado)" | Pi's added `hosts.json` entry and the digests it changes are an allowed inventory change; the no-permission-layer notice goes only in Pi material and docs. Dated amendment of REQ-011 and SC-008. |
| 24 | SPEC-081 OQ-T002-3 (ThinkRail in the registry) | "Decidir en la ADR de Pi (Recomendado)" | Decided in the OD-6 Pi surface ADR after T004; "ThinkRail is the Pi host" is tested by default. |
| 25 | SPEC-081 OQ-T002-4 and OQ-1 (method for REQ-012) | "Método redactado (Recomendado)" | procedure_010 compares `tools/list` names and schemas against the previous release pinned by hash, both contract files by hash, and checks no npm publication without an OD-1 record (denied case as negative control); it joins the exit criteria. OQ-1 closed. |
| 26 | SPEC-081 OQ-T002-5 (release gate) | "Filas obligatorias (Recomendado)" | T011 freezes mandatory rows bound to the candidate hash; T012 refuses release if one is unobserved. |
| 27 | SPEC-081 OQ-T002-6 (SC-006 on uninstall) | "Enmendar SC-006 al comportamiento real (Recomendado)" | Dated amendment of SC-006: install and update refuse with `changed_digest`; uninstall keeps the entry and reports it as a residual. |
| 28 | SPEC-085 OQ-1 (merge boundary) | "Check de CI obligatorio (Recomendado)" | A required CI check: base journal is a prefix, exactly one record appended chained to the base tip, gates re-evaluated on the base. [SPEC-085 record](../../specs/085-harness-promotion-pointers/evidence/owner-decisions-20261130.md). |
| 29 | SPEC-085 OQ-2 (approved on every axis) | "Una decisión T013 que cubra estratos (Recomendado)" | One approved SPEC-049 T013 decision in the same-scope registry, matching candidate and scope, covering a required set of strata, with no revoked evidence. REQ-006 and SC-006 amended. |
| 30 | SPEC-085 OQ-3 (corpus hash) | "Hash del repo y cuenta final (Recomendado)" | The script reads the corpus hash from the SPEC-082 record in the repository; the view marks each pointer's evidence fresh or stale. |
| 31 | SPEC-085 OQ-4 (typed count) | "Hash del repo y cuenta final (Recomendado)" | The owner types the hard-regression count that stands after confirmation, from one named field bound by the summary hash, initial count alongside. Follow-up outside this change: SPEC-083's "15 trials" to become n + 10. |
| 32 | SPEC-085 OQ-6 (effect list of a move) | "Hace Git y PR; solo terminal (Recomendado)" | The owner script creates branch, commit, push and pull request, listed and monitored; SC-009 widens to those effects plus the save's lock and temporary file. |
| 33 | SPEC-085 OQ-7 (reading the count) | "Hace Git y PR; solo terminal (Recomendado)" | The count is read from the controlling terminal; a non-interactive run is refused. |
| 34 | SPEC-085 OQ-5 (telemetry boundary) | "Aceptar las cinco (Recomendado)" | Telemetry off: the view writes nothing; `--telemetry local`: only the user-local telemetry store. SC-008 amended. |
| 35 | SPEC-085 OC-1 (divergence rule) | "Aceptar las cinco (Recomendado)" | Confirmed as written: equal hashes aligned, including both empty; any other pair divergent. |
| 36 | SPEC-086 OQ-2 (delivery guarantee) | "Mismos ids, el receptor deduplica (Recomendado)" | Same ids on every retry, no resend after a success response, pending without an acknowledgement; a receiver may drop a duplicate by id. REQ-006 and SC-007 amended; a listener that withholds the acknowledgement is added. [SPEC-086 record](../../specs/086-harness-otel-telemetry/evidence/owner-decisions-20261130.md). |
| 37 | SPEC-086 OQ-1 (audit route) | "Cambio estrecho de esa ruta (Recomendado)" | A narrow change to the `telemetry audit-logs` route only: read-only read, structured refusal, `executionAuthorization: false` everywhere. |
| 38 | SPEC-086 OQ-3 (unbound attempts) | "Hueco marcado, sin sustituto (Recomendado)" | A flagged conformance gap with no substitute, as OD-3 reads; H1 over bound records only. |
| 39 | SPEC-086 OQ-6 (REQ-005 and REQ-006 texts) | "Enmendar ambos (Recomendado)" | Dated amendment of REQ-005 (retitled: the explicit derivation command is its consent, per OD-2) and REQ-006 (refers to REQ-014's loopback limit), with the `assurance.json` mirror. |
| 40 | SPEC-086 OQ-4 (AT-2026-004) | "Aceptar las cinco (Recomendado)" | At T015, amend AT-2026-004's capability delta from ingest to egress, keeping OD-7. |
| 41 | SPEC-086 OQ-5 (SC-001 disposition) | "Aceptar las cinco (Recomendado)" | SC-001 disposition recorded as "amended" with these answers. |
| 42 | SPEC-086 loopback confirmation | "Aceptar las cinco (Recomendado)" | Export only to the literal addresses `127.0.0.1` or `[::1]`; `localhost`, other names, IPv4-mapped addresses, name resolution and proxies refused. |

## Limits that stay in force

- Every real model or host run, every subscription-quota or laboratory step, every Codex
  run, and every freeze, seal, acceptance or release still needs the owner's own yes at
  that step. Decisions 5 to 42 do not grant any of them.
- Decisions 7 and 8 do not authorize any job, session or re-qualification run; each still
  needs the owner's yes at that step.
- Local validation stays as decided on 2026-11-07 (decision 8): merges are serialized, at
  most one local `quick` profile runs at a time, and no local `pr` profile.
- No track edits a SPEC-065 environment-hash input or frozen evidence. No track edits a
  file under `specs/090-*` or `specs/091-*`, except the authority hash lines of their two
  `assurance.json` files under decision 13.
- The SPEC-087 sites in the Lightning modules (its T005) wait until the Braid Lightning
  orchestrator confirms that no frozen SPEC-090 or SPEC-091 run binds those files.

## Not decided here

- SPEC-081 OD-6 (which also decides ThinkRail's host identity) and OD-7.
- HAR.1 acceptance; SPEC-048 OQ-1 to OQ-5 and its acceptance; SPEC-050 OQ-4 and its other open questions.
- The `private-holdout` question of SPEC-082 (waits for the SPEC-082 track's T003
  report).
- The SPEC-086 overhead limit value and OD-8.
- Any release, including the alpha that would carry the SPEC-080 skill.
