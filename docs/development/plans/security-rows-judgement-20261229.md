<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Judgement of three sets of security corrections (2026-12-29)

Reviewer: Claude Fable 5.2. **This is a model review, not a human one.** The reviewer wrote none of the corrections and none of
their tests. Code read: `80244445`. The task was to refute that each correction closes its finding, and to sign only what
survives.

It covers three sets: the ownership commands ([design O](security-rest-judgement-20261229.md#41-o-the-ownership-commands-run-as-an-analysis)),
the places that another user can change ([design P](security-rest-judgement-20261229.md#42-p-a-place-that-another-user-can-change)),
and the question text of the viewer ([its review](security-review-question-text-20261229.md)). The rule for "security-relevant"
is the one of [the judgement of the rest](security-rest-judgement-20261229.md#1-what-the-texts-say-and-the-rule-used-here): R1
to R4, and "a sentence in a document does not close a defect".

It changes no code and no test, and it decides nothing for the owner. [Design V](security-rest-judgement-20261229.md#43-v-one-private-socket-to-the-viewer)
is being built on another branch and is not judged here; [section 5](#5-what-design-v-will-change) says which verdicts it touches.

## The state on 2026-12-30

This file grew by one dated section for each judgement, and the result below is the one of the first. **The state now,** after
[section 13](#13-eighth-judgement-a-link-at-an-output-w6-the-join-and-the-rows-that-were-left-2026-12-30):

- Every defect that this judgement opened is closed: D1, D2, D3, D4, D5 and W6. Rows 6, 36 and 38, the ownership commands, the
  rows of the viewer and the open page of a stopped viewer are signed as closed. W1 to W5 are corrected.
- In `0.1.0-alpha.10` nothing of this is high or critical: W1 and W2 are medium ([12.1](#121-the-severity-in-010-alpha10-nothing-is-high-or-critical)).
- Open, confirmed and security-relevant in a file that ships: only the three lows that another track corrects
  (`harness_evaluation.py`, `harness_refinement.py`, `system_one.py`). [13.5](#135-the-state) has the list of what was judged not
  security-relevant and left as it is.

## Result of the first judgement (2026-12-29)

- **Signed as closed:** the start of a program by the ownership commands (the medium of that row); 36; Q1 for the text and for
  the three routes of the correction; Q2, Q3, Q4, Q5, Q6, Q8, and the viewer half of Q9.
- **Not closed, each low, each with a small correction that is known:**
  - `check-ownership` gives a receipt that says nothing of an edit that Git does not look at. One setting of the repository
    leads there (`core.ignoreStat`), so it is not only a mark that the user set. New here; [D1](#d1-check-ownership-says-nothing-of-an-edit-that-git-does-not-look-at).
  - 6, for four tools and one command that do not ask the new question; [D2](#d2-four-tools-and-one-command-do-not-ask-who-can-change-the-place).
  - 38, for the three `view_*.py` files, as the row says. Another branch does them.
  - What the read cookie alone still gets from `/pending`: the branch, the tool name, the state and the waiting time of each
    row. It is the same class as what the correction of Q1 closed for `/snapshot`; [D3](#d3-the-cookie-alone-still-reads-the-rows-of-the-inbox).
- **Decided, with a reason each:** the volume that ignores ownership (accepted, with one sentence to correct); the three limits of
  `SECURITY.md` (not security-relevant); ordinary users (none was refused without need in what was tried); the two differences
  from the proposed Q1 (both accepted). They are in [section 3](#3-decisions).
- **No program of a repository started** in any trial, and **no place was accepted that a real second user could change** where
  the check looks.

**Later on the same day:** [section 7](#7-second-judgement-the-private-socket-2026-12-29) judges the private socket. 38 and D3, which are open
above, are closed there, with I1, I2, the second half of I4, I7, Q3, Q7 and Q9. D1 and D2 are still open here.

**On 2026-12-30:** [section 8](#8-third-judgement-d1-d2-and-the-commands-that-do-not-ask-2026-12-30) closes D1 and D2 and leaves one rest
open, D4: six experimental commands that do not ask who can change the place.
[Section 9](#9-fourth-judgement-the-open-page-the-3d-code-and-the-four-offers-2026-12-30) signs the row of the open page of a stopped viewer.
[Section 10](#10-fifth-judgement-one-check-for-every-command-that-takes-a-repository-2026-12-30) closes D4 and signs the row of the ownership commands; row 6
stays open for D5, the same order in registration.
[Section 11](#11-sixth-judgement-every-place-that-resolves-a-path-2026-12-30) closes D5 and signs row 6.
[Section 12](#12-seventh-judgement-the-places-that-write-2026-12-30) judges the places that write: nothing is high in `0.1.0-alpha.10`, the
correction holds, W6 is open, and `/dev/stdout` should work again.
[Section 13](#13-eighth-judgement-a-link-at-an-output-w6-the-join-and-the-rows-that-were-left-2026-12-30) closes W6, signs the nine rows that
another judge left, and gives the state.

## 1. The table

"Ran" is a run of this review, with the real code; "read" is the code only. Severity is as in the
[review of the pilot build](security-review-alpha10-20261227.md).

| Finding | Verdict | Severity | What was run | Reason |
|---|---|---|---|---|
| Ownership commands: a program of the repository starts | **closed** | medium | Ran: nine hostile set-ups, seven of them against seven command forms each (`check-ownership` with a working tree, a shared tree and a commit, `report-recovery` with a working tree and a commit, `audit-isolation`, `expand-ownership`). A filter through `include.path`, through `includeIf`, in `config.worktree`, in the own configuration of a linked worktree, and written as `[FILTER "Mine"] CLEAN`; a monitor and a hooks directory in `config.worktree`; hooks of the configuration for 13 events; an external diff, a textconv, a pager, aliases and some 20 more settings that name a program; hostile `GIT_*` variables of the caller; a `git` planted first on a relative `PATH`. Each control started the program with plain Git. Also the three test modules (95 tests) | Nothing started. A working tree with a filter or a hook is refused with a constant reason, and the commit is answered. The runner closes the environment for a caller that brings none |
| The same: a setting hides an edit | **closed for dates and for the monitor; not closed for what the index marks** | low | Ran: 13 ways to hide an edit. Seen by `check-ownership`: an edit of the same size and date under `core.checkStat=minimal` and `core.trustctime=false`; an edit under a monitor that reports nothing, with the valid bit set; a moved submodule under `ignore=all`. **Not seen, and the receipt says nothing:** an edit of a file that the index marks, reached through `core.ignoreStat=true` and a change of branch; uncommitted work in a submodule | [D1](#d1-check-ownership-says-nothing-of-an-edit-that-git-does-not-look-at). `report-recovery` says `unknown` in both cases, as documented |
| The same: the executable bit under `core.fileMode=false`, an ignored new file, line endings alone | **not security-relevant** | n/a | Ran: each is not listed, as with plain Git | It is what Git itself calls unchanged or ignored, `SECURITY.md` says it for the analysis, and SC-004 of SPEC-057 promises none of it (R3 holds). One sentence is missing, see [section 4](#4-what-is-needed-for-each-one-not-closed) |
| The four SPEC-057 evidence records | **true** | n/a | Ran: every input hash against the tree; the seven commands that they name (101, 52, 102, 81, 20, 43 and 45 tests, one skipped, all pass); `scripts/validate_spec_kit.py check` passes | The notes of 2026-12-29 give the numbers that the commands give. The field `testsRun` keeps the number of the first run, as in the records before |
| 6, the rest: another user, cases 1, 2 and 4 | **closed for registration, `analyze-work`, `analyze` and `prepare`; not closed for `execute`, `recover`, `status`, `verify` and `analyze-git`** | low | Ran, in a disposable Linux container without network and with real accounts: 22 layouts, and for each one what `place` says for the owner beside what a second user can really do at 14 places (exchange the checkout, add an entry at the top, exchange `.git`, add `commondir`, write `HEAD` and the configuration, add and write a ref, add `alternates`, and more). On macOS, same user only: 17 rights of an access list at 13 places, 23 modes, a linked worktree, a link on the way | No layout was accepted where the second user could change a place that is looked at, and none was refused where he could change nothing. The four tools and the command do not call `place` (read). [D2](#d2-four-tools-and-one-command-do-not-ask-who-can-change-the-place) |
| 6 and 36: a process of the same user | **outside the declared boundary** | n/a | Read | R1 to R3 hold as [section 3.1 of the judgement of the rest](security-rest-judgement-20261229.md#31-the-rests-of-6-and-36) says, and R4 holds now: the fourth entry of "What the Git analysis still trusts" in `SECURITY.md` names it |
| 36, the rest | **closed** | low | The same runs of `place`; `plugin_hook_check.py` calls it for every root before it holds the place (read). The hook check itself was not run against a second user | As 6, and the hook check is one of the callers that ask |
| 38 | **closed for the state directory, the result root, the notices and the Lightning store; not closed for `view_cli.py`, `view_export.py` and `view_serve.py`** | low | Ran on macOS: 12 access lists on a directory of mode 700 (an entry that allows anything to everyone, to a group with another member or to a service account refuses; an entry that denies, or allows to this user, to root or to a group of root alone, does not), a list that a directory above passes on, and the registry's own refusal. In the container: mode 750, and a POSIX list that lets a second user read, who then listed the directory. The three view files still accept a directory of mode 700 whose list lets everyone read (ran) | The row says the same. The other branch closes it |
| P: a volume of macOS that ignores ownership | **works as written; the deviation is accepted** | n/a | Ran on a disk image attached in the test directory, which macOS mounts without owners: refused with the accounts of this computer, where another person has one; accepted when nobody else has the group `staff` (that one answer replaced in the test) | [Section 3.1](#31-the-volume-that-ignores-ownership) |
| Q1: the cookie alone opens the text | **closed** | medium | Ran against a real `view serve --inbox-text` on loopback: 13 combinations of cookie, key, `Origin`, `Host` and `Sec-Fetch-Site` on five routes; the key in the query, as a second cookie, with a space, as the value of the cookie; a spent code; a second link; ten links, for the limit of eight; a new viewer on the same port. The eight test modules of the viewer (539 tests) pass | The text, `/snapshot`, `/events` and `/v1/usage` need the key. `GET /` and `/web/index.html` never hold one. The answer of `/open` has it once, with `no-store`. A pair that was dropped, and the pair of a viewer that has stopped, open nothing |
| Q1: what the cookie alone still gets | **not closed** | low | Ran: the cookie alone gets `id`, `type`, `state`, `toolName`, the salted `sessionId`, `branch`, `waitingMs` and `textLocked` of each row, also with `Sec-Fetch-Site: same-site` | [D3](#d3-the-cookie-alone-still-reads-the-rows-of-the-inbox). `VIEWER.md` says it; by the rule that does not close it |
| Q2: the page keeps the text | **closed** | low | Read `inbox.js`; its tests pass in Node. No browser was run here | Both places that mark the rows as old drop the text first, and a request ends after 10 seconds |
| Q3: one switch is enough for the text to leave | **closed in the code** | low | Ran: with a viewer without `--inbox-text` the sender answers `sent` and the viewer holds the row without a text. The wire was not captured here; the test of the two proofs passes | The proof says whether the viewer shows text, and a listener cannot turn one answer into the other without the owner token. A viewer of an earlier version still gets the text and drops it: start it again after an update |
| Q4: a question as the name of a field | **closed** | low | Ran: an `AskUserQuestion` call with marks as keys below `tool_input` and `tool_response`, three levels deep: none in `/snapshot` | What is left is not security-relevant: a key outside those two fields, or of a tool with another name, is still kept as a name (ran), and the only reader of `/snapshot` is now a tab of the user with cookie and key. The contract says it |
| Q5: the text outlives its question | **closed** | low | Ran: after the end of the turn the row is `unconfirmed` and has no text | As proposed |
| Q6: no request not to translate | **closed** | low | Read; the test of the attribute passes. No translation was tried | `translate="no"` on the element of the text, and the attribute is in the permitted list |
| Q8: who wrote the text, and characters nobody sees | **closed** | information | Ran: 26 characters, one in a text each. Not kept: 12, among them every one that reorders text, a tag character and the zero-width space. Kept: U+2065, U+180E, U+034F, U+115F, U+3164, U+FFA0, U+2800, U+FFF9, U+1D173, U+17B4, U+FE0F, U+E0100, and U+200C and U+200D on purpose | The fixed line and the border are there (read). What is kept shows as nothing or as a blank and reorders nothing; a blank is permitted anyway, and no model reads the panel. Not security-relevant. A longer list is in [section 4](#4-what-is-needed-for-each-one-not-closed), as an offer |
| Q9, the viewer half | **closed** | information | Read; the test sees the call with the option and none without | The limit for core files is 0 before the server starts. Not checked: a real dump, and the dump service of a Linux system. The hook half is open, as its row says |

## 2. The defects

### D1: `check-ownership` says nothing of an edit that Git does not look at

Low. Security-relevant by the rule: R1 fails, because a setting that the repository brings leads there without a process of the
user; R3 fails, because SC-004 of SPEC-057 says that an unobservable source is a refusal and that what is not observed is never
clean. `SECURITY.md` has "Unknown effects are not assumed safe" as a principle. No program starts and nothing leaves; the
commands are experimental and no tool or skill calls them.

**Reproduction** (ran, Git 2.54.0):

```sh
git init -q -b main repo && cd repo
git config user.name t && git config user.email t@example.invalid
printf 'a\n' > a.txt; printf 'b\n' > b.txt; git add . && git commit -qm base
git checkout -q -b other; printf 'other b\n' > b.txt; git commit -qam other; git checkout -q main
git config core.ignoreStat true              # the one setting that the repository brings
git checkout -q other; git checkout -q main  # an ordinary change of branch and back
git ls-files -v                              # "h b.txt": Git itself has marked it assume-unchanged
printf 'the work of the unit\n' > a.txt      # declared
printf 'an edit outside the declaration\n' > b.txt
```

With a declaration whose base is the first commit and whose unit `u` writes `a.txt`:
`agent-braid check-ownership <declaration> --repository . --source u=worktree:. --output <new file>` ends with status 0. The
receipt has `{"coverage": "complete", "id": "u", "observation": "observed"}` for the unit, `b.txt` is nowhere in it, and no limit
names the mark. `report-recovery` with the same source says `unknown` (`unobservable`).

The same without the setting: `git update-index --assume-unchanged b.txt` or `--skip-worktree b.txt` (ran).

**The submodule.** In a repository with a checked-out submodule, an edit and a new file inside the submodule are not in the
receipt either (ran; plain `git status` shows ` M sm`). The specification says that submodules are `unknown`. The documents say
this limit for `report-recovery` only.

**What is true in the documents.** [COMPATIBILITY.md](../../tooling/COMPATIBILITY.md), [PLUGIN_PRIVACY.md](../../tooling/PLUGIN_PRIVACY.md)
and the text at the top of `ownership_cli.py` say that `check-ownership` does not see an edit of a marked file. That is true.
They do not say that a setting of the repository makes Git set the mark, and they say nothing of a submodule for
`check-ownership`. The receipt itself says neither.

### D2: four tools and one command do not ask who can change the place

Low. `execute`, `recover`, `status` and `verify` of the plugin, and the command `agent-braid analyze-git`, do not call
`git_place.place` (read: its callers are registration, `analyze-work`, `analyze`, `prepare`, the hook check and `plugin
doctor`). `SECURITY.md` says so, in one sentence. By the rule that does not close it: R1 fails, because the party is another
user.

The earlier judgement expected the opposite ("get P as well, because P is in `place`"). That was wrong: these tools never
called `place`.

**What it leaves.** A new registration is refused in such a place, and so is `prepare`, without which `execute` has no batch
(by the description of the tool; not run). So what is left is: a workspace that was registered with an earlier version in a place that another user can
change; a place that was opened after the registration; and every path that is given to `analyze-git` by hand. There the
other user can exchange the checkout, and names and commit ids of another repository of the victim reach the victim's own
session. `plugin doctor` names such a place, for a user who runs it.

No reproduction was run: it needs a registry of an earlier version and a second account at once. The verdict is from the
callers of `place`.

### D3: the cookie alone still reads the rows of the inbox

Low. A browser sends the read cookie to every port of `127.0.0.1`. A web server of another user of the computer, on a page
that the user opens in the same browser, receives it and can ask `GET /pending` itself.

**Reproduction** (ran): start `agent-braid view serve --inbox-text`, send one question, open the link, and ask `/pending`
with the `Cookie` header alone. The answer is 200 with, for each row, `id`, `type`, `state`, `toolName`, `sessionId` (salted),
`branch`, `waitingMs` and `textLocked`, and with the counts of the document. The same request for `/snapshot` and `/events`
gets 404.

**Why it counts.** The correction itself calls it "a finding of its own" that the cookie opened `/snapshot`, `/events` and
`/v1/usage`, and closed that. A branch name and the fact that a question waits are observed data of the same kind. R1 fails.
The proposal of the first review left the rows on purpose, and `VIEWER.md` says what the cookie gets; neither closes it.

## 3. Decisions

### 3.1 The volume that ignores ownership

**Accepted.** Design P said that such a volume is refused. The code refuses it when another account has the group `staff`.

1. On such a volume no file has an owner: the system takes every account that reaches it for the owner. So there is no line
   between users that a check could hold. Who acts there acts, for the system, as the user. That is the case that the boundary
   of `SECURITY.md` names, by the system's own rule and not by ours.
2. Where another person has an account, the refusal is cheap and right, and it is there (ran).
3. Where nobody else has one, the accounts that are left are the ones of services, without a login. A process of such an
   account is a service that was taken over first. Plain Git gives no protection there either: it finds every file owned by
   whoever asks.
4. To refuse always would refuse every user of a Mac with a checkout on an external disk in the state in which macOS mounts
   it, also where no other person exists. The remedy needs an administrator, and a disk with exFAT or FAT has none. That is a
   refusal without need.

**One sentence to correct.** `SECURITY.md` says "when another person has an account on the Mac". The code asks whether another
account is in the group `staff`. A person whose account is not in that group is not counted: by reading, the guest account
when it is on, and an account of a network directory with another primary group. This computer has no guest account, so that
was **not checked**. [Section 4](#4-what-is-needed-for-each-one-not-closed) has the words and a wider test.

### 3.2 The limits that `SECURITY.md` states

All three are **not security-relevant**, for one reason: the looked-at directory above each of them is closed to others, so
another user can write there only where the user, an administrator or a tool of the user gave that one file or directory to
others by an act of its own. In the container the second user could write an object file, `info/exclude`, a file of the
checkout and a directory below its top only after the test had opened each of them with `chmod` (layout 9). A mask that opens
files opens the directories too, and those are refused (layouts 2 and 3c).

| Limit | Reason beside the one above |
|---|---|
| The files below `objects` | Git writes them read-only. A new object, an `alternates` file or a pack needs a directory below `objects`, and those are looked at |
| Another directory of the Git directory (`info/exclude`, `info/attributes`, `hooks`, `modules`) | The directory itself is looked at, as an entry at the top. `info` has few files, so a look at them costs nothing: an offer in section 4, not a condition |
| What is in the checkout below its top | The answer is about what is in the working tree, and it says truly that it changed. Nothing promises who wrote a file. A name that another user puts there is data of a repository that the user registered, as in finding 14 |

Two cases that the text of `private_place.py` names are missing in `SECURITY.md`: a sandbox with its own numbers for users,
where an owner can show as the owner of `/`; and what another process already has open. That is R4 for those two, and one
sentence.

### 3.3 Ordinary users

**None was refused without need** in what was tried:

- macOS: the clone of this review below a home directory, and a repository below `/tmp`, are accepted. An entry that denies, as macOS puts on a home directory, is no reason.
- Linux, in the container: a home of mode 755 with mask 022; a mask that lets the group write, with a private group; below
  `/tmp`; below a team directory with the sticky bit; below `/usr/local/src`, which belongs to a group without members; a user
  number without an account. All accepted, and the second user could change nothing there.
- Refused, and each time the second user could really make the change: a mask that lets a group with another member write; a
  team directory without the sticky bit; a top directory of mode 777 or 1777; a directory that the other user owns; a POSIX
  list with write for him; a `HEAD` that a shared group can write.

**Not measured:** the CI runner, the corpus of false "safe" answers, and a home in a network directory. Design P asked for
the first two before the merge; the commits of P and the triage have no record of them.

**For the tests.** `tempfile.mkdtemp` makes a directory of mode 700, and below it nothing counts. A test that forgets this
proves nothing: the first probe of this review accepted everything for that reason.

### 3.4 The two differences from the proposed Q1

**The key is in `sessionStorage`: accepted.** The proposal kept it in a script variable, so a reload lost the text.

- `sessionStorage` belongs to one origin, and the port is part of the origin. The server of another port, which is the party of
  Q1, is another origin and cannot read it. It gets the cookie because cookies do not look at the port; nothing sends it the key.
- It is in one tab. A new tab has none and gets the rows without text (ran at the level of HTTP).
- The browser can write it to its profile. The cookie is there too, and whoever reads the profile is the same user. Both are
  worth nothing once the viewer stops (ran: 404 from a new viewer on the same port).
- The cost: a script of the viewer's own origin can read it, where it could not read a variable of a module. The policy of
  the page allows scripts of the origin only and needs Trusted Types, and a text is written as text. A service worker that an
  earlier program left on the same port could read the page with or without this choice; the contract says it. Not tried.

**The key is not tied to its cookie: accepted.** The cookie of a port has one name, so a second link in the same browser
replaces it for every tab. A tied key would take the text from the first tab at that moment.

- What Q1 needs is that the cookie alone opens nothing. That holds.
- To gain from a pair that is not tied, a party needs a live key of another link. A key is only in the answer of `/open`, and
  an open code needs the owner token or the output of the viewer. Who has those is the same user.
- Ran: a cookie with the key of a dropped pair gets no text; a dropped cookie with a live key gets 404.

## 4. What is needed for each one not closed

**D1.** In `_observe_source` of `ownership_cli.py`, for a working tree and before the first observation, read the marks as
`_uncommitted` does (`_marks`, with the private index):

- when `marks.names` is not empty, refuse with `ERR-UNOBSERVABLE-SOURCE` and a constant reason, for example "worktree source
  has an index entry that Git does not compare" (`report-recovery` then says `unobservable`, as now). What a sparse checkout
  left out is already not counted;
- for each name in `marks.submodules`, add `{"path": <name>, "reason": "submodule"}` to `unknown` of the unit, which makes
  its coverage partial; on a shared tree, list the path as changed.

Tests, in `tests/test_git_repository_programs.py`: the reproduction above ends with a refusal and writes no receipt; the two
marks by hand too; a filled submodule gives `unknown`, and an empty one in a linked working tree does not. Then one sentence
less in the three documents, and the four records again. Also one sentence in `PLUGIN_PRIVACY.md`: for the ownership commands
too, a change of the executable bit alone under `core.fileMode=false`, an ignored file and a change that Git takes away on
commit are not listed.

**D2.** One of two:

- (recommended) when the plugin server takes its snapshot of the registry, call `git_place.place(root, configured=True)`
  for each workspace and each of its worktree roots, and give a workspace whose refusal has `open` the state that the router
  already has for one that cannot be used ("This registered workspace is unavailable; read plugin-status, then repair or remove
  it with setup"). That is file reads only, once for a connection, and covers all four tools. `plugin doctor` already names the
  place and the remedy;
- or call it at the start of each of the four tools.

For `agent-braid analyze-git`: call `place` for the repository of the request before the first Git command and refuse with
the same reason, or keep the sentence in `SECURITY.md` and have the tech lead judge that one command apart. Tests: a workspace
whose top directory is opened after its registration is refused by each of the four tools; the sentence of `SECURITY.md` then
loses those names.

**38.** The same call in the three view files (`private_place.private` in the place of the test of the mode), on the other
branch. A test for each: a directory of mode 700 with a list that lets everyone read is refused, and one with an entry that
denies is accepted.

**D3.** `document_without_text` of `view_inbox.py` gives no row: `"rows": []`, a new member `"locked": <number of rows>`, and
the members that say nothing of a session (`schemaVersion`, `executionAuthorization`, `maxRows`, `questionText`). The page shows
"<n> waiting; open a new link to see them" where it shows the locked rows now. Tests: the cookie alone gets no `branch`, no
`toolName`, no `sessionId` and no `waitingMs`; the sentence of `VIEWER.md` and the one of the contract change with it. If the
tech lead keeps the rows for a new tab, this stays open and published, and counts under AXM-06 (a) until the owner decides.

**The sentence of 3.1.** In `SECURITY.md`: "Such a volume is refused when another account of the Mac is in the group `staff`,
which macOS gives to the account of every person that it makes." And, as an offer: in `_without_owners`, count also every
account with a number of 500 or more, or 201, that is not this user. That needs a Mac with a guest account to be tried.

**The sentence of 3.2.** In `SECURITY.md`, after "on a volume that ignores ownership": "In a sandbox with its own numbers for
users it can take the owner of a file for root, and it does not see what another process already has open."

**Offers, not conditions.** For Q8: add U+034F, U+115F, U+1160, U+17B4, U+17B5, U+180B to U+180F, U+2065, U+3164, U+FFA0, U+FFF9
to U+FFFB, U+1D173 to U+1D17A and U+E0100 to U+E01EF to the characters that are not kept. For P: walk `info` as `refs` is walked.

## 5. What design V will change

V moves what Agent Braid itself sends from the port to a socket in the private runtime directory. Of the verdicts above:

| Verdict | After V |
|---|---|
| Q3 | To judge again: the proof and its two answers travel on the channel that V replaces |
| Q4 | The rule for the names stays; the route of the viewer's own hooks moves to the socket, so its test must be run there |
| Q7, I1, I2, I4 (second half), I7 | Not judged here; V is their correction |
| The 32 waiting connections of `4d8cae51` | Read only. V gives the socket a limit of its own |
| Q1, D3, Q2, Q5, Q6, Q8, Q9 | Not touched: the page, the cookie, the key and the memory of the viewer stay on the port |
| 38 in `view_serve.py` | The socket rests on the runtime directory being private. So V needs the correction of 38 there, or it inherits the defect |

## 6. What was run, and what was not

Run on macOS arm64 with Git 2.54.0 and Python 3.13, with a home, a data directory and a temporary directory of their own; and
in one disposable Linux container (Debian 12, Python 3.13) without network, as root with four accounts made for the test:

- the trials of sections 1 and 2, with scripts that are not in the repository;
- `tests.test_git_repository_programs`, `tests.test_recovery_report`, `tests.test_ownership_receipt` (95 tests);
  `tests.test_private_place`, `tests.test_git_place` (53, 1 skipped: the POSIX access lists of Linux, which the container
  covered); `tests.test_plugin_doctor` (33); the seven commands of the four records; the eight view modules (539 tests);
- `scripts/validate_spec_kit.py check`, before and after the documents of this review.

Not checked:

- **A second user on macOS.** The access lists and the volume were tried with the accounts that the computer has, as the same
  user. The second user was real only on Linux.
- **A browser.** No page was loaded. That the key is not in the address or the history, that a frame cannot be read and that a
  reload keeps the text are from the author's record and from how `sessionStorage` is defined. Firefox and Safari: by nobody.
- The wire of Q3, a translation, a core dump, a service worker.
- The hook check, registration and the four tools against a second user; D2 is from reading.
- Git before 2.45.1, a partial clone, the rates of an exchange, Windows, the CI runner, the corpus of false "safe" answers, the
  built package and the complete test suite.
- Design V, Q7, the hook half of Q9, and every row that is not named in section 1.

## 7. Second judgement: the private socket (2026-12-29)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `bead7800`, which has
[design V](security-rest-judgement-20261229.md#43-v-one-private-socket-to-the-viewer), the correction of 38 in the three view
files and the correction of [D3](#d3-the-cookie-alone-still-reads-the-rows-of-the-inbox). D1 and D2 are corrected on another
branch and are not judged here. The task was again to refute.

**Result.** Every row of this section is signed as closed, and no new defect was found. Four limits stay, and none of them is
security-relevant under the rule; [7.2](#72-the-limits-that-stay) has a reason for each. Three offers and two sentences are in
[7.3](#73-offers-and-sentences).

### 7.1 The table

| Finding | Verdict | Severity | What was run | Reason |
|---|---|---|---|---|
| I1: the token and an envelope reach another listener | **closed** | low | Ran on macOS with a real `view serve`: the viewer killed, another listener put on its port, then the sender and the printed hook: the listener received no connection. In a Linux container with a real second user: he could not connect to the socket, list the directory, read the token or the owner file, put a socket there, remove the socket or exchange the directory (seven refusals) | Nothing that Agent Braid sends goes to a port. The order in which a port and a lock are freed no longer matters |
| I2: 32 connections keep notices out | **closed** for all that Agent Braid sends | low | Ran in the container: while the second user held the connections of the port, the page got 503, a question was `sent` and `view open` gave a link. The same on macOS with 40 connections | The socket counts its own connections, and another user cannot open one there. The page: [7.2](#72-the-limits-that-stay) |
| I4, second half: the printed hook sends without a viewer | **closed** for the hook that this version prints | low | Ran: with the viewer stopped or killed the hook ends with "connection refused" and a listener on the port receives nothing; with the viewer running the event arrives; `view env` prints no network address | The hook of `0.1.0-alpha.10`: [7.2](#72-the-limits-that-stay) |
| I7: a relay from a container | **closed** | low | The seven refusals above. A second user cannot put a socket in the runtime directory, and there is no proof to pass on | A container that shares the directory and runs as the same user is the same user; the contract says so |
| 38 in `view_cli.py`, `view_export.py`, `view_serve.py` | **closed** | low | Ran on macOS: with a list that lets everyone in, `view serve` and `view env` refuse and name `chmod -N`, the destination of an export is refused and a watch root is not taken as private; an entry that denies changes nothing. In the container: a POSIX list for the second user is refused by `view serve` and `view env` | With the first judgement, 38 is closed in every file |
| Q3: one switch is enough for the text to leave | **closed** | low | Ran: a viewer without `--inbox-text` gets the envelope and holds no text. The owner file of a viewer with the option has the third line, and only then the sender takes the body with the text (read) | The choice is made before a byte leaves, from a file that only this user can write and that a running viewer holds locked. No proof travels any more |
| Q7: the relay of the proof | **closed** | low | As I7 | Nothing is left to relay |
| Q9, both halves | **closed** | information | Read; the test reads the real limit inside the hook process for every handler: 0 for H4 and unchanged for the others. No dump was made | The run of H4 sets the limit before it reads its input. The other handlers read the whole input of the host too, which can hold a tool input; see the offers |
| D3: the cookie alone reads the rows | **closed** | low | Ran: `GET /pending` with the cookie alone is 404, with the key 200 | The keyless answer is gone |
| The exporter of the host, new row | **agree: not security-relevant today**, and the condition is accepted | n/a | Ran: `/v1/logs` and `/v1/metrics` answer 404 with the right token, with a wrong one and with none, on the port and on the socket; `view env` and the user documents name no exporter setting | No packaged file sends such data, prints the setting or takes the data. The ingest token is worth nothing on the port now: every route that took it there answers 410 or 404. One sentence of the contract is not true, see [7.3](#73-offers-and-sentences) |

**What the change added.**

| Point | Ran | Finding |
|---|---|---|
| The socket: name, mode, removal | The directory has `view-ingest-<port>` with mode 600 beside the owner file; a clean stop leaves the token file alone | As designed. The socket goes before the owner file |
| A leftover of a killed viewer | After `SIGKILL` the socket and the owner file stay; the sender says `no-viewer`, the hook is refused by the system, `view open` says that the viewer has ended; the next viewer, on another port, removes both | No use of a leftover was found |
| A link or another file in its place | A regular file, a link to a file outside, a link that leads nowhere and a directory, each with the name of the socket: the viewer does not start, says "something else has its name", leaves the entry and the file outside as they were, and leaves no owner file | Only this user can put it there |
| The third line of the owner file | A viewer of `0.1.0-alpha.10` writes none, and its sender does not know a file with one | Both fail closed, see the mixes |
| The change of working directory for a long path | A runtime directory with a path of 213 bytes: the viewer starts, `view open` and the printed hook work from another directory | **Safe as it is used, not safe with threads.** The three callers (a hook, `view open`, a viewer before its first thread) have one thread. Two threads in it at once can leave the process in the runtime directory (read). See the offers |
| The queue of 128 and the waiting sender | With 32 connections held on the socket by the same user the sender gets `refused` at once; with the queue full after 129 more it waits and ends with `timeout` at its deadline of 2 s, not later; after they close it is `sent` | Only this user can do it. The sender never passed its deadline |
| The 410 answer | On the port, a private route with the right token gets 410 and nothing of the body is kept; with a wrong token or none 404; the page then states `earlierHooks` | Who can see the difference has the token already |
| `delete-data` with a leftover socket | The test module passes; a socket counts only with that name and in a viewer directory (read) | Not run by hand |

**Each mix with `0.1.0-alpha.10`,** run with the Python files of the published tag:

| Viewer | Sender | Printed hook | `view open` |
|---|---|---|---|
| this version | of alpha.10: `no-viewer`, because it does not know the owner file with a third line (without `--inbox-text` it posts to the port and gets 410, read) | of alpha.10: posts to the port, gets 410, and the page says so | of alpha.10: fails |
| alpha.10 | of this version: `unreachable`, nothing leaves | of this version: no socket, nothing leaves | of this version: fails and says to start the viewer again |
| stopped, another listener on its port | both: nothing | of this version: nothing. **Of alpha.10: the whole payload and the ingest token** (ran) | n/a |

### 7.2 The limits that stay

| Limit | Under the rule | Reason |
|---|---|---|
| The page can be kept from loading | **not security-relevant** | As decided in advance in [3.3 of the first judgement](security-rest-judgement-20261229.md#33-i2). Ran with a real second user: nothing of the product's work is lost, nothing is disclosed or changed, and the failure is a visible 503. The contract says it (R4) |
| Hooks that `0.1.0-alpha.10` printed | **not a defect of a packaged file of this version; not counted under AXM-06 (a)** | R1 fails for them: a listener of another user gets the payload (ran). But the text is in the settings of the user, written by hand from the output of the earlier version, and `view env` writes nothing. This version refuses them with 410, the page says what to do, and `view env` and `VIEWER.md` say it. **Condition for the release:** its notes say, where a user who updates reads them, that the hooks must be printed and merged again |
| The printed hook sees owner and mode, not an access list | **not security-relevant** | R1 holds: on macOS a list reaches the directory only when the owner or root adds one later, or when something other than this version makes the directory below one that passes a list on. Ran: this viewer removes a directory that it made with such a list, and `view serve` and `view env` refuse one that is there. On Linux the mode shows a POSIX list, and the hook stops: the second user had a socket with the name of the viewer and received nothing (ran). What the limit costs was also run on macOS, with a socket of that name where no viewer ran: the hook sent the payload and the token. An offer closes it |
| A process of the same user | **outside the declared boundary** | R1 to R3 as for 6; R4: the contract names it twice |

### 7.3 Offers and sentences

None is a condition of a verdict.

- **The printed hook:** before it connects, `os.stat("view-ingest-"+p).st_uid==os.getuid() or sys.exit()`. A socket that another
  user put there is his, whatever let him in, so the hook then needs no access list.
- **The working directory:** say in `_working_in` that it is for a process with one thread, and let `connect_private` hold a
  module lock around it, so that a later caller with threads cannot leave the process in another directory.
- **Q9:** set the limit for core files in every handler of `hook-check` that reads the input of the host, not only in H4.
- **The contract:** its route table says of `/v1/logs` and `/v1/metrics` "OTLP HTTP/JSON ingest, append to memory", and its text
  says that an exporter of the host sends to the port. `view serve` takes none of it today. Say "planned (VIS.1b); today 404".

**Seen on the way, in no row, read and not run.** A page that stays open after its viewer has stopped keeps asking the port for
`/pending`. A program of another user that takes the port then can answer, and the page shows its rows under "The agent asks".
The cookie and the key that the page sends are worth nothing by then. It is older than V and needs a row of its own.

### 7.4 What was run, and what was not

Run on macOS arm64 with Python 3.13 and in disposable Linux containers without network (Debian 12, Python 3.13, accounts made
for the test), with a home and a temporary directory of their own:

- the trials above, with scripts that are not in the repository;
- ten test modules on macOS (540 tests, all pass): the viewer, its sender, the inbox, the hooks, the command line, the page in
  Node, the boundaries, the export, `delete-data` and the hook check of the inbox;
- on Linux `tests.test_view_forward`, `tests.test_view_serve` and `tests.test_view_inbox`: 235 tests, one skipped and one failed,
  `test_a_process_that_sends_shows_the_token_nowhere`, because the image has no `ps`. That is the container, not the code.

Not checked:

- **A second user on macOS.** There the access lists were tried as the same user, and the second user was real only on Linux.
- A browser, a real host session, a real core dump, Windows, the built package and the complete suite.
- `delete-data` by hand, and two threads in the change of working directory.
- A viewer on `::1`, which has no socket and no owner file, as before.
- D1 and D2, which another branch corrects.

## 8. Third judgement: D1, D2 and the commands that do not ask (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `c64e40f7`. The row
"Open page of a stopped viewer" and the four offers of section 7 are left out here; they come next.

**Result.** [D1](#d1-check-ownership-says-nothing-of-an-edit-that-git-does-not-look-at) is closed.
[D2](#d2-four-tools-and-one-command-do-not-ask-who-can-change-the-place) is closed for the tools of the plugin and for
`analyze-git`, and the choice to ask on each call is better than the one this judgement proposed. **One rest is open, low:**
six experimental commands still answer from a place that another user exchanged ([D4](#d4-six-experimental-commands-answer-from-an-exchanged-checkout)).
The other experimental commands and the older endpoint are not security-relevant.

### 8.1 The table

| Finding | Verdict | Severity | What was run | Reason |
|---|---|---|---|---|
| D1: `check-ownership` and what Git does not look at | **closed** | low | Ran 18 working trees. Refused, with the constant reason and no receipt: the reproduction of D1 (`core.ignoreStat` and a change of branch), the same as a shared tree, both marks set by hand, a mark in a linked working tree, a mark in a split index. Listed as `unknown` with partial coverage: a submodule with files, edited or not, also on a shared tree, and a gitlink without `.gitmodules`. Answered as before, with the edit in the receipt: a sparse checkout without and with a cone and a sparse index, a file written where the sparse checkout had left one out, a linked working tree whose own index has no mark while the main one has, an entry added with `-N`, and a linked tree where the directory of the submodule is empty. The three test modules pass (99 tests) | The marks are read with the private index before the comparison, as `report-recovery` does. No way was found to a receipt that says nothing |
| The four SPEC-057 records | **true** | n/a | Every input hash against the tree; the commands that they name give the numbers of their last notes (101, 102, 81, 20 and 45 with one skipped); `validate_spec_kit.py check` passes | |
| D2: `execute` | **closed** | low | The test of a place that is opened after its registration passes (in `tests.test_private_place`, 78 tests, 1 skipped); `_source_limits` read | Refused before the grant is read or used. One call of `place` on each call |
| D2: `status`, `verify`, `recover` go on, with the reason in `limits` | **closed; to go on is safe** | low | Read: `verify_policy_plan`, `_dispatch`, `_safe_error`; the same test | [8.2](#82-decisions) |
| D2: `analyze-git` | **closed** | low | Ran in a container with a real second user. **Before** (the code of `a48a741a`): he moved the checkout away and put a link to a private repository of the victim, which he cannot read, in its place; the answer of the victim had the two file names of that repository. **After:** refused, before and after the exchange and with the checkout put back, as long as the directory above is open; answered with the sticky bit on it and with it closed. The refusal names the directory and the command | Every path of the request is looked at as it was typed, and Git is asked in that path |
| The commands that do not ask | **six are security-relevant, low, open; the others are not** | low | Ran with the real second user: after the same exchange `check-ownership` wrote a receipt with the file names of the private repository | [D4](#d4-six-experimental-commands-answer-from-an-exchanged-checkout) |
| Design P: the corpus before and after | **agree** | n/a | Ran the corpus on this code: 157 of 157 agree, 0 false safe, status 0, by the functions and by the service. As the record says, that proves little about P on a computer whose temporary directory has mode 700; its third row, in a container with the directories opened, was not repeated | |
| Design P: the layout of a runner | **agree, not repeated** | n/a | Its seven rows agree with the 22 layouts of [3.3](#33-ordinary-users): a private group or mask 022 is accepted, a shared group with mask 002 is refused, and each time the second account could or could not write as the answer says | A real runner was run by nobody; the record says so |
| The sentences of `SECURITY.md`, `PLUGIN_PRIVACY.md`, `COMPATIBILITY.md` | **true** | n/a | Each named caller was found in the code; the three refusals of the new row of `COMPATIBILITY.md` were run | The sentence about the experimental commands is true and does not close D4 |

### 8.2 Decisions

**On each call and not in the snapshot of the registry: agreed.** The proposal of this judgement was the weaker one. A place
that is opened while a connection is up is seen only on each call, and a refusal of the whole workspace would have taken away
the tools that finish a run. The cost that the author measured is about a millisecond.

**`status`, `verify` and `recover` go on: safe.** Each makes the whole plan again from the source and takes it only when it is
equal, byte for byte in its canonical form, to the plan of the call, with commits, trees and the digests of the patches. The
request of a run holds full object ids and no names. So a source that another user exchanged can stop the three tools and
cannot put anything of another repository into their answer: what they return is the plan that the caller sent and the state
of the private run. A refusal is a constant text; what Git printed is not passed on. `recover` writes only in the private run
and only after that comparison and with a grant of its own. Not run here: an exchange during `recover`.

**Ordinary users of `analyze-git`: none refused without need,** but three are refused who were answered before. Ran, in the
container, 15 layouts. Accepted: a plain clone, a subdirectory of it, a link of the user to it, a linked worktree as a source
and as the repository, a local clone, the checkout of a submodule, a clone below `/tmp`, and a mask of 002 with a private
group. Refused now and answered before: a clone with `--shared`, one with `--reference`, and a directory with
`--separate-git-dir`. In each of these the answer comes from Git data outside the directory that was named, which is what the
tools refuse for a registered checkout, and the refusal prints the one command that helps. A bare repository, a shallow clone
and a path that does not exist were refused before too.

### D4: six experimental commands answer from an exchanged checkout

Low. `plan-git`, `prototype-git`, `check-ownership`, `report-recovery`, `expand-ownership` and `audit-isolation` take a
repository, and a base or a source by name or as a working tree, and do not ask who can change the place. It is the leak of
`analyze-git`, by the same way. R1 fails: the party is another user. `SECURITY.md` says that they do not ask; by the rule that
does not close it, and AXM-06 (a) has no exception for code of the laboratory that ships.

**Reproduction** (ran, Linux container without network, two real accounts): a directory `/srv/open` of mode 777 without the
sticky bit; in it a checkout of the first account with the branches `main` and `left`; in a directory of mode 700 of the first
account a second repository with the same branch names and other files. The second account runs
`mv /srv/open/proj /srv/open/proj.x && ln -s <the private repository> /srv/open/proj`. The first account then runs
`agent-braid check-ownership <declaration with base ref main> --repository /srv/open/proj --source u=commit:left --output <new file>`.
It ends with status 0 and the receipt lists the file names of the private repository. `analyze-git` with the same path is
refused. `plan-git` and `prototype-git` were not shown: in that container `plan-git` refused also in a closed place, for
another reason. They are named from the code, which reads the repository as `analyze-git` did.

**Not security-relevant:** `verify-git`, `verify-plan`, the commands of a run (`*-git-run`, `*-policy-run`) and
`python -m agent_braid.mcp_runtime`. Read: their requests hold full object ids, as the runs of the plugin do, so an exchange can
stop them and cannot bring a name into an answer (R1 holds: no way for another user). Not run.

**Proposal: one check, in `_repo_root` of `git_adapter.py`.** Every one of the six, and `analyze-git`, takes each repository
and each working tree through that function, which already asks Git for the top directory.

1. `_repo_root` takes the path **as it was given**, and makes the check that `_analyze_git` of `cli.py` makes now:
   `git_place.given(path)`, then `confirm_place(root, shared, budget, asked)`, whose question to Git takes the place of the
   `rev-parse --show-toplevel` that is there. A refusal becomes an `InvalidGitAnalysis` with the constant reason.
2. Its callers stop resolving the path first (`Path(...).expanduser().resolve()` in `git_adapter.py`, twice, and in
   `_observe_source` of `ownership_cli.py`). This is the point that a test must hold: the exchange above is a link, and a
   path that was resolved before the check leads to a place that is in order.
3. The loop in `_analyze_git` goes. The tools of the plugin keep their own look, which holds the place for the whole call.
4. Tests: the reproduction above is refused for each of the six (`audit-isolation` answers `unknown`); the 15 layouts of
   8.2 give the same answers for `check-ownership`; the corpus gives the same output. Then the sentence of `SECURITY.md`
   names only the commands with object ids, and `COMPATIBILITY.md` gets a row: the ownership commands also refuse a clone
   with borrowed objects.

### 8.3 What was run, and what was not

Run on macOS arm64 (Git 2.54.0, Python 3.13) and in disposable Linux containers without network (Ubuntu 24.04, Git 2.43.0,
Python 3.12, accounts made for the test), with a home and a temporary directory of their own: the trials above; five test
modules (177 tests); the commands of the four records; the corpus twice; `validate_spec_kit.py check`.

Not checked: the tools `execute`, `status`, `verify` and `recover` by hand or through a host, and an exchange during
`recover`; `plan-git`, `prototype-git` and the commands with object ids against a second user; a second user on macOS; a real
runner; the third row of the corpus record; the complete suite.

## 9. Fourth judgement: the open page, the 3D code and the four offers (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `0d29d303`, which is
the branch of section 8 with the work on the page joined. That 3D code loads only when it is chosen is decided (decision 6 of
ADR 0033) and is not judged.

**Result.** The row "Open page of a stopped viewer" is **signed as closed**. The 3D code and the four offers hold as built. No
defect was found. Two limits stay and neither is counted under AXM-06 (a); [9.2](#92-the-limits-that-stay) has the reasons.

### 9.1 The table

| Point | Verdict | What was run | Reason |
|---|---|---|---|
| The open page of a stopped viewer | **closed**, low | Ran in Chrome without a window, with a new profile, on loopback, against a real `view serve --inbox-text` and then against another program on its port after the viewer was killed. The program answered as a viewer would, with a question of its own, without the answer key and, on a fresh page, with a key of the right length: the page showed none of it, said that it has ended and how to get a new one, and asked no more (0 requests in the next 20 s). The same for a second tab | Only an answer with the key that the page never sends is used. The first answer without it ends the page for good |
| The answer key on the server | **holds** | Ran 13 requests: the key is in a header only when the cookie and the view key are both valid, never in a body, not in the answer to the link beside the element, not with the cookie alone, the view key alone, a wrong key, the answer key sent as a view key, another `Origin`, or the 503 of a full viewer | The page keeps both keys in `sessionStorage`; the address has no code and the two elements are emptied (ran) |
| A 503 without the key | **holds** | Ran: a program that answers only 503 got 10 requests in 14 s; the page did not end, showed nothing of it, and had dropped the text of the question. When it then answered as a viewer the page ended after 2 requests | A full viewer answers 503 before it reads the request, so this one answer must not end the page. It is used for nothing |
| The late answers | **holds** | The Node tests of the page pass (in 488 tests of six modules); in Chrome no text came back after the end | The end of the page aborts what is open, and a caller with its own limit looks at the end before it uses an answer (read) |
| A viewer that starts again on the port | **holds** | Ran: stopped and started on the same port with a new question; the old page ended and showed neither the new row nor its old text | New keys at every start |
| Two tabs | **holds** | Ran: a second link in the same browser; both tabs got the next question; their keys differ; a third tab without a link asks nothing | The answer key is found by the view key, not by the cookie that the second link replaced |
| The 3D code only when chosen | **holds** | Ran in Chrome: a page where the map is not chosen loaded no file of it; with the map chosen and a real viewer the canvas is there; chosen on an ended page, no request for code left the page and nothing foreign ran. The browser test of the repository ran here with Chrome: a changed `braid-scene.js` or vendored module is refused | The page first asks for the file with its key, so only its own viewer can say yes, and then imports it under the hashes of the import map |
| The four offers | **hold as built** | The printed hook: in a container, a socket that belongs to another user, with the name of the viewer in the directory of the user, received nothing, and the same socket owned by the user received the payload. The lock of the working directory and the limit for core files in every handler: read, and their tests pass. The contract says that `/v1/logs` and `/v1/metrics` are planned and answer 404 | The hook reads the token before it looks at the socket, and sends it only after. Between the look and the connection a socket could still be exchanged by whoever an access list let in; that is inside the limit of 7.2, which was judged not security-relevant |

### 9.2 The limits that stay

| Limit | Under the rule | Reason |
|---|---|---|
| A reload, or an old link, after the viewer has stopped shows whatever has the port | **not a defect of a packaged file; not counted under AXM-06 (a)** | Ran: the reload showed the page of the other program. R1 fails for it, but no code of Agent Braid runs or is asked then: the browser asks an address that the product no longer has. Nothing of the viewer is disclosed, because the keys are worth nothing by then. No correction is known for a page on a port. `SECURITY.md` says it, and the ended page tells the user to take a new link |
| In a browser that does not know `integrity` in an import map, the moment between the answer with the key and the import | **not security-relevant** | Another user cannot bring it about: the viewer must stop, and his program must have the port, in the moment after the user chose the map and the viewer said yes. He can do neither. It is left to browsers older than Chrome 127, Firefox 138 and Safari 18. The contract says it and names the preload that would narrow it; an offer, not a condition |

What the other program still sees, as the row says: the cookie and the view key, in the requests that reach it before the page
has ended. Ran: it saw the view key and never the answer key. Both are worth nothing once the viewer has stopped.

### 9.3 What was run, and what was not

Run on macOS arm64 with Chrome without a window, a new profile in the temporary directory of the test and only loopback; with
Python 3.13 and Node 22; and in one disposable Linux container without network. Six test modules of the viewer pass (488
tests), the browser test of the 3D code among them.

Not checked: Firefox and Safari, a browser older than Chrome 127, a second user on macOS, a service worker that an earlier
program left on the port, a real host session, the built package and the complete suite.

## 10. Fifth judgement: one check for every command that takes a repository (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `6c5a74a2`.

**Result.** [D4](#d4-six-experimental-commands-answer-from-an-exchanged-checkout) is closed, and **the row of the ownership
commands is signed as closed.** The limit that stays for a relative path is not security-relevant and does not count.
**Row 6 is not signed:** registration still resolves the typed directory before its check, the same order that D4 was about
([D5](#d5-registration-resolves-the-typed-directory-before-its-check)). It is low and has a correction of one call.

### 10.1 The table

| Point | Verdict | What was run | Reason |
|---|---|---|---|
| The check in `_repo_root`, with the path as typed | **closed**, low | Ran in a container with two real accounts, the second one with a link to a private repository of the first, in a directory of mode 777 and in one with the sticky bit. Nine command forms (`analyze-git`, `plan-git`, `check-ownership` with a commit, a working tree and a shared tree, `report-recovery` with a commit and a working tree, `expand-ownership`, `audit-isolation`) against five paths: the link, in both directories; a link of the first account that leads to it; a path with `..` through it; and, as the control, the private repository by its own path. Through the link every form is refused, `audit-isolation` says `unknown` and `report-recovery` says `unknown` for the unit; by its own path every form answers. Eight test modules pass (280 tests, 2 skipped) | The way is looked at before a link on it is followed, and Git is asked in the path of the request |
| `prototype-git` through `cli.py` | **closed** | Its gate (`_refuse_unsafe_git`) with the link: refused with the reason of the place; with the own path: accepted | It asks with the typed path before the prototype resolves it |
| `plan-git` | **closed; it was never the leak** | Ran on macOS: with names it gives no evidence at all ("producer replay evidence did not verify"), also before this change; with full ids it answers in a closed place and is refused where the directory above has mode 777 | Section 8 named it from the code. It asks now anyway |
| The four callers with `ask_place=False` | **each is right** | `verify-git` verified the same evidence in a closed and in an open place (ran); the test that names the four passes and fails for a fifth (read: it reads the source of the package) | `git_runtime._prepare` and `git_replay.verify` have only full object ids, so an exchange can stop them and bring nothing in. `_analyze_work` has asked for each checkout and holds it for the call. The current directory of `audit-isolation` is only compared with Git's own list |
| A relative path that starts at `PWD` | **holds** | Ran with the real link: `.` with `PWD` through the link is refused; so is `../secret` from there, and a `PWD` that lies its way to the right directory through the link. Without `PWD` in a directory whose parent has mode 777 it is refused too: the system's own chain of parents is always asked (macOS) | |
| A relative path where `PWD` does not say the way | **not security-relevant; does not count** | Ran: after `cd -P`, without `PWD`, and with a `PWD` that names another directory, `.` is answered | [10.2](#102-the-limit-of-a-relative-path) |
| Ordinary users | **none refused without need** | Ran on macOS, five commands each: an absolute path; `.` with and without `PWD`; `..` from a subdirectory; a subdirectory; a link of the user, absolute and entered; `/tmp`, which is a link of the system, in the path and in `PWD`; a path with `~`. All answered | A link of the user or of root on the way is no reason |
| The hook check, `plugin setup`, the two installers | **nothing to correct** | `plugin setup --source-root` with the link: refused, "Use a canonical path" (ran). Read: the hook check takes only a canonical directory below a registered root; the fallback installer refuses a root that is not canonical; `install.sh` reads no repository | |
| Registration, and the root of `tooling serve` | **not closed**, low | Ran with the real link | [D5](#d5-registration-resolves-the-typed-directory-before-its-check) |
| The four SPEC-057 records | **true** | Hashes against the tree; four of their commands give 101, 102, 81 and 20 tests | |
| The sentences of `SECURITY.md`, `COMPATIBILITY.md`, `PLUGIN_PRIVACY.md` | **true** | The list of commands that ask, the sentence about a relative path, the commands with full ids that do not ask, the new row, and that `PWD` is read: each was run or found in the code | |

### 10.2 The limit of a relative path

The shell enters a directory through a link of another user. The command gets `.`, and nothing tells it the way: `PWD` is
missing, was made without links (`cd -P`), or the link is gone. It then reads the repository in which it stands.

**Not security-relevant, and no defect that counts under AXM-06 (a).**

1. The command reads no path that another user can change. The system's own chain of parents of the current directory is
   asked every time (ran), and that is the only way to the directory that exists once the process is in it.
2. What the other user did happened before the command started: the shell followed his link. From then on `ls`, `git status`
   and a model session that is started there read the same repository. Agent Braid adds nothing to that, and takes nothing
   away from what the user can see: after `cd -P` the shell itself shows the real path.
3. Where the shell does keep the way, the command uses it, which is more than those programs do.

**The three corrections that were offered.** To refuse every relative path would refuse `--repository .`, which is the default of
`audit-isolation` and of registration, for every user: a refusal without need. To ask only the system's own chain would give up
the case that is refused today. To accept it as what every program does with `.` is the right one, and it is what the code and
`SECURITY.md` do. Nothing to change.

### D5: registration resolves the typed directory before its check

Low. `plan_registration` in `plugin_registry.py` makes `Path(directory).expanduser().resolve()` and then looks at the place
of what it found. That is the order of D4: the link of another user is gone before anybody looks at the way. R1 fails, as for
D4. `ToolingConfig` in `tooling_mcp.py` does the same with the `--source-root` of `agent-braid tooling serve` (read; not run).

**Reproduction** (ran, Linux container without network, two real accounts): a directory `/srv/open` of mode 777; the second
account runs `ln -s <private repository of the first> /srv/open/proj`. For the first account,
`plan_registration(<home>, Path("/srv/open/proj"))` returns a plan whose `sourceRoot` is the private repository. The same for
`.` from that directory with `PWD=/srv/open/proj`, where `check-ownership` is refused. The command `plugin register` itself
could not be run there: it refuses that platform before it reads anything.

**What limits it.** `plugin register` prints the repository that it found and asks once, so a user who reads the line sees
another path than the one that was typed. With `--yes` nothing is asked. Once registered, the tools answer about that
repository in the sessions of the user.

**Proposal.** In `plan_registration`, before `_checkout`: `_, _, real = git_place.given(Path(directory))`, with the refusal as
a `RegistryError` that carries `place_remedy`, and go on with `real`. In `ToolingConfig.__post_init__`, the same call for
the source root and each worktree root, or the rule of the fallback installer: refuse a root that is not canonical. Tests: the
reproduction is refused for an absolute path and for `.` with `PWD` through the link; a link of the user is accepted;
`plugin register` in an ordinary clone answers as before.

### 10.3 What was run, and what was not

Run in disposable Linux containers without network (Ubuntu 24.04, Git 2.43.0, Python 3.12, two accounts made for the test) and
on macOS arm64 (Git 2.54.0, Python 3.13), with a home and a temporary directory of their own.

Not checked:

- In a directory with the sticky bit Linux itself refuses to follow the link of another user, so the refusals there are also
  the system's. The directory of mode 777 is where the check alone decides.
- `plugin register` as a command against a second user, and `tooling serve`; D5 was run through the function.
- A second user on macOS; the tools of the plugin by hand; the complete suite.
- `scripts/validate_spec_kit.py check` does not pass in this clone: it says that the repository has unreachable objects. They
  are what the joining of two branches left here in the fourth judgement, and this review may not remove them. It passed on
  `1b6195db`, before that.

## 11. Sixth judgement: every place that resolves a path (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `f4b03dbe`.

**Result.** [D5](#d5-registration-resolves-the-typed-directory-before-its-check) is closed, and **row 6 is signed as closed.**
No place of the same order was found that brings anything of another repository into an answer. Four places that the author
left as they are do resolve first; each was tried and each is judged below, and none is security-relevant. Nobody was refused
without need in what was tried.

### 11.1 The corrected places

Ran in a container without network, with two real accounts. The second one made links in a directory of mode 777: to a
private repository of the first, to a private directory, to a result directory and to a linked worktree.

| Place | Through his link, absolute | `.` with `PWD` through his link | The own path | A link of the user |
|---|---|---|---|---|
| `plan_registration` | refused | refused | answered | answered |
| `plugin register` without `--repository` (only its check of the platform replaced) | n/a | refused | answered in a clone | answered |
| `plugin setup --source-root` | refused | refused | answered | answered for `.` |
| `plugin discover`, `--current` and `--search-root` | nothing offered | nothing offered | offered | offered for `.` |
| The fallback installer | refused | refused | answered | answered for `.` |
| `ToolingConfig`: source, worktree and result root | each refused | refused | answered | answered |
| A path in a request of `analyze-work`, `analyze`, `prepare` | refused | refused | held and read | held and read |

Before the correction the first, the second and the sixth of these gave the private repository
([D5](#d5-registration-resolves-the-typed-directory-before-its-check), ran then).

**Why `reached` and not `given`: right.** `given` also refuses a place that is open now. Ran: with the directory above a
registered checkout opened to everybody afterwards, `ToolingConfig` is still made, `place` refuses the checkout, and a new
registration of it is refused. So the server of a workspace that was registered starts, its tools refuse on each call, and a
run that was started can be seen and finished, which is what section 8 signed. `reached` looks only when the typed way differs
from the path without links, and that is the whole of the order that D5 was about: where the two are equal there is no link,
and who can change the place is the question of `place`, which every caller that reads asks.

### 11.2 The places that the table of the author leaves as they are

| Place | What was run | Verdict |
|---|---|---|
| The grant store | Below his link to a private directory of the first account, `ToolingConfig` took `<that directory>/grants`. His link as the store itself is refused | **Not security-relevant.** The store must belong to this user with mode 700, so a link can only choose another private directory of the same user. A lock file and grant records appear there. A grant holds the digest of one plan and its run directory, so no authority moves, and nothing is read out |
| The directory above a new result | `_destination` below the same link gave `<that directory>/run1` | **Not security-relevant.** The new directory must not exist and is made for this user alone. A link chooses where; the typed path was in a directory that the other user can change in any case |
| The older endpoint `python -m agent_braid.mcp_runtime` | `RuntimeTools` with his link as the source root took the private repository | **Not security-relevant.** Its requests hold full object ids, and the repository of a request must be the configured root, so nothing of that repository can be named in an answer. Read: its `analyze` and `prepare` also ask for the place of that root |
| `view serve --watch` | The watcher took the result directory behind his link | **Not security-relevant, and not of this order:** no question about the place exists there that could come too late. What the other user can put behind a link he can put into the directory that was typed |
| Records and journals that a user names one by one | Read only | **Not security-relevant.** No Git is asked and no repository is read; the user gets what any program that opens the file shows |
| The rows "in order" | Ran: discovery does not follow a link below a search root, and `plugin setup` refuses a path with a link. The others read | **Agree** |

**A place that the table does not have:** none was found. Looked for beside its search: discovery below a search root, the
worktrees that registration adds from Git's own list, the working trees inside a request, the roots of `tooling serve` that are
only compared, and the files that the ownership commands read by name (`--settings`, `--agents-json`, `--script`), which are
not repositories.

**Seen on the way, not of this order and not in row 6:** nothing asks who can change the directory above the destination
that a user gives to the experimental commands of a run. The run directory is made for the user alone, but its name is in a
directory that the user chose. Read, not run; it needs a look of its own if those commands are to be covered.

### 11.3 Nobody refused without need

- A link of the user, absolute and entered with `PWD`: answered everywhere but in `plugin setup` and the fallback installer
  with an absolute path, which want a path without links as they did before.
- `/tmp` on macOS, which is a link of the system, in the path and in `PWD`: `ToolingConfig`, a path in a request, `plugin setup`,
  `plugin discover` and the installer with `.` answer. Registration says there that the repository is in a temporary directory,
  as it does for its own path.
- `.` without `PWD` in an ordinary clone: answered.
- A place that is opened after its registration: the server still starts (above).

One change that a user can meet, as the author says: `tooling serve` with a link that another user can change refuses to
start, where it started before. That is the correction.

### 11.4 What was run, and what was not

Run in a disposable Linux container without network (Ubuntu 24.04, Git 2.43.0, Python 3.12, two accounts made for the test) and
on macOS arm64 (Python 3.13), with a home and a temporary directory of their own; `tests.test_private_place`,
`tests.test_plugin_register`, `tests.test_tooling_mcp_service_layer` and `tests.test_git_place`.

Not checked: the commands `plugin register` and `tooling serve` as a host starts them; a second user on macOS; the race in
which a link in a request is exchanged between the check and the reading, which the author also did not run; the rows "in
order" beyond the two above; the complete suite.

## 12. Seventh judgement: the places that write (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `f7843fe1`, and for
the severity the source of the published `0.1.0-alpha.10`, `10c36e9f`. The point comes from [11.2](#112-the-places-that-the-table-of-the-author-leaves-as-they-are),
which left it open; a trial with two accounts then showed it to be a defect.

### 12.1 The severity in `0.1.0-alpha.10`: nothing is high or critical

**W1 is medium. W2 is medium. W3 to W8 are low or not security-relevant. None is high.** The severity was not lowered because
a command is experimental or because a withdrawal costs something.

Reproduced on the code of `10c36e9f`, in a container without network with two real accounts. The second one could not read
the repository of the first.

| | What was run on `10c36e9f` | Result |
|---|---|---|
| W2 | His link, at the name of the output in a directory of mode 777, to a file of the first account elsewhere; then `analyze-git --provenance-output` and `plan-git --evidence-output` | Both end with 0, and the file elsewhere is replaced by 1,120 and 3,081 bytes of JSON. No race. In a directory of root with the sticky bit Linux refuses to follow his link. `propose-exchange` has the same line and was read, not run |
| W1 | `prepare-git-run` and `execute-git-run` with the run directory in a directory of mode 777; he moves it away once and puts a directory of his own there | 20 attempts with the mask 022: he exchanged it 20 times and **read the private source in 1**; 7 runs completed. With the mask 077: 0 of 6. In a directory of root with the sticky bit he could not move it (0 of 6). In a directory with the sticky bit that is his: exchanged 10 of 10, nothing read here (the author saw 3 of 20) |

**W1, medium.**

- *Who.* Another account of the same computer, not root, that runs a program at the moment of the run.
- *What the user must have done.* Given a run directory below a directory that this account can change: mode 777 or a shared
  group without the sticky bit, or a directory that is his. Not `/tmp`: there he cannot move the entry (ran). The published
  tutorial makes its directory with `mktemp -d`, which is private.
- *The mask.* It needs the default 022. With 077 he got nothing.
- *The plugin.* No tool or skill leads there. The tools `prepare` and `execute` take a run directory only directly in the
  result root, which setup puts below the data directory of the plugin and which must be private to the user (read, in
  `10c36e9f` too). The packaged workflow makes its scratch with `mktemp -d` below `/tmp`. So it needs a command written by
  hand, with the digest of the prepared run copied into it.
- *What he gains.* The content of the commits of that run, in 1 to 3 of 20 attempts; or a file named `state.json` of the user
  elsewhere is replaced.

**W2, medium.**

- *Who.* The same account, and no race: he needs no program at the moment.
- *What the user must have done.* Given the output of `analyze-git`, which is a covered command and needs
  `--provenance-output`, or of `plan-git` or `propose-exchange`, at a name that he foresaw, in a directory that he can change.
  **On macOS that includes `/tmp` and every directory with the sticky bit,** because macOS, unlike Linux, follows the link of
  another user there. That is from how the system is documented; no second account on macOS was used.
- *The plugin.* No tool, skill or hook gives such an output path (searched in the packaged files of `10c36e9f`). The
  documents use a private directory.
- *What he gains.* One file that the user can write is cut off and filled with JSON that he does not choose. Nothing is
  disclosed, and no program of his runs: he cannot put a line of his own into it.

**Why not high.** Both need another local account, an act of the user that the documents do not suggest, and give no
execution. W1 also needs a race and the default mask. W2 destroys the content of one file per run and discloses nothing.

**What would change that.** A tool, skill or hook of the published plugin that writes an output or a run at a name that can
be foreseen in a shared directory, without the user choosing it: then W2 is high. Content in the replaced file that the other
account can choose, so that a shell file or a key file becomes valid: high. W1 without a race, or with the default result
root of setup: high. None of the three was found.

### 12.2 The correction: it holds

Ran on `f7843fe1` with the same two accounts.

| Case | Result |
|---|---|
| The four of the author: mode 777; sticky of root; sticky that is his; behind his link | Refused before anything is made, but for the sticky directory of root, where 4 of 4 runs completed and he could exchange nothing |
| An output: mode 777; behind his link to a private directory; with `..` through it; relative with `PWD` there; entered through his link | Each refused, and nothing was made behind the link |
| A directory that a group with him may write; one with a POSIX access list for him; a sticky directory that is his | Each refused |
| In the sticky directory of root: a file of his at the name | Refused; his file is as it was |
| The same: a second name that he made for a file of the user that he may write | Refused, "has a second name"; the file is as it was |
| The grant store: mode 777; behind his link | `grant-policy-run` refused. Directly in `/tmp` and below the home: answered |
| The installer | Its tests pass (`InstallationTests`); not run by hand |
| An exchange after the check | Where the check accepts, nobody but the user and root can exchange an entry. What stays is said: a directory that the user opens while a run is under way |

**Nobody refused without need,** on Linux and on macOS: below the home; the same output again, over the earlier one; `/tmp`
itself, also by the link of the system on macOS, and the new file has mode 600; a new private directory below `/tmp`; the
user's own link to a directory; a relative path without `PWD`; `/dev/null`; a run and a grant store directly in `/tmp`.
`verify-git-run` answered `verified-completed` after the directory above its run got mode 777, and a new `prepare-git-run`
there was refused. `recover`, `status` and the policy commands for a started run: the author's tests, which pass; not run by
hand.

### 12.3 The two choices

**`/tmp` itself as the parent: right.** In a directory with the sticky bit of root or of the user only the owner of an entry
can exchange it (ran: 0 of 6 before the correction, 0 of 4 after). What another account can still do there is be first at the
name, and each kind was tried: his link, his file and a second name of a file of the user are all refused.

**A link at the name of the output: refused too widely.** `/dev/stdout` is a link on Linux and on macOS, so it is refused on
both (ran), and it was answered before. **It should go on working:** `analyze-git` is a covered command, `--provenance-output` is
required, and `/dev/stdout` is how a user sends that file down a pipe. The user's own link at the name is refused for the
same reason and without need. Proposal, in `_write_output` of `cli.py`: when the name is a link, follow it if `private_place.way`
accepts its directory **without** the excuse of the sticky bit, because there no other account can have put the link; keep
the refusal in a directory with the sticky bit. The look at the owner and at a second name stays, on the file that is opened.
Tests: `/dev/stdout` and a link of the user are written; a link in `/tmp` is refused.

### 12.4 W3 to W8

| | Confirmed | Security-relevant | Reason and the smallest correction |
|---|---|---|---|
| W3, the grant store | corrected (ran) | low | Agree |
| W4, the installer | corrected (tests) | low | Agree; not run by hand |
| W5, `analyze-trace` | corrected (read) | low | Agree |
| **W6**, `check-ownership --output` | **yes, ran** | **yes, low. Open, and it counts under AXM-06 (a)** | In a directory of mode 777 the receipt is made with mode 600, and he then put a file of his own at its name; behind his link the receipt was made in a private directory of the user. His link at the name is refused already. A receipt is evidence that the user or a session reads back by its path, so a forged one matters. **Correction:** `git_place.new_entry(path)` as the first line of `_write_new`, with the refusal as `ERR-MALFORMED-INPUT` and a rule such as `output-parent-open`; then the four SPEC-057 records again |
| **W7**, `TMPDIR` in a directory that others can write | the exchange yes: 18 temporary directories in 6 rounds; nothing read | **no** | It needs the user to set `TMPDIR` to such a directory, which no system gives; R1 holds as for a value of the user's own option. `SECURITY.md` says it. If the tech lead wants no sentence: one call of `git_place.new_entry` for a name in `tempfile.gettempdir()` where a command or a server starts, and a refusal |
| **W8**, exports below a directory that he can change | **no** | **no** | Ran for `view export`: a private directory of the user below the open one is accepted, and after he exchanged it, for a link to another private directory or for a directory of his own, the export is refused. The files are new, for the user alone and never over another. Nothing is read, lost or replaced. The other exports of the row were read |

### 12.5 The table of every place that writes

No module of `agent_braid` was found that writes and is missing. A second search, with more calls than the author's (`fdopen`,
`replace`, `copy`), named twelve modules more; each was read, and all twelve only read. Two places are outside that table
because they are not Python modules, and both are in order: `install.sh`, which works in a directory made with `mktemp -d`
below the user's cache directory, and the packaged workflow, whose scratch is made with `mktemp -d` below `/tmp`.

### 12.6 What was run, and what was not

Run in disposable Linux containers without network (Ubuntu 24.04, Git 2.43.0, Python 3.12, two accounts made for the test) and
on macOS arm64 as one user; `tests.test_private_place` and three more modules.

Not checked: a second account on macOS, so that macOS follows another account's link in `/tmp` is not shown here; the
installer and `propose-exchange` by hand; `recover` and the policy commands for a started run by hand; W1 with more than 20
attempts; the complete suite.

## 13. Eighth judgement: a link at an output, W6, the join and the rows that were left (2026-12-30)

Reviewer: Claude Fable 5.2 again, **a model review and not a human one**, who wrote none of it. Code read: `38384bb2`.

**Result.** `git_place.output` holds, `/dev/stdout` works again and nothing that `0.1.0-alpha.10` answered for one user alone is
refused. **W6 is closed.** The four records are true for this tree. The nine rows that the other judge left are signed. **Beside
the three lows that another track corrects, no row of the triage is open, confirmed and security-relevant in a file that ships.**
One sentence of the inventory is out of date after the join.

### 13.1 A link at the name of an output

Ran in a container without network with two real accounts (`analyze-git --provenance-output`), and on macOS as one user.

| Case | Result |
|---|---|
| A link of the user to a name in a directory that the other can change | refused; nothing made there |
| A link of the user to his link to a private file, in a directory of mode 777 and in `/tmp` | refused; the private file is as it was |
| A chain of three links of the user | written at the end |
| A loop of links | refused, with the error of the system |
| `..` behind a link of the user | written; behind his link: refused |
| His link at the name in the sticky directory of root | refused |
| A link that appears after the look (the same user stood in, because no other account can write where the look accepts) | refused at the opening, which follows no link |
| A named pipe of the user with a reader | written, as in `0.1.0-alpha.10`. One of his in `/tmp`, with or without a reader: refused in 0.4 s, and he received nothing |
| `/dev/stdout`, `/dev/stderr`, `/dev/fd/1`, `/proc/self/fd/1`, and `/dev/stdout` sent to a file | written, on Linux and on macOS; a number that is not open is an error |
| `/dev/stdout` when the standard output is a file that the other account owns and the caller gave | written there. **No defect:** who gives a descriptor to the command is the program that started it for the user, as with `>` in a shell, and the report goes to the same place |
| `~/x` that reaches the program as it is, typed in a directory where he made a link named `~` | refused: it is looked at where it is written. In a home it fails as in `0.1.0-alpha.10`, because no directory has that name |

**Nobody refused without need,** against what `0.1.0-alpha.10` answered: below the home and again over the same file; `/tmp`;
the user's own link at the name and a chain of two; the user's link to his own file in `/tmp`; `/dev/null`; a named pipe; a
relative path. Each was answered on macOS and on Linux.

### 13.2 W6

Ran with the two accounts. `check-ownership --output` is refused with `output-parent-open` in a directory of mode 777, behind
his link (nothing is made in the private directory) and for a relative path with `PWD` there. It is answered in the sticky
directory of root with mode 600, below the home, in `/tmp`, through the user's own link to a directory and for a relative path;
a second receipt at the same name and one inside the repository are refused as before. **Closed.**

**The four SPEC-057 records and `assurance.json`: true for this tree.** Every input hash matches, each record's hash is in
`assurance.json`, and the seven commands give the numbers of the last notes: 101 and 52, 102, 81, and 20, 43 and 45 with one
skipped.

### 13.3 The join

`git_place.py`, `plugin_registry.py`, `COMPATIBILITY.md`, `SECURITY.md` and the triage have no mark of a conflict, and the
sentences about a link at an output agree with the code. `tests.test_private_place`, `tests.test_git_place` and
`tests.test_plugin_register` pass (141 tests, 1 skipped).

**The inventory of the places that write:** the author's search, run on this tree, gives 45 modules that are reached and 20
that are not, as the text says, and no module that writes is missing from the table. **One sentence is out of date:** the
text says twice that `build_support.py` leaves out eight modules. After the join it leaves out eleven
(`m4_real_workload`, `m4_real_workload_trials` and `tooling_measurements` came). None of the three writes by that search, so
no row changes.

### 13.4 The nine rows that the other judge left

| Row | Verdict | What was run or read |
|---|---|---|
| `plugin_registry.py`; `rev-parse` in `forecast_experiment.py` | **agree: nothing starts** | Ran: a repository whose configuration names a program for the monitor, the hooks directory with four hooks, a hook of the configuration, three filters, an external diff, a pager, an editor, aliases for `rev-parse` and `worktree`, and seven more. Plain `git status` started it. The nine functions of registration that ask Git (top level, checkout, worktrees, Git directory, the confirmed place, `plan_registration`, `plan_setup`, `discover`, the version) started nothing. `forecast_experiment.py` was read: one `rev-parse HEAD` |
| `git_adapter.py`, `git_textual_merge.py`, `git_replay.py`, `git_runtime.py`, `runtime_policy.py`, `runtime_scheduler.py`, `plugin_hook_check.py`, `git_analysis_env.py`, `git_counterexamples.py` | **agree: nothing new** | Ran in the same repository: `analyze-git` with a textual merge, `plan-git`, `verify-git`, `verify-plan`, `prepare-git-run`, `execute-git-run`, `verify-git-run`, and `prepare-policy-run`, `verify-policy-plan` and `execute-policy-run` in both modes. All ended with 0 and nothing started. The hook check and `git_counterexamples.py`: not run here |
| `system_one_verified_consumers.py`, `tooling_fixtures.py`, `utility_fixtures.py`, `forecast_lab.py` | **agree** | Read: each works in a repository that it makes, with the hooks directory set to the null device; the first fetches after `git_refusal` |
| Programs other than Git, thirteen modules | **agree** | Read every start of a program in them, 22 places: a host, `ps`, `sandbox-exec`, `launchctl`, `mdfind`, Python, a fixed shell text, or a command that the caller gives. The one that goes through a shell (`_run_hook` in `lightning_levers.py`) takes its text from a constant of the module. None reads the name of a program from the configuration of a repository |
| `harness_hooks.py`, `HookSet` | **agree** | Read: `run_events` compares the data with the bytes and then parses the bytes again |
| `harness_refinement.py`, `SelectionPolicy` | **agree** | Read: `run_round`, `parse_plan`, `run_search` and `compare_arms` each call `parse_policy` on the bytes first |
| `harness_search.py`, four records | **agree** | Read: `run_search` parses the plan again; no public function takes a result or a comparison from a caller; a shared base is compared with the manifest |
| `harness_admission.py`, `Reservation` and `OperatorScope` | **agree** | Read: a reservation is bytes only and is parsed at each use; the hash of a scope is made from its fields |
| `system_one_advisors.py`, `StageRequest` | **agree** | Read: `advise_stage`, `validate_stage_request` and `validate_stage_packet` take bytes, and the three callers in other modules give bytes |

The row "`git_adapter.py` under the user's configuration" for the two ownership commands, which the other judge signed as not
security-relevant for the search path, is also corrected since design O: the commands take the environment of an analysis, and
a `git` planted first on a relative `PATH` did not start ([section 1](#1-the-table)).

### 13.5 The state

Open, confirmed and security-relevant in a file that ships, by the rows of the triage and of this judgement:

- **the three lows that another track corrects:** the records of `harness_evaluation.py`, `RefinementDecision` in
  `harness_refinement.py`, and `DecisionRequest` in `system_one.py`;
- **no other one.**

What this judgement opened is closed: D1, D2, D3, D4, D5 and W6, each by a later section. W1 to W5 are corrected. Judged not
security-relevant, with a reason each, and left as they are: W7 and W8; the limit of a relative path whose way `PWD` does not
keep; the four limits of the viewer of section 7.2; a reload after the viewer has stopped; the gap of the 3D code in older
browsers; the three limits of `SECURITY.md` of section 3.2. The hooks that `0.1.0-alpha.10` printed are no defect of a packaged
file of this version. The search-path rows and `Secrets` in `lightning_hosts.py` were judged by the other reviewer, not here.

Not in this state, because they are not rows of the triage: the unsigned release, the pinned files, and rows 7 to 13 of the
review of the pilot build.

### 13.6 What was run, and what was not

Run in a disposable Linux container without network (Ubuntu 24.04, Git 2.43.0, Python 3.12, two accounts made for the test) and
on macOS arm64 as one user (Git 2.54.0, Python 3.13).

Not checked: a second account on macOS; a kernel without the protection of links, files and pipes in a directory with the
sticky bit, where the refusals of 13.1 would rest on the code alone; the hook check and the lab modules of 13.4 by a run;
`prototype-git`, `analyze-trace` and `propose-exchange` by hand; the complete suite.
