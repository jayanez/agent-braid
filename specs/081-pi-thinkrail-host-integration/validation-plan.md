# SPEC-081: Validation plan

Status: draft; procedure_001 has its T001 owner record (2026-11-30) and its T002 half
is pending; no other procedure has obtained evidence. Each procedure records the exact
candidate commit, input hashes, command, exit, outcome and limits. Passing checks do
not prove safety or utility and are not approval. Owner-run observations are
evidence, never implied by a passing validation profile.

| Procedure | Scenario | Method | Pass | Negative control / failure |
|---|---|---|---|---|
| procedure_001 | SC-001 | dated owner review record (T001), Codex review triage (T002) | OD-1 to OD-7 decided or deferred; authorized tasks named; every Codex finding triaged | review treated as approval of an unbuilt candidate; finding dropped without a reason |
| procedure_002 | SC-002, SC-014, SC-015, SC-016 | capture script tests with a fake binary, then the owner run (T003, T004) | every row observed or `unobserved` with version, command and limits; raw output outside the repository; the owner's real Pi, ThinkRail and Gentle AI configuration is unchanged before and after the run (SC-014); no secret and no raw session JSONL in the repository or an image (SC-015, SC-016) | dry run sends a prompt; a secret, path or assistant text appears in the committed summary. Not covered yet: the method of the before/after comparison of the real configuration (SC-014) and of the secret scan outside the committed summary (SC-015) |
| procedure_003 | SC-003 | diff of T004 rows against spec claims (T004) | each contradiction amends the spec before T006; missing Pi core MCP selects OD-3 | design work starts on an unobserved or contradicted claim |
| procedure_004 | SC-004, SC-012 | plugin build test and install in a disposable Pi profile (T005, T006) | exact packaged skills with canonical text; other hosts' files byte-identical, except added inventory and provenance entries (SC-012) | a skill missing or duplicated; byte drift in Codex, Claude or OpenCode files accepted |
| procedure_005 | SC-005 | stdio differential test against Codex and Claude results (T007) | equal core report values; unknown IDs, arbitrary roots and ungranted execution refuse | an implicit workspace or a host approval accepted as a grant |
| procedure_006 | SC-006, SC-010 | installer profile tests with foreign entries (T008) | only receipt-owned entries change; modified owned entry refuses with a stable code; harness registry refuses native Pi sessions (SC-010; ThinkRail is not covered yet, no method defined) | a foreign entry edited; Pi reported as qualified |
| procedure_007 | SC-007 | doctor fixtures under a write monitor, one mutation per finding kind (T009) | each finding reported with its source path; no file changes | a removed check still passes; any write observed |
| procedure_008 | SC-008, SC-011 | inspection test of packaged skills, setup text and docs (T010) | no grant issued; no sandbox claimed; the no-permission-layer limit present (SC-008). Not covered yet for SC-011: a check that `executionAuthorization` is false and that a ThinkRail per-call approval is not treated as a grant | packaged text that implies isolation or authority |
| procedure_009 | SC-009 | native observation runbook and release record (T011, T012) | rows observed, contradicted or `unobserved`; no contradiction; release cites the owner decision | release with a contradiction or without the owner decision |
| procedure_010 | SC-013 | no method defined yet; see open question OQ-1 in the spec (T006) | not defined | not defined |
