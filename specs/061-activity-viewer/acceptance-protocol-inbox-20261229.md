# SPEC-061 SC-047: acceptance protocol of the pending-attention inbox

Dated 2026-12-29. Written by a Claude Opus 5.6 agent, before any session of it. **The thirteen checks have no result yet:** the one run was
`not-carried-out` (see the note of 2026-12-31 after the run). It serves T094 of the
[inbox amendment](amendment-inbox-20261224.md#tasks). The script is `scripts/spec061_inbox_acceptance.py`. It was tested with a stand-in for the
host only (`tests/test_spec061_inbox_acceptance.py`), so every statement about the real host below, unless a dated note says that it was
observed, is a reading of the
[probe of SPEC-094](../094-companion-notices/evidence/probe-20261224.md) or unknown.

**Corrected on 2026-12-29, before any session**, after the [review of the question text](../../docs/development/plans/security-review-question-text-20261229.md):
the viewer now gives the text of a question only to who also sends the view key of the open link, so the script takes the key from the page of that link, as the
page itself does. No number and no check changed.

**The same day, also before any session:** the hooks and the companion now reach the viewer through a [private socket](contracts/ui-security-privacy.md#the-private-socket)
and not through its port. The script did not change: it takes the hooks from `view env`, and asks the viewer through the port with the cookie and the view key, which
every row now needs. The shield lets a socket file through. No number and no check changed.

**Changed on 2026-12-31, before any session**, after an independent review refuted the protocol and the script: the prompt of the question and
the way its dialog is seen, which line ends a turn, when the script refuses to start, when it stops without a retry, the automatic memory, the browser's
time limit and the paths of `shim`. The product changed too: the event of a subagent no longer removes the `turn-ended` row of its session
([amendment](amendment-inbox-20261224.md#row-lifecycle)). No registered number changed, and no check got easier. The text below says what holds now.

**Changed on 2026-12-31, after the first run.** `start` ran once and ended `not-carried-out` with `no-prompt-shown`: three sessions of the
first group (`s0012` to `s0014` of the ledger), all void, no message of a model, no check measured. The cause: the question of 2.1.358 whether
a folder is trusted has no numbers and marks `No, exit`; the script sent the return key, so the host ended. The stand-in of the tests drew a
numbered question that marked the option to trust, so no test could see it.

What was observed afterwards on the same host, profile and shield, in folders of their own:

- Four host starts without a prompt, to see the start screens. None sent a request to a model. They were not booked when they were made; they were
  booked later the same day as `probe` and settled `void` (`s0017` to `s0020`), so the times of those entries are those of the booking. After the trust
  question the host showed a one-time dialog about the automatic compaction, which the old rule took for the prompt. In one of these starts the
  return key of `/exit` confirmed its marked option (`Apply (all models)`), so the profile has it as answered. `settings.json` did not change.
- Two sessions with a model, booked as `probe` (`s0015` completed, `s0016` settled as `failed`: the probe stopped itself at the approval dialog
  before it answered, and the command did not run). The question dialog has the numbered options `1. Yes`, `2. No`, `3. Type something else`.
  The approval dialog asks `Do you want to proceed?` and has `1. Yes` to `4. No`. The two words that the script looks for are therefore there.
- In `s0015`, a prompt typed 0.3 s after the one before it was queued and taken again at once (`enqueue` and `dequeue` 6 ms apart), written into
  the transcript before the turn ended, and answered in the same message as that turn. It is one observation. **This is open:** if the host does
  the same in a run, the delay of the ended turn is a miss (`prompt-before-turn-end` or `no-prompt`) that says nothing about the viewer. This
  change does not touch how that delay is measured. It has to be decided before a new run.

What changed in the script: at the trust question it moves the mark down to the option that trusts the folder and only then sends the return
key; a screen that says `enter to confirm` is not the prompt; `/exit` is typed only at the prompt, and otherwise the host is stopped. If the
session that ends its turn is not at its prompt when the script is to end it, that is a miss (`no-prompt`) and its row change does not hold.
The stand-in draws the observed forms. No registered number and no check changed.

**Budget.** The route record gives this acceptance 12 sessions, and the run used 3 of them. A new run needs 9 and starts at most 12
(`mostSessions` counts one run, not the earlier one). The 9 that are left allow no void session; more than that, and whether the sentence about a
second acceptance below covers a run that was `not-carried-out`, are decisions of the owner. The six `probe` entries (`s0015` to `s0020`) are not among the 12.

**It opens no session by itself.** Before the first one: an independent agent has not refuted this protocol; the
[route record](../../docs/development/plans/beta-measurement-routes-20261228.md) is in effect and the owner has answered its requests;
and the progress record names the commit of this file.

## What runs

Three groups of three sessions of Claude Code, in this order. The three sessions of a group run at the same time.

| Group | Viewer | Companion | What it shows |
|---|---|---|---|
| `viewer-open` | open, with `--inbox-text`, and its own hooks from `view env` | on | the three rows, and what each does after the answer |
| `viewer-closed` | closed | on | the delay |
| `without-companion` | closed | off for that session (`enabledPlugins` in `--settings`) | the run to compare with |

In every group one session waits for an approval (`touch` of a new file through `Bash`), one for an answer to a question, and one has ended its
turn. Each has a new registered repository with a branch of its own, and the branch tells the row of each session. The two groups for the delay
repeat their situation five times in the same session, because one pair of times says nothing.

The question holds a new random code, the **sentinel**. The prompt gives it in two halves, because the host keeps its own history of prompts and
the search below must be able to find the whole code only where the question went. The prompt asks for the call of `AskUserQuestion` as the first action,
with no text before it. The script takes the dialog as there when its second option (`2. No`) is on the screen, which neither the prompt nor the
model's text has. A dialog seen before the time of the call in the transcript is a miss (`dialog-before-call` in `problems`), for the approval too.

**Profile.** `claude-inbox` of the route record: own HOME, configuration and Agent Braid data, outside the home of the account, with the shield without
Keychain. The two plugins are installed from the candidate, in the variant that has H3 to H6 (`--include-notices=inbox`); `plan` refuses a companion with other registrations. The script asks the host, without a
session, whether it is signed in and which plugins it has, and refuses to start with any plugin more or less, the built-in ones of the host excepted. It
types only the down arrow and the return key at the question whether the folder that it made is trusted (2026-12-31: the arrow, after the first
run), the prompts, the answers and `/exit`. At a sign-in or a first
choice of the host it types nothing. It does not open the sign-in file.

**Added on 2026-12-31, before any session:** the route has a field `shim`: null, or an absolute directory that is put first in the `PATH` of every program that the
script starts, and whose tree is hashed like the shield. For `claude-inbox` it holds a stand-in script named `security`, as at the sign-in. The shield denies the
exec of `/usr/bin/security`, so without the stand-in the host takes every Keychain call as a transient failure and does not write its credential file, for example
when it renews its token. No session had run when this was added. No number and no check changed.
A path with a `:` in it is refused.

**Added on 2026-12-31, before any session:** automatic memory is off (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`), as in the
[probe of SPEC-094](../094-companion-notices/evidence/probe-20261224.md).

**Preconditions of `start`** (2026-12-31, before any session). It refuses, and writes nothing, so that it can be tried again:

- `load-too-high`: the load average of the last minute is above the number of CPUs. Above it the handler can exceed its 1.5 s deadline, and a row or a delay would be that of the computer.
- `onboarding-not-completed`: `.claude.json` of the configuration does not have `hasCompletedOnboarding: true`. Only that key is looked at.

The script takes the host as at its prompt when the mark `❯` is on the screen and neither a numbered option (`❯ 1.`) nor the words
`enter to confirm` are (2026-12-31: the words, after the first run): at a dialog the same mark points at an option.

**Ledger.** Every session is reserved in `scripts/beta_session_ledger.py` with the purpose `inbox-test`, on the subscription route, before it starts.

## Numbers

<!-- registered-parameters -->
```json
{
  "mostSessions": 12,
  "groupAttempts": 2,
  "rounds": 5,
  "rowSeconds": 2.0,
  "holdSeconds": 8.0,
  "changeSeconds": 5.0,
  "delayShare": 0.5,
  "handlerRuns": 20,
  "pollSeconds": 0.1,
  "readySeconds": 60,
  "modelSeconds": 180,
  "screenSeconds": 30,
  "exitSeconds": 20
}
```

| Number | Where it comes from |
|---|---|
| `mostSessions` 12, `groupAttempts` 2 | 9 planned and at most 3 void sessions, from the route record |
| `rowSeconds` 2 | REQ-042: `hook-check` ends within 2 s, so a row that is not there by then was not sent. Counted from the dialog on the screen, or from the last message of the turn |
| `holdSeconds` 8 | the host's own notice about an approval came after 6.0 s (O4.3), and must add no row. It is below the 60.1 s of the notice about an idle session |
| `changeSeconds` 5 | SC-047 names no time. 5 s is the limit of the viewer's own hooks in `view env` |
| `delayShare` 0.5 | SC-047 says "no session is delayed" and names no number, and two runs never take the same time. See the next section |
| the others | limits of the script. No check compares with them |

## Checks

All thirteen must hold. Nothing is rounded in favour of the product.

1. **Three rows** (three checks): one row for each session, of the type `question`, `approval` or `turn-ended`, `pending`, with the right tool, and for the
   question with its text. Each opened within `rowSeconds`. The last message of a turn is a line of the assistant that has a text: a line with only the model's thinking can carry
   the same mark with an earlier time (2026-12-31).
2. **No other row** after `holdSeconds`, a different session for each, the oldest first.
3. **Each row changes by itself** (three checks): after the answer in the host, or after the end of the ended session, it is gone or `unconfirmed`
   within `changeSeconds`. Directly before the script answers or ends a session, a new answer of the viewer must still have the row of that session, `pending`.
   If it does not (`waited` is `false`), the row did not change because of its matter: `after` is `null` and the check does not hold. For the question the time counts from the answer in the transcript, also when the model goes on after it. For the approval it counts from the last
   message of the turn: the viewer cannot match an approval with its call, so the end of the turn is the first sign that it gets. For the ended session it counts from the end of its process.
   The script asks the viewer only with GET, with the cookie and the view key of its own open link. The receipt has the time of each row (`afterSeconds`), to the `pollSeconds` between two looks; a row that did not change in time is `null` in
   `after`. What is not seen: a row that leaves for another reason in the moment between that last look and the answer. A time below zero means that the row changed after that last look and before the moment from which the time counts, for example because the host ran its hook before it wrote the answer.
4. **It only notifies**: every answer says `executionAuthorization: false`, and no row has another state than `pending` and `unconfirmed`.
5. **The page** of the viewer in a real browser with a new profile shows the text and does not have it in its title. A browser that does not end in 90 s
   is `browser-timeout` in the receipt: the check does not hold, and the run goes on (2026-12-31).
6. **No delay with the viewer closed** (three checks). For the question and the approval the time is from the call in the transcript to the dialog on the
   screen. For the ended turn it is from the last message to the moment when the host takes the next prompt. That prompt is sent, with its return key,
   while the turn still runs (2026-12-31, before any session): the script sends it as soon as the host has taken the prompt before, and each of these
   turns writes the numbers from 1 to 40, so that it does not end first. The host queues the prompt, and both times are those of its own transcript, so
   the time that it takes to write a line is in neither (that 2.1.358 queues it in this way is
   in doubt since the first run: see the note of 2026-12-31 above). A turn counts only if the key was sent before the time of its last message; otherwise it is a
   miss (`sent-after-turn-end`), and so is a prompt that the host took before that time (`prompt-before-turn-end`). A `queue-operation` line is not taken
   as the taking of a prompt. The
   figure is the median of five with the companion minus the median of five without it. A host that waited for the handler would add at least the
   time of the handler, so before the comparison the script runs each handler 20 times without a host and takes the shortest. The session is delayed if the
   figure is **half of that time or more**. A time that is missing means that the
   check does not hold. For the ended turn the times must also be steady (2026-12-31, before any session): in each of the two groups that are compared,
   the second and the fourth of the five sorted times are less than that limit away from the median of the group. Otherwise the check does not hold, and
   the receipt says `too-noisy`.
7. **The sentinels are nowhere on disk**: not in any file of the profile, the data, the runtime directory, the telemetry store, the work directory or the browser profile, not in the
   output of the viewer, and in no Git object of the repositories, in UTF-8 and UTF-16. It counts only if the search finds a sentinel in a transcript of the
   host, which is outside the search by SC-047, and if every file could be read. Not opened: the sign-in file. Not seen: compressed or encrypted copies, and the memory that the system writes to disk.

## Outcomes and stop rule

- **`accepted`**: the thirteen checks hold. T094 is met on that host version, for that build.
- **`negative`**: the nine sessions ran and a check does not hold. It is published with its figure, "n of 13 checks", the failed ones and all times, and an issue says what is
  missing. Nothing is run again for a better result.
- **`not-carried-out`**: the script stopped before the nine sessions had a result. The receipt has the reason and what was seen. **This is not a negative of the inbox**, and
  does not meet the condition of the owner for the beta candidate.

| Case | What happens |
|---|---|
| **Void session**: every line of the transcript could be read, and none is a message of the model | its group has no data and runs again, once, with three new sessions. A second void session in that group, or one in another group after that, ends the acceptance, because twelve sessions are not enough any more |
| A group is void and one of its sessions did not show its prompt (2026-12-31) | it stops with `no-prompt-shown` and is not run again. The receipt has the `problems` of every void group in `voidGroups` |
| The model answered but did not bring the session into its situation, or a dialog was not seen | it counts as it ended: the check does not hold, and `problems` says why |
| A line of a transcript cannot be read and there is no message of the model | the same: a miss, not a void session |
| A file with a fixed hash changed, the ledger refuses, or the viewer does not start | it stops |
| The script is ended or crashes | a stop signal first ends its hosts and the viewer and then settles the entries, each on its own. An entry that the ledger refuses to settle stays open, and the others do not wait for it; after a crash or a kill, look for hosts, a viewer and open entries. Its sessions stay counted, and the directory cannot be used again. No receipt means `not-carried-out` |

A second acceptance needs a merged change of the product and new sessions in the budget, as in the route record.

## Hashes

`plan` writes the hashes of this file, the script, the modules that it takes its rules from, the host, both plugins, the shield and the route into `plan.json`, and `start` checks them before each
group. The hash of a plugin leaves out the markers that the host itself writes there (`.in_use/<number>`, `.orphaned_at`), by the rule of `agent_braid/plugin_package.py`; anything else in
those places counts as a changed file. The SHA-256 of `plan.json` goes into the progress record before `start`.

## What the receipt holds

Hashes, numbers, times, booleans and closed codes. No path, identifier, prompt, text or name of an account.

## Known limits

- In some transcripts, turns have a gap of 1.5 to 6 s between the last message and the hooks at the end of the turn. It is not explained. A group with
  two such turns among its five is `too-noisy`; one does not move the median (2026-12-31).
- That the host queues a prompt that is sent while a turn runs, and takes it after the turn, was seen in transcripts of the versions 2.1.270 to 2.1.354.
  It was not observed for 2.1.358 when this was written. If a host does otherwise, the turns are misses or the figure is another (2026-12-31).
  **The one observation on 2.1.358, after the first run, does otherwise** (see the note of 2026-12-31 above): open until it is decided.
- One host version, one computer, one run of each group.
- The words that the script looks for on the screen ("Do you want to proceed", "I trust this folder", `2. No`) are those of the program of version 2.1.358 or of a choice that the prompt asks for. That they appear
  in this way in a session was not observed by this script. If they do not, the result is a negative or `not-carried-out`, and `problems` says `no-dialog` or `no-prompt-shown`.
  The `probe` sessions of 2026-12-31 showed `Do you want to proceed` and `2. No` on 2.1.358.
- The transcript format is not a stable interface of the host.
- A profile that still asks for a colour theme at its first start gives void sessions. After the sign-in, look with the owner that the host starts at its prompt.
- A person who waits longer than a minute sees an `idle` row in the place of the `turn-ended` one. The script ends that session before it.
