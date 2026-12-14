# Claude Code handoff · Loom and Switchboard

## Start here

Work on `feat/loom-delegation` in the Agent Braid repository. Fetch the branch
and inspect its current PR and head before editing. The user authorized recording
T035, amending the specs, continuing qualification, committing and pushing
this branch and updating corresponding GitHub artifacts. Review and integration
are separate. Preserve other worktrees and unrelated changes. Read AGENTS.md,
CONSTITUTION.md, GOVERNANCE.md and the validation
profiles. Review roles in Codex use Luna Latest where required by owner policy.
Record reviewer, candidate SHA, scope and findings. Keep the PR in draft until
the remaining qualification and review decisions are addressed.

The [T035 owner checkpoint](../../specs/061-activity-viewer/evidence/checkpoint-2026-12-14.md)
is the decision of record. SPEC-093 is the Switchboard draft. Earlier local
receipts refer to it as SPEC-092 before the number was assigned to harness
integrity on develop.

## Evidence already obtained

- Loom fixes through `3eeae158` include responsive plan spacing, compact outer
  curves, both collision endpoints, visible timeline connectors under selection,
  and the adjacent diagnostic panel. The owner confirmed the three visual fixes
  and observed synchronized selections. T087 has qualitative feedback only.
- The full stock profile on `3eeae158` ran 8,782 tests, with 41 skips and two
  fixed-date retention errors reproducible on develop at the same clock. It
  failed. Post-suite scientific, Spec Kit, rendering, constitution and whitespace
  checks passed separately. The diagnostic date change is not a stock pass.
  Consult actual CI on the current PR head; the earlier checks bind only to their
  original revision.
- The native OpenCode terminal comparison with a deterministic loopback provider
  passed on 2.1.4 and on the 2.5.1 binary included with Desktop. The 2.1.4
  comparison reran successfully on `3eeae158` and the integrated code candidate
  `425a359a` on Dec 14. Switchboard answered A;
  A continued and B remained pending. The native terminal answered B and it
  continued. This was scripted through the real terminal interfaces.
- Claude Desktop 19.9903.1 passed the Loom browser-panel synthetic event/reference
  check. This is a different product surface from OpenCode Desktop.
- ThinkRail 0.5.0 showed a stale alpha.7 launcher; nine MCP tools initialized
  through stdio in the isolated Pi project with alpha.9. No ThinkRail UI pass.

## Finish qualification before review

1. **Owner UX:** run the local `run-owner-switchboard.sh` in a real Terminal.
   A disposable deterministic provider creates A/B. Take the owner through
   selection, confirmation and resumption in Switchboard then native OpenCode.
   Observe whether the destination session, needed context and resumption are
   clear. Ask for feedback and disposition; record versions and aliased results.
2. **Desktop:** inspect the existing `desktop-fixture.py` and set up an
   authenticated throwaway loopback OpenCode server with identical A/B forms.
   Add the temporary connection from Desktop's server settings, without changing
   the primary provider. Verify the Desktop GUI shows the correct session and
   resumes after the answer. Check isolation of B, compare answering natively,
   record version and remove the temporary connection and stop the fixture.
   Keep the private fixture receipt out of shared artifacts.
3. **Real provider:** ask the owner for provider, model and permitted spend or an
   already authorized no-extra-cost route. Use a disposable session and a
   synthetic question. Require the actual supported option form, a confirmed
   reply and original-session continuation. If the form never arrives, report
   the observed limit. Preserve the spec's restricted credential, session and
   reply scope, and do not send private plan or replay data.
4. **Failure and scope:** finish the SPEC-093 checklist including transport loss
   when a reply may have been delivered, host-side reconciliation, no duplicate
   reply and privacy checks. Record separately from owner usability and provider
   results. Ask for owner disposition and independent review before release.
5. **ThinkRail/Pi:** open the prepared isolated Pi project in ThinkRail, record
   version, initialization and observed tool list. Check whether a synthetic
   artifact can reach the existing Loom viewer. Record unsupported operations
   and avoid changing the stale global alpha.7 entry. This check is VIS.4 and
   establishes no Switchboard reply support in Pi.
6. **VIS.1b:** implement only T021 as a separate unit after reviewing its
   acceptance criteria. Use an existing replay, apply SPEC-043 private destination
   rules, preserve allowed provenance, omit effort and verify safe rejection,
   exclusive write and replay round trip. Leave VIS.2 and VIS.3 deferred.
7. Update GitHub task/PR evidence after checks. Check branch freshness and reconcile
   current develop before review. Resolve attributable failures. Record inherited
   failures with baseline evidence and follow the repo's approval and merge rules.

## Private local assets on this Mac

The private directory `~/.local/state/agent-braid/validation/713125e7/acceptance/`
contains `QUALIFICATION.md`, `T035.md`, `T035-cases/`, `NATIVE-SWITCHBOARD.md`,
`run-owner-switchboard.sh`, `native-comparison.py`, `desktop-fixture.py`, and
`thinkrail-project/`. The owner launcher currently runs the original candidate;
adapt its checkout path to the exact new PR revision before recording fresh
candidate evidence. The deterministic comparison reads the candidate from its
working directory. Use an isolated Python environment and OpenCode binary.
Do not attach raw replays, logs, receipts, session IDs, launch links or passwords
to GitHub. Publish derived receipts only. The validation summary for `3eeae158`
is in `~/.local/state/agent-braid/validation/3eeae158/README.md`.

## Suggested first message for the new session

> Continue Loom/Switchboard from the pushed `feat/loom-delegation` branch. Read
> this handoff and the owner checkpoint. Continue with the qualification order
> above, using local synthetic inputs first. Record which evidence belongs to
> which SHA, keep the pending states explicit, and ask me only for the owner
> walkthrough, paid-provider scope or actual product/release decisions.
