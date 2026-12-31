# SPEC-061 T089: delegated decisions on the inbox amendment, 2026-12-24

Decided by the tech lead agent under the owner's delegation of 2026-12-24.

Models, as the tech lead agent's instruction for this record states them:

- Decision: the tech lead agent, Claude Opus 5.6. It adopted the independent review below item by item and
  ordered this record and the corrections that follow from it.
- Drafting, first review (revision r1) and correction of the documents: Claude Fable 5.2 agents.
- Independent review ("the review" below): an agent that wrote none of the reviewed documents. The owner's
  assignment and the task that asks for this record require a Claude Fable agent for it. The agent that
  wrote this file did not observe that session; it received the review from the tech lead agent.
  The tech lead agent started it with Claude Fable 5.2 (`claude-fable-5-2`); see entry A4 of the
  [SPEC-094 record](../../094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent).
- Transcription of the review into this record and the corrections in the documents: a Claude Fable 5.2
  agent that did not draft, review or correct the documents before.

This is a decision of a model agent. It is not an answer, review or approval by the owner or by any other
person, and it is not human evidence. `executionAuthorization` stays false. Human review of SPEC-094 and of
the SPEC-061 inbox amendment: pending. Independent validation: pending.

Rule applied (owner's assignment of 2026-12-24, recorded in the
[delegation record](../../../docs/development/plans/beta-owner-delegation-20261224.md), section 4): a
decision of this kind passes first through an independent agent that tries to refute it, and where that
agent disagrees the more conservative option wins. The review disagreed with items 6 and 13; the
conservative option was taken for both.

This file is the dated record that T089 of the
[inbox amendment](../amendment-inbox-20261224.md) asks for. The record of SPEC-094 T001, with items 1 to
13, is
[delegated-decisions-20261224.md](../../094-companion-notices/evidence/delegated-decisions-20261224.md).

What was reviewed: the inbox amendment, the ADR 0051 draft and the SPEC-093 REQ-005 proposal, together
with the SPEC-094 documents and the
[host probe receipt](../../094-companion-notices/evidence/probe-20261224.md), all at commit
`bfabc6532b2b3bee94b59263e8588b32b4fc3a29`. "Decision 9", "decision 16" and "decision 18" are the
owner's decisions of 2026-12-24, quoted in the
[delegation record](../../../docs/development/plans/beta-owner-delegation-20261224.md).

Each item gives the question, the decision, the reason and how to undo it. The decision, reason and undo
texts are the review's, unchanged. The amendment, the ADR and the SPEC-093 note were corrected to match
in the same change as this record.

## Decisions

### Item 14: SPEC-093 REQ-005 exception for the inbox under decision 18

- **Question.** SPEC-093 REQ-005 exception for the inbox under decision 18.
- **Review.** The independent review agrees, with changes.
- **Decision.** Question text may be shown, opt-in and in memory only; T092 may be built. Conditions: (1) `specs/093-switchboard-pilot/spec.md` is not edited. Decision 18 authorizes 'la enmienda de SPEC-061' and no other. The proposal file becomes a dated note in the SPEC-093 folder, with status 'records an exception authorized by owner decision 18; changes no SPEC-093 text', and keeps the paragraph it proposes, including the sentence about the read cookie. The inbox amendment and ADR 0051 point to that note. One line goes to the owner's final list: 'the inbox can show question text under your decision 18 although SPEC-093 REQ-005 excludes it from Loom; say no and the text switch is removed.' (2) Text means only the question strings of an `AskUserQuestion` call seen by H4: no option labels, no header, nothing from H5 or H6, never an answer; at most 2,000 characters. (3) Both switches stay, default off; REQ-040 and SC-040 stay as revised. (4) T092 depends on T095: the security review must first decide the stale owner-file case of ADR 0032, because with text on a foreign listener on the viewer's port would receive question content. Until T095 records that decision the envelope never carries `text`.
- **Reason.** Decision 18 says in the owner's words 'mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa'. It is later and more specific than REQ-005, so the display is authorized. It does not authorize editing SPEC-093, and the r1 claim that it covers a note inside that specification goes beyond its words. The known port risk of ADR 0032 becomes a content risk once text travels.
- **How to undo.** Delete the dated note, remove `--inbox-text` at both ends and drop T092. Nothing is stored, so there is nothing to migrate.

### Item 15a: T089: the viewer receives the four events as an observer (REQ-037, SC-037)

- **Question.** T089: the viewer receives the four events as an observer (REQ-037, SC-037).
- **Review.** The independent review agrees, with changes.
- **Decision.** Adopt the second ingest route with reduced envelopes. Conditions: every response on `/hook/pending` has an empty body and a status that is 204 or a refusal status; a raw hook payload posted there is refused as an invalid envelope (add the case to SC-037); `/hook/claude` is unchanged; the sender is `hook-check` for H3 to H6 from background handlers only (item 6); identifiers are salted with the same per-instance key and input form as on `/hook/claude`, so that a `PostToolUse` or `SessionEnd` received there can match a row.
- **Reason.** Decision 18 authorizes receiving 'esos eventos solo como observador'. The host never reads the viewer's answer, because the handler is a background hook that prints nothing, and an empty body carries no decision even if a user wires an HTTP hook to the route by mistake. Without one salt for both routes no proof event could ever match.
- **How to undo.** Remove the route; the inbox is not shipped.

### Item 15b: T089: the inbox grants, denies and answers nothing (REQ-043, SC-043)

- **Question.** T089: the inbox grants, denies and answers nothing (REQ-043, SC-043).
- **Review.** The independent review agrees.
- **Decision.** Adopt as written, including that no later version may grant a permission.
- **Reason.** It restates decision 18 ('avisar, no contestar'; 'ni Loom ni el plugin complementario conceden permisos') and ADR 0032 decision 2.
- **How to undo.** None; a change needs a new owner decision.

### Item 15c: T089: the ADR 0051 draft

- **Question.** T089: the ADR 0051 draft.
- **Review.** The independent review agrees, with changes.
- **Decision.** Adopt the draft for T003 after these corrections: point 2 names `hook-check` handlers H3 to H6 as the sender and says that only sessions inside a registered workspace report; the SPEC-093 paragraph says that SPEC-093 is not edited and that the exception is a separate dated note; the uncertain-consequences paragraph is replaced by what the probe selected (item 16); the status line cites owner decision 9 (new ADRs that do not touch the constitution) next to decision 18 and still says that this is not acceptance of the details. ADR 0050 receives the matching corrections from items 1, 2, 6 and 16.
- **Reason.** The three amendments of ADR 0032 are what decision 18 asks for, and decision 9 accepts new ADRs. The draft still describes the refused forwarder command and open probe questions.
- **How to undo.** Keep the draft in the feature folder and do not move it in T003.

### Item 15d: T089: the scope sentence of the first SPEC-093 proposal

- **Question.** T089: the scope sentence of the first SPEC-093 proposal.
- **Review.** The independent review agrees.
- **Decision.** The refusal stands. No text may limit SPEC-093 REQ-005 to content obtained through the Switchboard adapter.
- **Reason.** The owner decided one exception for one panel. A scope sentence would narrow REQ-005 for every future path, which nobody authorized.
- **How to undo.** None.

### Item 15e: T089: row lifecycle (REQ-039)

- **Question.** T089: row lifecycle (REQ-039).
- **Review.** The independent review agrees, with changes.
- **Decision.** Adopt REQ-039 with the proof table that the probe selected, given in item 16. The page title counts rows in state `pending` only; `unconfirmed` rows are counted separately in the panel. The panel always shows: 'Without the viewer's own hooks, rows of a session can only become not confirmed; they leave when the session ends or the viewer restarts.'
- **Reason.** The amendment itself says that an event the probe did not observe is not used as proof. After the probe most rows end as `unconfirmed`, so the title must not count them as pending and the panel must say why they stay.
- **How to undo.** Restore a proof event only after a later host observation made under a protocol fixed beforehand, by a dated amendment.
- **Not applied as written.** The panel sentence of this decision contradicts the proof table; see [Corrections after the second independent review](#corrections-after-the-second-independent-review).

The next two items are copied from the SPEC-094 record, because they change the inbox: item 6 moves the
sender into `hook-check`, and item 16 fixes the envelope fields and the proof table.

### Item 6: Reading I-5, a second command of the main plugin

- **Question.** Reading I-5, a second command of the main plugin.
- **Review.** The independent review disagrees; the conservative option applies.
- **Decision.** Refuse `agent-braid view forward-pending`. The conservative option of the specification applies. The wrapper launches only `launch plugin hook-check --handler <H1..H6>`. For H3 to H6, `hook-check` runs the registered-workspace test of items 5 first and does nothing when it fails, then builds the envelope, posts it and prints `{}`; its deadline for these handlers is 1.5 s. The forwarding code may stay in its own module. Corrections: the wrapper contract (point 5), the Inbox section, REQ-013, REQ-015, REQ-022 and the compatibility bullet of SPEC-094; ADR 0050 point 6; ADR 0051 point 2; in the inbox amendment the Forwarder section, REQ-042, REQ-046, SC-042 and the file list of T090 (no new `view` subcommand). `branch` is then always present in a forwarded envelope. The panel gains the statement 'Sessions outside a registered workspace are not reported.' The no-socket trace of SC-013 stays for H1 and H2; `session_id` is read only for H3 to H6.
- **Reason.** Decision 16 (b) lifts SC-013 for three things and names one command, in the singular. SC-013 otherwise forbids launching the Agent Braid CLI. A second subcommand is a second launch that the owner did not name, and the drafters themselves marked it as doubtful. Once the sender is inside `hook-check`, the owner's sentence that `hook-check` answers only for a registered workspace that contains the `cwd` binds it too, so events of sessions in unregistered directories are not forwarded.
- **How to undo.** If the owner names the second command, restore `view forward-pending` and forwarding from any directory by a dated amendment. The envelope and the routes do not change either way.

### Item 16: Design changes forced by the probe receipt

- **Question.** Design changes forced by the probe receipt.
- **Review.** The independent review agrees, with changes.
- **Decision.** Apply each rule of the protocol as fixed at commit ea2fa94a. HOST VERSION. Rule: 'The exact version is recorded and becomes the declared minimum.' The declared minimum is 2.1.358; SC-020 names it; `install.sh --with-notices` refuses below it. No lower bound may be stated as untested: the rule and REQ-020 leave no room. An exact pin is not required by the rule and is not adopted; a hook cannot learn the host version (O8.4) and the host updates itself after install. Texts say: 'observed on Claude Code 2.1.358 (latest channel), macOS arm64; later versions are not observed; on that day the stable channel was 2.1.352, where the companion is not installed.' The protocol asked for the stable release; the record states that deviation. O1.1 yes: piece 3 as designed; publish that delivery of `PreToolUse` context was observed in a non-interactive run only and is 'not observed' interactively until T008. O1.2, O1.3, O1.5: publish the table; add that a merge through `gh` is not seen; no design change. O2.1, O2.3, O3.1, O3.3, O4.4: recorded for OQ-6; nothing changes. O2.2: the README states that context at the end of a turn costs one more turn. O2.4: H1 reads only `hook_event_name`, `cwd`, `stop_hook_active`, `background_tasks`, plus the presence of `agent_id`, kept as a filter by O10.1 and O10.5; the text says that `agent_id` was seen in no `Stop` input. O3.2: no change. O3.4 no and O9.1 not observed: SC-003's host half is 'not observed'; add to REQ-016 the statement 'the effect on /plan was checked statically only'; H4 and H5 stay. O4.1, O4.2, O4.7: H3 to H6 stay `async`. Their rule is per event, so the eight notification types of H6 stay registered; the types other than `permission_prompt` and `idle_prompt`, and the row types `form` and `finished`, are shown and published as 'not observed on this host version'. O4.3: the panel states 6.0 s and 60.1 s as observed on 2.1.358; its sentences about `agent_completed` and `agent_needs_input` are marked 'from the documentation, not observed'. Because `permission_prompt` follows each request by 6 s, a `permission_prompt` or `idle_prompt` of the same session never changes the state of an open `question`, `approval`, `attention` or `form` row. O4.5, envelope: H3 carries `sessionId`; H4 carries `sessionId`, `toolName`, `toolUseId` and `agentId` when present; H5 carries `sessionId` and `toolName`; H6 carries `sessionId` and `notificationType`; no `toolUseId` or `agentId` for H5 and H6; `prompt_id` is not added. O4.6: published for `Bash` and one MCP tool; the H5 list is not shortened; OQ-3 stays open. O4.8: the watchdog is the only bound. O5.1, O5.2, O6.1, O6.2: no change. O7.1: `command` handlers. O7.2: publish 436 ms. O7.3 otherwise: `hook-check` stays lock-free and the texts say 'parallel hook calls were not observed'. O8.1, O8.5, O8.6: no change. O8.2: allowlist required. O8.3: `hook-check` keeps its symbolic-link test; replace 'silent when the working directory is reached through a symbolic link' by 'silent when the host reports a cwd that is not canonical; on 2.1.358 on macOS the host reported a canonical cwd for a session started through a link'. O8.4: `hostVersion` is always `unobserved`. O9.2: a question row comes from H4 only. O9.3, PROOF TABLE. Rule: 'an event not seen is removed from the proof table and leaves the row unconfirmed.' Seen: `PostToolUse` after an answer and `SessionEnd`. `question`: removed by `PostToolUse` with an equal salted tool-use identifier, or by `SessionEnd`; that the two identifiers are equal was not observed, and a mismatch leaves the row in place. `approval`, `attention`, `form`: removed by `SessionEnd` only; `PostToolUse` after an approval and the elicitation events were not seen. STOP: it did not fire in P9 and its firing in P4 was recorded as selecting nothing, so `Stop` is removed as proof for every matter row; an H3 envelope turns the open matter rows of that session to `unconfirmed`. `Stop` still opens the `turn-ended` row. `idle`, `turn-ended`, `finished`: unchanged. The panel adds: 'A denial or an interrupt sends no event and no turn end.' O10.1 to O10.5: no change. NOT DONE: N2 runs on 2.1.358 when the manifest exists and blocks T006 until it passes; N1, N3, Linux, desktop and cloud stay 'not observed'. T002's JSON receipt is written from the Markdown one with no change of content.
- **Reason.** The protocol fixed one option per outcome before any session, and its text at the reviewed commit is the text at ea2fa94a. Applied literally it changes the minimum version, the /plan statement, the symbolic-link statement, the envelope fields and the proof table, and it removes `Stop` as proof. Using the P4 `Stop` firing as proof would be a reinterpretation; it would also be unsafe, because an approval envelope carries no agent identifier and a main-session turn end cannot be tied to one approval.
- **How to undo.** Each change is undone only by a new host observation under a protocol fixed beforehand, followed by a dated amendment. The minimum version changes only by repeating the probe on the new version.
- **Not applied as written.** Two sentences of this item are not applied as the review wrote them; see [Corrections after the second independent review](#corrections-after-the-second-independent-review): the panel sentence about a denial or an interrupt, and the last sentence, about a JSON receipt, which finding F9 of the SPEC-094 record already set aside.

## Other findings of the review that concern the inbox

- **F10 (minor), amendment-inbox-20261224.md, Row lifecycle.** After the probe, rows of a session without the viewer's own hooks can only become `unconfirmed` and stay until the viewer restarts. Fix: The panel statement and the title rule of item 15e.

Applied through item 15e.

Item 14 says that the specification file of SPEC-093 is not edited. The tech lead agent's instruction
also asks that the dated note be linked from SPEC-093 in the way this repository links dated amendments.
The link is therefore placed in the SPEC-093 task list and not in its specification file.

## Corrections after the second independent review

Added on 2026-12-24 by a Claude Fable 5.2 agent that neither drafted nor reviewed the documents, on the
instruction of the tech lead agent, after a second independent agent reviewed the corrected documents.
They are corrections by a model agent, not decisions of the owner. The tech lead agent adopted them on
2026-12-24 (entries A1 to A4 of the same record). The full list, C1 to C8, is in the
[SPEC-094 record](../../094-companion-notices/evidence/delegated-decisions-20261224.md#corrections-after-the-second-independent-review).
These concern the inbox:

- **Rows without the viewer's own hooks (item 15e).** The sentence that item 15e gave the panel says
  that such rows "leave when the session ends or the viewer restarts". By the proof table of the
  amendment, `SessionEnd` reaches the viewer only through the viewer's own hooks, so without them the
  viewer cannot know that a session ended. The sentence is replaced, in the amendment and in ADR 0051,
  by: "Without the viewer's own hooks, a question, approval, attention or form row can only become not
  confirmed, and it leaves only when the viewer restarts. With those hooks it also leaves when the
  session ends." The new wording names the four row types because the proof table lets `idle`,
  `turn-ended` and `finished` rows leave at any later event of the session. (2026-12-31: an event of a
  subagent no longer counts as such; see the [amendment](../amendment-inbox-20261224.md#row-lifecycle).) How to undo: none that keeps
  the sentence true.
- **A denial or an interrupt (item 16).** The sentence "A denial or an interrupt sends no event and no
  turn end" is universal, and the receipt is not: O9.3 saw one denial and one interrupt in one session on
  2.1.358 and looked only at the six events its plugin registered. The panel sentence is now: "Observed
  once, on Claude Code 2.1.358: after one denial and after one interrupt, none of Stop, PreToolUse,
  PermissionRequest, Notification, PostToolUse or SessionEnd was seen." REQ-041, SC-041 and OQ-B of the
  amendment and two sentences of ADR 0051 are worded to match.
- **Host timeouts.** That the host enforces no timeout on a background hook and kills it at the end of a
  `-p` run is from the host documentation. The probe saw only that a sleeping background handler was
  still alive after 15 s (O4.8). The amendment and ADR 0051 now keep the two apart.
- **The model of the reviewing agent.** T089 asks for a record that names both models. This record did
  not name the model of the independent reviewer. The "Models" paragraph names it now.
- **The status line of the amendment** named the tech lead agent as a Claude Fable 5.2 drafter. It now
  says that Claude Fable 5.2 agents drafted and corrected and that the tech lead agent (Claude Opus 5.6)
  decided.

## Consequences for the tasks of the amendment

- T089 is done by this record.
- T092 (question text) may be built, and now depends on T095: until the security review records its
  decision on the stale owner file of ADR 0032, the envelope never carries `text`.
- T090 builds no `view` subcommand; the sender is `hook-check` (SPEC-094 T010).

## Line for the owner's final list

The inbox can show question text under your decision 18 although SPEC-093 REQ-005 excludes it from Loom;
say no and the text switch is removed.

## What the review did not check

In the reviewer's words:

> I ran no session, wrote nothing in the repository and posted nothing. I extracted copies of the reviewed files into the session scratchpad to read them. Not checked: the Claude Code documentation (no network use), so every documentation fact in the documents is taken as the drafters reported it; the shared session ledger and whether the ten probe sessions are entered there; the probe files, which the receipt says were deleted, so its hashes and outcomes are taken as written. The receipt was committed about three minutes after the start minute of the last session (P9, 13:53 UTC; commit 13:56 UTC); I could not verify the timings. Read only in part: SPEC-058 (REQ-004 to REQ-016 in full, the rest not), SPEC-059 (decision summary only), SPEC-061 (REQ-004, REQ-005, the host-parity rules, and a search of the hook allowlist, which already keeps `tool_use_id`), beta-estrategia.md (whole), ADR 0024 native-ai-plugins and ADR 0032 (whole). Not read: the constitution, GOVERNANCE.md, SPEC-057, beta-ruta-critica.md, beta-deferred.md, the alpha exit matrix, any assurance.json. Not verified in code: how the registry stores worktree roots, what the existing deletion order removes, whether the viewer's owner file carries a process id, and how the T2 git adapter creates its scratch repository. Item 13 rule 5 (the gate's fallback applied per notice) is my reading of the owner's gate and is left open to the independent reviewer of the pilot gate. Whether a `Stop` after an answered main-session question would in fact be safe proof was not judged: the protocol's rule was applied as fixed.

## What this record does not do

It approves no capability and authorizes no release. Nothing of the inbox is implemented or observed on
a host. It makes no claim that the inbox saves time.
