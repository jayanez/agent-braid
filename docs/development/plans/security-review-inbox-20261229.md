<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Security review of the pending-attention inbox and the companion

Dated 2026-12-29. For SPEC-061 T095 and SPEC-094 T014.

## Scope and who

- **Read:** the code of `3adc60d1`: the companion (`integrations/agent-braid-notify`), `plugin_hook_check.py`, `view_forward.py`, `view_inbox.py`, the hook, inbox, open-code and owner-file parts of
  the viewer, and the inbox part of the page.
- **Who:** one model agent (Claude Opus 5.6) that had written none of that. This is not a human review and not a proof.
- **Not independent:** the same agent then wrote the path of the question text (commit `80b29f1e`) and the acceptance script. What this record says about those two is the check of their author.
  Another agent must review that difference before T095 and T014 close.

**Severity** as in the [review of the pilot build](security-review-alpha10-20261227.md).

**Threats considered:** another local process of the same user or of another one; a process that takes the port of a viewer that has ended; a hostile repository, tool name or question; an old viewer that
still runs; a full or slow computer; the question text on disk.

## Result

Critical: none. High: none. Medium: none open. One decision was pending and is taken here; it was not a finding in a shipped build, because `3adc60d1` never sends a text.

**Decision of T095: the stale owner file.** The lock on the owner file is strict enough for an envelope without text. It is not strict enough for a question text, because the order in which the kernel closes
the lock and the port of a killed viewer is not in our hands, and a container can share the runtime directory and not the network. So the viewer first proves, on the same connection, that it holds the owner
token, and the text leaves the process only after that. This closes the case of the killed viewer. In the case of the container it stops a listener that cannot reach the live viewer, and a relay
stays possible (I7) ([how](../../../specs/061-activity-viewer/amendment-inbox-20261224.md#the-proof-before-a-text)).

| | Severity | Finding | State |
|---|---|---|---|
| I1 | low | In the two cases above, a foreign listener can still receive the ingest token and an envelope without text: identifiers of the host, branch and tool name. With the token it can show false rows in a viewer until the token is rotated. Not reproduced: see the runs | Open, documented in the amendment |
| I2 | low | Any local process can hold the 32 connections of the viewer. Then a notice is lost (`refused`, run). The host does not wait | Open, documented in the contract |
| I3 | low | A viewer of an earlier version that still runs gets no question once the source switch is on: `timeout` after 1.5 s in the background, and the row is missing (run) | Documented in the amendment. Restart the viewer after an update |
| I4 | low | The viewer's own hooks (`view env`) post the whole input of a tool call, so also a question and its answer, to the viewer, whatever the two text switches say. The viewer drops the text on arrival (read) | Open, as in the contract. These hooks are set by hand |
| I5 | information | Without the viewer's own hooks an unconfirmed row does not leave. After 256 rows the new ones are only counted (run) | By design, REQ-044 |
| I7 | low | A listener in a container that shares the runtime directory and can also reach the port of the viewer on the host can relay the challenge, return the proof and receive the question text. It needs that sharing and only the switch at the source (`plugin notices --inbox-text on`): the viewer gives the proof before it reads the body, so a viewer without `--inbox-text` does not prevent it. Found by the independent review of this difference. The mechanism was reproduced on one computer, with the connection of the sender led to a listener (`tests.test_view_forward`); a real container was not tried | Open, documented in the amendment |
| I6 | information | The text is in the memory of the viewer and of each browser that opened it. The system can write memory to disk, and an extension of the browser can read the page | Not in our hands |

**Findings of the pilot review that touch this path.** 35: the comment is corrected; the order of the two reads did not change. 36, 37 and 38 did not change, and are open as low or information.

## The question text on disk

A sentinel in the question was looked for after real runs of the code:

| Where | How | Found |
|---|---|---|
| Home, data and runtime directory, telemetry store, delivery record, output of the viewer | The real `hook-check` and a real viewer, in the four combinations of the two switches, with telemetry on (`tests.test_plugin_hook_check_inbox`) | no |
| All of the above, a work directory and every Git object of the repositories | The acceptance script with a stand-in for the host, through the real wrapper (`tests.test_spec061_inbox_acceptance`) | no; a stand-in that writes it is caught |
| Profile of a real browser | Chrome 159 headless, new profile, four runs, 167 to 170 files, UTF-8 and UTF-16 | no; the page had the text, and its title did not |

Compressed or encrypted copies would not be seen. A session of a real host was not run: it is [SC-047](../../../specs/061-activity-viewer/acceptance-protocol-inbox-20261229.md). The host itself keeps the
question in its own transcript.

## Other runs

macOS arm64, Python 3.13, with a home of their own:

- A viewer was killed 83 times while four processes sent, two of them with text, and two others tried to take its port. A control connection showed that the foreign process had the port after all 83. It received
  no token and no text. This is a search and not a proof: I1 stays.
- Six changes of the new guards (the comparison of the proof, its key, a fixed challenge, no proof asked, the form of the challenge, the source switch) each made a test fail.
- Markup in a question arrived in the page as text and made no element; one with a direction override was not kept, and the row said so. `GET /pending` without the cookie gave 404.

Linux: the 28 tests of `test_notify_fail_open` and the 34 tests of `test_plugin_hook_check_inbox` and `QuestionTextTests` passed in a Debian 12 container on arm64.

**Not checked:** a real session of a host, Windows, the exact package that ships a companion, and Codex and OpenCode, which send nothing.

## Verdict

Approved at `3adc60d1`, without question text. The path of the text has no finding of medium or higher that its author knows; the relay from a container (I7) stays open as low. It needs its independent review before a release turns it on.
