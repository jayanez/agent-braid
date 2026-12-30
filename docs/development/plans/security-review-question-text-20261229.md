<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Security review of the question text in the inbox

Dated 2026-12-29. For SPEC-061 T095 and SPEC-094 T014. It covers the part that the [review of the inbox](security-review-inbox-20261229.md) left open because its reviewer had written it.

## Scope and who

- **Revision:** `5824fb6e`. The path of the text was added in `80b29f1e`; `plugin_hook_check.py` and a comment of `view_forward.py` changed after that.
- **Read:** the hooks and the wrapper of the companion, `plugin_hook_check.py`, `plugin_notices.py`, `view_forward.py`, `view_inbox.py`, `view_hooks.py`, `view_serve.py`, `view_cli.py`, `inbox.js`, the parts of the page that it uses, the inbox amendment, SPEC-094, the note to SPEC-093 REQ-005 and the viewer contract.
- **Who:** one model agent (Claude Opus 5.6) that wrote none of this code. **This is a model review. It is not a human review, not the approval of the owner and not a proof.**
- **Threats considered:** another process of this or another user; another local web page or server; a remote web page; a container; a hostile repository or question; the disk; a withdrawn opt-in.

**Severity** as in the [review of the pilot build](security-review-alpha10-20261227.md). "Run" means that the real code did it here; "read" means that it follows from the code only.

## Method

macOS arm64, Python 3.13, Node 22, Chrome 159 headless with a new profile and no network. Each run had its own home, data and temporary directories. Only loopback was used. The host was a stand-in that gives hook input to the real `hook-check`; the viewer was the real `view serve`. No session of a model host ran.

The existing tests of ten modules passed: `test_view_forward`, `test_plugin_hook_check_inbox`, `test_view_inbox`, `test_view_web_behaviour`, `test_view_hooks`, `test_view_cli`, `test_view_serve`, `test_view_boundaries`, `test_plugin_notices` and `test_notify_package`. The attacks below came on top of them. The repository was not corrected.

## Findings

Critical: none. High: none. Medium: 1. Low: 6. Information: 2.

| | Severity | Finding | Place | Evidence |
|---|---|---|---|---|
| Q1 | medium | Another local web server gets the read cookie, and with it the text | `view_serve.py`, `_open` and `_read_authorized` | Run in Chrome |
| Q2 | low | The page keeps the text after the viewer has stopped, also after a restart without `--inbox-text` | `inbox.js`, `follow` | Run in Chrome and in Node |
| Q3 | low | The text leaves the hook process when only the switch at the source is on. SPEC-094 says that both are needed | `view_serve.py`, `_ingest`; `view_forward.py`, `_post` | Run |
| Q4 | low | A question of one word reaches `/snapshot` and the page with both switches off | `view_hooks.py`, `_field_names` | Run, with a payload written by hand |
| Q5 | low | After the turn has ended, or after the source switch is turned off, the viewer keeps the text until it restarts | `view_inbox.py`, `_apply` | Run |
| Q6 | low | The page does not ask the browser not to translate the text. A browser that translates pages through a service sends it there | `inbox.js`, `rowNode` | Read; `translate` was `true` in Chrome. No translation was tried |
| Q7 | low | The relay from a container (I7 of the earlier review) is confirmed | `view_forward.py`, `_post` | Existing test, run |
| Q8 | information | The panel does not say that the words of a question come from an agent, and invisible characters pass | `inbox.js`, `rowNode`; `view_inbox.py`, `_parse` | Run |
| Q9 | information | A memory dump of the viewer or of the hook would hold the text, and nothing turns dumps off | `view_cli.py`, `_serve`; `plugin_hook_check.py`, `main` | Read. No dump was made |

### Q1: the read cookie goes to every local port

**Scenario.** A browser sends a cookie to every port of the same host name. `HttpOnly` and `SameSite=Strict` do not prevent it: two ports of `127.0.0.1` are one site. So when the user opens any page at `http://127.0.0.1:<other port>` in the browser that opened the viewer, the server of that page receives `braid_view_<port>`. It can then ask `GET /pending` itself and read the text. The server can belong to another user of the computer, or run in a container with a published port. A process of the same user gains nothing: it can read the owner file.

**Evidence.** Chrome opened the viewer and then a page of another port. The other server received the cookie, and a request with it got 200 and the text. A script in that page could not read the answer.

**What is documented.** The contract says that browsers share cookies across loopback ports, but only to explain the name of the cookie. The amendment says that whoever holds the cookie can read the text. Nothing says that another local server gets it. The weakness is older than the text; the text makes it worth more.

**Correction.** Do not let the cookie alone open the text.

1. `/open` answers 200 with `index.html` in place of the 303, sets the cookie as now, and puts a new random key of 256 bits in a `<meta name="inbox-key">` of that one answer. The page takes the key, removes the element and calls `history.replaceState` to `/`.
2. `GET /pending` returns `text` only when the header `Agent-Braid-Inbox-Key` has the key that belongs to that cookie, compared with `hmac.compare_digest`. Without it the rows come without `text` and with `textLocked: true`.
3. The page keeps the key in a script variable only. After a reload the panel says that `agent-braid view open` shows the text again.
4. `GET /` never contains a key, so the cookie cannot obtain one.

Test: the cookie alone gives rows without `text`; the cookie with the key of another browser too. This correction was not built here. Until it exists, the start text, `inbox.textOn` and `VIEWER.md` must say: "A page of another program on this computer, opened at 127.0.0.1 in the same browser, can read it too."

### Q2: the page keeps the text

**Scenario.** The contract keeps the text "until its row leaves or the viewer stops". The user stops the viewer, or starts it again without `--inbox-text`. The open page still shows the question under "may be out of date". After a 404 it never asks again, so the text stays until the tab is closed.

**Correction**, in `inbox.js`: add the function, and call it in both places of `follow` where `stale` is set, before `render()`.

```js
function forgetText() {
  if (inbox !== null) inbox = { ...inbox, rows: inbox.rows.map(({ text, ...row }) => row) };
}
```

The next good answer brings the text back. Tried on a copy: the text left the page after a 404 and after a failed request, and the 70 tests of `test_view_web_behaviour` passed.

### Q3: one switch is enough for the text to leave

**Scenario.** With `plugin notices --inbox-text on` and a viewer without `--inbox-text`, the text goes to the viewer, which discards it. The inbox amendment, `VIEWER.md` and the README of the companion describe that. SPEC-094, "Inbox observation hooks", says that the text leaves the hook process only when the viewer has its own switch on as well. That sentence is false for this code. This is also why a viewer without the option is enough for the relay of Q7.

**Correction.** Let the proof say whether the viewer shows text.

1. `proof_answer` takes `with_text`. Without text it uses the prefix `agent-braid-inbox-no-text:` in place of `agent-braid-inbox-challenge:`. Both answers have the same length.
2. `ViewServer` takes `inbox_text` (default `False`), `_serve` passes `args.inbox_text`, and `_ingest` passes it to `proof_answer`.
3. `_post` compares the answer with both. For "no text" it sends the envelope without `text`, filled with spaces to the length that the head declared, which JSON allows. For any other answer it stops as now.

Tried on a copy: with the viewer switch off no text was on the wire and the row still opened, and the 30 tests of `test_plugin_hook_check_inbox` passed. Two tests of `test_view_forward` state the present behaviour and must change with it: the relay with a viewer without the option, and the answer to a challenge. If this is not built, correct the sentence of SPEC-094.

### Q4: the question as the name of a field

**Scenario.** The viewer's own hooks (`view env`) post the input and the answer of a finished tool call. For `AskUserQuestion`, the documentation of the host describes `answers` as an object whose keys are the questions. The viewer drops the values and keeps the names of the fields, up to 64 characters, when each part looks like an identifier. A question such as `Continue` has that form. It then appears in `droppedAttributeNames` of `/snapshot` and in the list of dropped names on the page, until the viewer stops, whatever the switches say. A question with a space or a question mark does not. The key of a map can also be other data of any tool.

**Evidence.** The real command of `view env` posted a call with the one-word question `Zqdeploy_production`; `/snapshot` listed `tool_input.answers.Zqdeploy_production`. `Zq deploy now?` was not listed. That a real host sends this form was not observed here.

**Correction**, in `_field_names`: do not go below these two names.

```python
if isinstance(child, (dict, list)) and key not in ("answers", "annotations"):  # their keys are question text
    stack.append((path, child))
```

Tried on a copy: only `tool_input.answers` and `tool_response.answers` were left, and the 45 tests of `test_view_hooks` passed.

### Q5: the text outlives its question

**Scenario.** Without the viewer's own hooks, which is the usual case, no event proves that a question was answered. Its row must stay (REQ-039), but its text stays too, for hours or days. Turning off the switch at the source stops new texts and removes none. The text that is there leaves with a restart, and no document tells the user that this is how to withdraw the opt-in.

**Correction.** In both places of `_apply` that set a question row to `unconfirmed`, also set `row.text = None`. The row and its state stay, so REQ-039 holds. The price: a question of a subagent that is still open when the main turn ends loses its text and keeps its row. Tried on a copy: the text left at the end of the turn, and the 40 tests of `test_view_inbox` passed. Add to `VIEWER.md` and to the README of the companion: "To remove a text that the viewer already holds, stop the viewer."

### Q6 to Q9

- **Q6, correction:** `row.text ? h("p", { class: "inbox-text", translate: "no" }, row.text) : null`, with `translate` added to the permitted attributes (`ATTRS`) of `loom.js`, and a test of the attribute.
- **Q7, correction:** Q3 removes the case of a viewer without the option. With both switches on the relay stays, because the proof is not bound to a connection. Keep the warning about containers in `VIEWER.md` and the README.
- **Q8, correction:** put a fixed line before the text, for example "The agent asks:", in both languages, and give `.inbox-text` a border, so that a question cannot pass for a sentence of the panel. In `_parse`, also refuse U+061C, U+200B, U+200E, U+200F, U+2028, U+2029, U+2060, U+FEFF and U+E0000 to U+E007F as "text not kept". Do not refuse U+200D: some scripts and emoji need it. Change it for this text only; the pattern of the Loom contract is frozen.
- **Q9, correction:** `resource.setrlimit(resource.RLIMIT_CORE, (0, 0))` at the start of `view serve` with `--inbox-text`, and of `hook-check` for H4. Check on Linux what the dump service of the system does with it.

## What was tried and held

| Claim | Attack | Result |
|---|---|---|
| Off by default | No setting; a setting with another word; a home without settings | No text in the envelope (run) |
| Shown only with both switches | The four combinations through the real command and viewer | Text in `/pending` only with both (run). See Q2, Q3 and Q4 for what is around it |
| Only the question strings | Marks in header, options, answers, prompt, message, transcript path; the same field in H3, H5 and H6 | None travelled (run) |
| At most 2,000 characters | 20,000 characters; 2,000 of four bytes, of quotation marks and of control characters; half of a surrogate pair | Cut, or not kept with its row (run) |
| Text only after the proof | A listener that accepts, continues without a proof, uses the ingest token, repeats an old proof or closes; a listener on the port of a killed viewer | No text (run) |
| Time limit | No viewer, a stalled one, an answer byte by byte | Ends by its own limit and exits 0 (run) |
| Not on disk | Home, data, runtime and temporary directories after an end by `SIGKILL`; telemetry store with telemetry on; the record | Not found (run) |
| Not in the browser profile | 288 files of a real profile, UTF-8 and UTF-16, both switches on, after the browser closed | Not found (run). Compressed copies would not be seen |
| Not in process arguments or output | Process list of the viewer, arguments of the child processes, output of the viewer | Not found (run) |
| Not in other routes | `/`, `/snapshot`, `/events`; `/frame.svg` and `/frame.txt` have no handler | Not found (run), except Q4 |
| Not in telemetry or logs | The inbox route has no counter; request errors print nothing; the record takes closed codes only | Read, and the store was searched (run) |
| Other web pages | `Host` of another name (DNS rebinding), `Origin` of another site, of another port and `null`, `Sec-Fetch-Site: cross-site` | 403 (run) |
| Reading without the cookie | No cookie; the ingest token | 404 (run) |
| Other methods | `HEAD`, `OPTIONS`, `POST`, `TRACE` with the cookie | 405 without a body (run) |
| Markup | An image with a script handler, `<b>`, an address | Shown as text; no element, no link, no script (run in Chrome) |
| Title, address, storage, notification | Read in Chrome after the row was shown; the notification in Node | Title has the count only; no text in the address or in web storage; notification has type and count (run) |
| Restart | A viewer that was stopped and started again | The new one does not accept the old cookie (run) and starts without rows (read) |
| Prompt injection | Who reads `/pending`: the page and the acceptance script. The hook answers `{}` | No path from the text back to a model or a host was found (read) |
| Several workspaces | One viewer shows the questions of all registered workspaces of the user; an unregistered one opens no connection | As specified (existing tests, run) |

## The default build

- The companion is not in the default build of the plugin. It needs `--include-notices` (read; `test_notify_package` passed). No build was made for this review.
- Both text switches are off by default (run).
- **Not everything is inactive.** Every `view serve` has the inbox panel, `/hook/pending` and `/pending`, and answers a challenge that comes with the ingest token. Without the companion nothing sends to it, and without the option it keeps no text.

## Verdict

**Approve with fixes, for SPEC-061 T095 and for the inbox path of SPEC-094 T014.** Nothing critical or high is open, so the bar of T095 is met. The code of the text path may stay in the source, off by default.

Before a release ships a companion with the text switch:

1. Q1 is corrected, or the owner accepts it and the three texts say it.
2. Q2 and Q4 are corrected: the text passes a limit that the contract states.
3. Q3 is corrected in the code or in SPEC-094.

Q5 to Q9 can follow; the open ones are published. The corrections need a check by an agent that did not write them. This record ticks no task. T014 also needs the exact build that ships a companion.

## Not checked

- A session of a real host, and so the real form of a finished `AskUserQuestion` call, the order of background hooks and what the host stores itself.
- Linux and Windows in this review, a real container, and a computer with a second user. Q1 was shown with a second server of the same user.
- Firefox and Safari, a browser with extensions, a crash of the browser, translation, and a real system notification.
- Swap, hibernation and memory dumps.
- The rest of T014: H1 and H2, and the wrapper beyond the path of this text.
- The acceptance script, which was not run here.

## Corrections

Dated 2026-12-29, after the verdict, which stays as it was written. The author of the corrections is a model agent (Claude Opus 5.6) and not the reviewer. **Another reviewer has to judge them.** The code is in the commits `c7a00c8a`, `2e324d43`, `a46d53d3` and `b6ac8b07`. Each row names a test that failed on the code before its correction, except Q1: its tests could not start there, and the attack in Chrome was run on both.

| | State | What was built | Test |
|---|---|---|---|
| Q1 | corrected | The proposed design, wider and with two changes. The page of `/open` carries a view key of 256 bits, and the cookie alone gives the inbox rows without text (`textLocked`). **The cookie also opened `/snapshot`, `/events` and `/v1/usage`, a finding of its own that was older than the text; all three now need the key.** Change 1: the page keeps the key in `sessionStorage`, so a reload works. Change 2: the key is not tied to its cookie, because a second link in the same browser replaces the cookie of the first tab; so the cookie with the live key of another browser does open the text | `test_the_cookie_alone_opens_no_observed_data_and_cannot_obtain_a_key` and the three after it in `test_view_serve`; `ViewKeyTests` in `test_view_web_behaviour`; the sentinel test of `test_view_inbox` |
| Q2 | corrected | As proposed. Also a limit of 10 seconds for an answer, because a connection that stays silent would have kept the text | `test_the_text_leaves_the_page_when_the_viewer_does_not_answer_and_comes_back_with_it` |
| Q3 | corrected in the code | As proposed: the proof says whether the viewer shows text. SPEC-094 is true again | `test_the_right_proof_lets_the_body_leave_with_the_text_only_when_the_viewer_shows_it`; it went with the proof later on 2026-12-29, when a line of the owner file took its place, and `test_the_text_leaves_only_for_a_viewer_that_shows_it` in `tests.test_view_forward` holds it now |
| Q4 | corrected | Not by the names `answers` and `annotations`: for an `AskUserQuestion` call nothing below `tool_input` and `tool_response` is read for names. The keys of an object of another tool can still look like names; the contract says so | `test_no_question_becomes_a_name_of_the_inventory` |
| Q5 | corrected | As proposed. The row and its state stay (REQ-039). `VIEWER.md` and the README of the companion say how to remove a text | `test_a_text_leaves_when_its_row_becomes_unconfirmed_and_the_row_stays` |
| Q6 | corrected | As proposed. No translation was tried | `test_a_text_is_introduced_as_the_words_of_an_agent_and_is_not_translated` |
| Q7 | narrower; later on 2026-12-29 corrected with [the private socket](../../../specs/061-activity-viewer/amendment-inbox-20261224.md#the-private-socket-2026-12-29), to be reviewed: nothing goes to a port | Through Q3 a relay gets no text while the viewer runs without `--inbox-text`. With both switches on it stays, with its warning | `test_a_listener_that_reaches_the_viewer_can_relay_its_proof_and_gets_the_text_only_when_the_viewer_shows_it`; it went with the proof later on 2026-12-29, and `test_a_program_with_the_port_gets_no_text_and_nothing_to_relay` in `tests.test_view_forward` holds it now |
| Q8 | corrected | As proposed, and also U+00AD, U+2061 to U+2064 and U+206A to U+206F | the test of Q6 and `test_a_text_with_characters_nobody_sees_is_not_kept` |
| Q9 | half | The viewer with `--inbox-text` sets its limit for core files to 0. **The hook process does not yet.** Later on 2026-12-29 (`d2181f97`) the hook process for H4 does too, before it reads its input; test: `test_the_run_that_reads_a_question_writes_no_core_file`. To be reviewed. Not checked: a real dump, and the dump service of a Linux system | `test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option` |

**The attack of Q1 again**, in Chrome headless with a new profile and only loopback, with a real viewer and a second server on another port. Before the correction the second server got 200 with the text from `/pending`, and 200 from `/snapshot` and `/events`. After it: the rows without the text, and 404 twice. A script of the other page could read nothing and could not send the header, and its frame of the viewer was not readable. The key was not in the address, in the history of the tab or in the page after its start. A reload, and a second link in the same browser, kept the text in the first tab. A new tab had the row and the way to a new link. After the viewer was stopped the text left the page; a new viewer on the same port answered 404 to the old cookie and key. In the 289 files of the profile the text was not found, and the key was in the session storage file only.

**What is left of Q1.** The cookie alone still gives the type, state, tool name, branch and waiting time of each row. (Later on 2026-12-29 it gives nothing of the inbox: `/pending` needs the key.) A page that was served from the same port before the viewer, with a service worker, could answer for it ([contract](../../../specs/061-activity-viewer/contracts/ui-security-privacy.md#the-view-key)); read, not tried. Firefox and Safari were not tried.

### After an independent review of the corrections

Dated 2026-12-29, by the same kind of model agent as the corrections. The code is in the commit `4d8cae51`.

- **The page failed at random after the correction of Q1.** It asks for one module more, and the viewer kept the default of 5 connections that wait. The system reset some, so no script ran, and the key stayed in the page and the spent code in the address. Now 32 connections wait, the limit of the contract. In Chrome headless, a new profile for each load, on a busy computer: with the queue of 5 the key stayed in the page in 12 of 40 loads, with 32 in 0 of 40. Test: `test_connections_made_at_once_wait_and_are_all_answered`, which failed before with a reset connection.
- **Q1, the wiring in the command had no test.** `test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option` now also asks with the cookie alone. It fails when `view serve` gives that request the rows with text.
- **Q2, the test of the limit of 10 seconds could not fail.** It fails now when the page has no limit.
- **Texts.** `VIEWER.md` says what the cookie alone still gives, and the SPEC-093 note has a dated remark after the exception.
- **Open: ADR 0051 is not true in two places.** The validator hashes `docs/adr`, so an edit makes the `specs/*/assurance.json` records in `current` mode stale, and this work may not run the snapshot that renews them. It was tried: the validator failed with the notes and passed without them. Whoever may run it adds, without a change to the other words:
  - Decision point 3, after "any client that holds the Loom read cookie can read it.": "(Note of 2026-12-29: no longer the cookie alone. It also takes the view key of an opened link.)", with a link to the view key section of the contract.
  - The SPEC-093 bullet, after "the read cookie, and the note says so.": "(Note of 2026-12-29: the cookie and the view key. Both are Loom read credentials, so the exception stays, and it is narrower.)"

## Judgement of the corrections by a reviewer who did not write them

Dated 2026-12-29, on `80244445`. Reviewer: Claude Fable 5.2. **This is a model review, not a human one.** The reviewer wrote
neither the corrections nor this review, and changes neither the verdict above nor its tables. The trials, the reasons and
what was not checked are in [the judgement of the rows](security-rows-judgement-20261229.md).

- **Closed and signed:** Q1 for the text and for `/snapshot`, `/events` and `/v1/usage`; Q2; Q3 in the code; Q4; Q5; Q6; Q8; and
  the viewer half of Q9. Run against a real `view serve` on loopback: 13 combinations of cookie, key, `Origin`, `Host` and
  `Sec-Fetch-Site` on five routes, a second link, ten links for the limit of eight, the end of a turn, 26 characters nobody
  sees, five hook calls with a question as a key, and a new viewer on the same port. The eight test modules of the viewer pass
  (539 tests).
- **The two differences from the proposed Q1 are accepted.** The key in `sessionStorage`: that storage belongs to one origin
  with its port and to one tab, so the server of another port, which is the party of Q1, cannot read it. The key not tied to its
  cookie: what Q1 needs is that the cookie alone opens nothing, and a live key of another link is only in the hands of the
  same user. [Section 3.4](security-rows-judgement-20261229.md#34-the-two-differences-from-the-proposed-q1).
- **Not closed, low:** what the cookie alone still gets from `/pending`: the branch, the tool name, the state, the waiting
  time and the salted session identifier of each row. The correction calls the same for `/snapshot` "a finding of its own" and
  closed it there. [D3](security-rows-judgement-20261229.md#d3-the-cookie-alone-still-reads-the-rows-of-the-inbox) has the
  reproduction and the correction: without the key, no row and a count.
- **Not security-relevant, and left as they are:** the keys of an object of another tool, which `/snapshot` still lists as
  names and which only a tab with cookie and key reads; and 12 characters that show as nothing or as a blank and are still kept
  in a text (U+034F, U+115F, U+17B4, U+180E, U+2065, U+2800, U+3164, U+FFA0, U+FFF9, U+1D173, U+FE0F and U+E0100 were tried).
- **Not judged:** Q7 and the hook half of Q9. [Design V](security-rest-judgement-20261229.md#43-v-one-private-socket-to-the-viewer)
  is being built on another branch: Q3 must be judged again after it, because its proof travels on the channel that V
  replaces, and the test of Q4 must run on the socket. Q1, Q2, Q5, Q6, Q8 and Q9 are not touched by V.
- **Not checked:** no browser was run, so that the key is not in the address or the history, that a frame of the viewer cannot
  be read and that a reload keeps the text are from the record above and from how `sessionStorage` is defined. Also not: the
  wire of Q3, a translation, a core dump, a service worker, Firefox and Safari.

**The same reviewer, later on 2026-12-29, on `bead7800`,** after the private socket was built. Q3 and Q7 are closed and signed: the
sender takes the body with the text only when the owner file of the running viewer says that it shows text, before a byte leaves,
and no proof travels that a listener could pass on (run: a viewer without `--inbox-text` held no text; a real second user in a
container could not reach the socket). Both halves of Q9 are closed: the run of H4 sets the limit for core files before it reads
its input (read, and the test reads the limit inside the process; no dump was made). D3 is closed: `GET /pending` with the cookie
alone is 404 (run). The trials are in [the second judgement](security-rows-judgement-20261229.md#7-second-judgement-the-private-socket-2026-12-29).
