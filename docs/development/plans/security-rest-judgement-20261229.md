<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Judgement of the triage of the findings outside the pinned set (2026-12-29)

Reviewer: Claude Fable 5.2. **This is a model review, not a human one.** The reviewer wrote neither the
[triage](security-rest-20261229.md) nor its corrections. Code read: `f32f1a40`, which has the corrections of the triage.

It decides nothing for the owner and changes no code. The column "Independent reviewer" of the triage is filled from this file.
Trials ran in a copy and with scripts that are not in the repository; [section 7](#7-what-was-run-and-what-was-not) lists them.

## Result

- **Corrections.** 15, 16, 35, 37, 48, 55, 60 and `audit-isolation` hold against the small attacks that were tried. 28, 31, 40 and 61
  are corrected as far as the triage says, and what is left of them is not security-relevant.
- **"Not security-relevant", confirmed:** 14, 18, 20, 39, I3, and the first half of I4. For 18 and 20 the reason is another one than
  the triage gives.
- **"Not security-relevant", refuted:** 38 (a correction exists on macOS), and the second half of I4: the hooks that `view env`
  prints send the whole input of a tool call and the ingest token to whatever listens on the port, without the checks of I1.
- **Open rows.** All of them are security-relevant defects inside the declared boundary for **another user of the computer**,
  and each has a complete correction for that user. For a hostile process of **the same user** the rests of 6 and 36 are outside
  the boundary that `SECURITY.md` declares, once the correction for another user is in and the limit is published.
- **Two statements of the triage are wrong.** "To close it, `ownership_cli.py` has to take the environment of an analysis" is not
  enough: with that environment the `clean` filter still started (run). And `ownership_cli.py` can be edited: what binds its
  bytes is the Spec Kit check of four evidence records of SPEC-057, which earlier pull requests refreshed for other files.
- **Severity.** What `check-ownership` and `report-recovery` still start is the same effect under the same condition as findings
  1 and 21, which the review of alpha.10 set to medium. Until it is corrected it counts as medium for decision 10.
- **Designs.** Three: the ownership commands run as an analysis (O); a place whose way another user can change is refused, with
  one helper that also reads an access list (P); everything that Agent Braid itself sends to the viewer goes through a socket in
  the private runtime directory (V).
- **Only the owner.** Nothing, if the designs are built. Two points go to the owner only if the tech lead does not follow this
  judgement; they are in [section 6](#6-what-only-the-owner-can-decide).

## 1. What the texts say, and the rule used here

[AXM-06](alpha-exit-matrix-20261222.md#axm-06-security):

> (a) 0 open confirmed security-relevant defects in any file packaged in the plugin or the Python distribution, with no
> exception for laboratory code that ships. [...] If a finding is judged not security-relevant, the triage table says so with
> the reason and the reviewer.
>
> (d) 1 whole-product review record against the threat model of `SECURITY.md:24-38` at the candidate commit [...]
>
> **Who can satisfy it.** An agent for (a) to (d). The founder for (e).

`SECURITY.md`, "Current status":

> [...] owned POSIX filesystem and Git are trusted, and hostile same-UID interference is outside the stated boundary.

The owner's limit, in the [delegation](beta-owner-delegation-20261224.md):

> rebajar o eximir un umbral, una fila o una regla de la matriz adoptada [...]; lo que esos textos dejan abierto lo fijas antes
> de los datos y solo puedes endurecerlo.

And the order when something seems to need the owner: "hazlo con un agente y etiquétalo como trabajo de modelo; reduce lo que el
producto afirma; o deja la tarea abierta con lo que falta y sigue."

**Reading.**

1. The row itself gives the judgement "not security-relevant" to a reviewer, and names an agent as the one who can satisfy (a).
   So such a judgement is the rule of the row at work. It lowers nothing, as long as it has a reason that the texts carry.
2. The boundary of `SECURITY.md` is not an open term. It was written long before these findings, and (d) names that file as the
   model for the review. To apply it as written is to read it. What is open is how far the sentence reaches, and there only the
   harder reading is allowed.
3. Part (a) has no floor of severity, and a sentence in a document does not close a defect: I1, I7 and the ownership commands
   are all documented and all stay open in the triage. This judgement keeps that.

**The rule used for every row.** A finding is outside the boundary by the sentence above only when all four hold:

| | Condition |
|---|---|
| R1 | Every way to it needs a hostile process of the same user, or root. One way for another user, a container, hostile content that the user did not make, or an accident keeps it inside |
| R2 | No requirement names that process as what must be withstood |
| R3 | No requirement or public sentence promises the opposite for that case |
| R4 | The limit is said where the user reads the boundary |

**The other judgement.** The [judgement of the SPEC-065 triage](spec-065-judgement-20261229.md) says about PROC-ESC-1 and DRV-13 that
"only the owner could use that to call it 'no'". This judgement does not take that sentence as a general rule, for the reason of
point 2. Its two verdicts stay as they are under the rule above: R2 fails for both, because the process that escapes and the
program that is exchanged belong to the session that the containment of SPEC-065 exists to hold. So the two judgements differ
in one sentence and in no row. If the tech lead takes the other sentence as the rule, see [section 6](#6-what-only-the-owner-can-decide).

**Availability.** A loss of service counts as security-relevant here when a party that the user did not invite causes it and
something of the product's own work is lost. It does not count when the user registered the cause, the delay has a limit that
a test holds, and the answer says what happened.

## 2. Verdicts for the rows that the triage does not leave open

"Tried" is a run of this review; "read" is the code only.

| Id | Verdict | Reason and place |
|---|---|---|
| 14 | agree: not security-relevant | Read. `_summary` in `tooling_mcp.py` builds the sentence that the model reads from the operation, the status and counts; names stay in fields of `result`. The threat that `SECURITY.md` names is injection into the analysis, and the class is computed. That a model reads hostile names is true of every tool that returns names of a repository. Not tried: a name that changes a class |
| 15 | agree: corrected | Tried, nine frames: an integer of 5,000 digits, with a sign, inside a list and before the id; `1e999`, `-1E+999` and a float of 5,000 digits. Each was refused with its id. An id of 40 digits is not echoed, as the comment says |
| 16 | agree: corrected | Tried with an escape, the C1 control U+009B, a direction override, DEL, half of a surrogate pair, U+2028, a zero-width character and a tag character: all are written as codes, and the JSON reads back to the same value. Left on purpose: the repair command (`plugin_cli.py`, the last `print` of `run`) with the data directory as it is. Its name comes from the user's own option or variable, so R1 holds; not security-relevant |
| 18 | agree, for another reason | `scripts/build_native_plugin.py` is not a packaged file, and the archive is beside the plugin and not in it. So this is part (b) of the row and not (a). That 292 tracked files name a home directory is not a matter of this table; it belongs to the owner's rule about local paths and needs its own line in [what is missing](beta-remaining-20261229.md) |
| 20 | agree, for another reason | The triage says that somebody with write access makes the pipe. An archive can bring one too. It stays not security-relevant by the rule for availability: the user registered that checkout, the wait has a limit that a test holds, the call ends as `unknown` or refused, and plain Git waits there without a limit |
| 28 | agree: corrected for the question; the fetch is not security-relevant | Read. The fetch runs with `GIT_CONFIG_NOSYSTEM`, no user configuration and `GIT_NO_LAZY_FETCH` (`_sanitized_environment` in `git_replay.py`). `git upload-pack` starts a program only through `uploadpack.packObjectsHook`, and Git's documentation says that it takes that setting from no repository. Not run |
| 31 | agree | Read. The estimate is now above the measured use, so the error is on the side of a refusal. The memory of the process was not measured by anyone after the change |
| 35 | agree: corrected | Tried with six layouts: a linked worktree of a repository that is not registered, `.git` as a link to its `.git`, a `.git` file through a link inside the root, a `.git` file that names its `.git`, an own `.git` with `commondir`, and a worktree entry in a registered place whose `commondir` names it. No file of it was opened and no directory listed; every answer was `None` |
| 37 | agree | A test. `lstat` and the reading of a link on the way are still not seen, and `realpath` does both in the other repository. Nothing of it reaches an answer. The documents should say "opens no file and lists no directory", not "reads nothing" |
| 38 | **disagree: security-relevant, low** | The check says "must be private to its user" (`_private` in `plugin_registry.py`), and it refuses a mode that the user set by hand. With an access list the same state is accepted, so R1 fails: the party that reads is another user, and a list can come from a directory above without an act of the user. "Python has no function to read one" is true and not the end: on macOS the system library reads it, through `ctypes`. On Linux the mode is enough, because the group bits are the mask of the list. Correction: [design P](#42-p-a-place-that-another-user-can-change) |
| 39 | agree: not security-relevant | Only who controls the repository can put an older package on the branch. That is the finding of the unsigned release, which has its own row |
| 40 | agree | Tried: 1,738 cuts of the script, every byte of the first and last 400 and every 53rd between, with `main` replaced by a marker. Status 0 without `main` only for a cut in the first comments and, new here, for a cut after the word `trap` (bytes 252 and 253): then `trap` alone runs and prints nothing. Nothing is installed in either case |
| 48 | agree: corrected | Tried: only the earlier copy left gives the note; a link without a target in the place of the registry does not |
| 55 | agree: corrected | Tried: a name that is a tag and a branch is refused, also as `x~0` and `x^{commit}`; `refs/heads/x`, `refs/tags/x`, `heads/x` and `tags/x` are taken; a tag `HEAD` does not stop `HEAD`; a branch named like a full commit id does not take the place of the commit |
| 60 | agree: corrected | Tried, 19 forms. One form is seen that is none: `python -- -m agent_braid`. It makes `doctor` say `outdated` where nothing is wrong; no installer writes it |
| 61 | agree | Read: `cli.py` drops the relative entries of `PATH` before any command. A program that imports `forecast_lab` and has such an entry made it itself |
| I3 | agree: not security-relevant | It fails closed. A row is missing until the viewer starts again |
| I4 | **disagree in part** | First half, agree: the hooks go to the user's own viewer, which drops the text. Second half: "the case of I1" is wrong. The sender of the inbox looks at the lock twice. The hook that `view env` prints (`HOOK_SCRIPT` in `view_cli.py`) looks at nothing: with the viewer stopped, which is the usual state, it posts the whole input and output of every tool call, and the ingest token, to whatever has the port. No race is needed, and after a restart the viewer has another port while the merged hooks keep the old one. The documents say it; by point 3 that does not close it. Security-relevant, low: the user merged the hooks by hand, and the text warns. Correction: [design V](#43-v-one-private-socket-to-the-viewer) |
| `audit-isolation` | agree: corrected | The test module passes (30 tests), and the three commands of the audit read no file of the working tree |

## 3. The open rows: both sides, and the decision

### 3.1 The rests of 6 and 36

**For "a defect inside the boundary".** `SECURITY.md` lists races between check and use. The second check was built against a
process that exchanges an entry, and it still misses four cases. Decision 16 (b) says that `hook-check` answers only for a
registered workspace, and the pilot gate asks for a test that it reads nothing outside one.

**For "outside".** Three of the four cases need a process that can write on the way to the checkout or in its Git directory,
and the fourth needs the right to mount. A process of the same user can register any repository itself: the registry is a file of that user,
and `plugin register --yes` is a covered command. So against that process "registered" is no line at all, with or without a
race, and no requirement can ask for one (R2, R3). The answer of the analysis goes to the session of the user, not to the
process that exchanges.

**What decides.** R1. Today nothing looks at who may write on the way: `place` and `Held` in `git_place.py` read links and
times only. So a directory above the checkout that another user can write is accepted, and that user can do the exchange. That
user gains no answer, but names of a repository that the victim did not register reach the victim's model session. That is
inside the boundary, and low.

| Case of section 19 | Another user | The same user, or root |
|---|---|---|
| 1. A directory above is moved away and back, then a new entry | **defect**, closed by P | outside, R1 to R3 hold; R4 with the new line in `SECURITY.md` |
| 2. An exchange inside the Git directory | **defect** where the Git directory or one below it is writable by others (`core.sharedRepository`), closed by P | the same |
| 3. A mount | needs root | outside |
| 4. A Git directory put in place as a whole before the call, and it stays | **defect** by the same way as 1, closed by P | not a defect: nothing tells it from the user moving a repository, and to move or copy the other repository one must be able to read it |

**Decision.** Open and security-relevant until design P is in and `SECURITY.md` names the limit. After that the reviewer of
that pull request can sign both rows as: corrected for another user, outside the declared boundary for the same user. The four
tools without the second check (`execute`, `recover`, `status`, `verify`), registration and the command line get P as well,
because P is in `place`.

### 3.2 I1

**For "outside".** It was not reproduced in 83 attempts, and the token opens no route that reads.

**For "inside".** The window is real by the order of the code: `ViewServer.__init__` binds the port first and opens the owner
file after, so a kernel that closes descriptors in their order frees the port before the lock. Whoever takes the port in that
moment, of any user, gets the ingest token and an envelope with identifiers of the host, the branch and the tool. With the
token it can show false rows. R1 fails: the amendment itself says that "the holder that matters is a process of another user".

**Decision.** Security-relevant, low. Design V.

### 3.3 I2

**For "outside".** Nothing is disclosed, the host does not wait, and a port on the own computer cannot say who connects.

**For "inside".** Any other user can do it without a credential, and what is lost is the one thing that the inbox is for.
The rule for availability says yes.

**Decision.** Security-relevant, low, for the notices and the hook events. Design V takes them off the port. What is then
left is that another user who keeps opening connections can keep the page from loading. Nothing of the product's work is lost
by that, nothing is disclosed or changed, and the failure is a visible 503. The reviewer judges that rest **not
security-relevant**, and says so here in advance so that the pull request of V can be measured against it. No complete
correction for a page on a loopback port is known; see [section 6](#6-what-only-the-owner-can-decide).

### 3.4 I7

**For "outside".** It needs the source switch, which is off, a container that shares the runtime directory, a process of
another user in it, and a second process on the host that passes the port on. A process in the container that can read the
runtime directory has the owner token and needs no relay; that one is the same user.

**For "inside".** The listener that needs the relay is of another user, so R1 fails. A question text is the most private thing
that this path carries, and decision 18 allows it only in memory and only on the user's switch.

**Decision.** Security-relevant, low. Design V. The namespace line that the triage proposes is not needed with V.

### 3.5 `check-ownership` and `report-recovery`

**For "outside".** A person runs them by hand on the person's own repository, and Git starts the same filter for `git status`.
The privacy document says so.

**For "inside".** `SECURITY.md` says in the same sentence as the boundary that "arbitrary repository-code execution" is
excluded. A `.git/config` that somebody else wrote is the threat that the review of alpha.10 took for findings 1, 2, 21 and
24, and it lowered them to medium, not below, for the reason that holds here too: no clone brings such a file. The commands
need no registration, and the recipe of SPEC-057 lets an orchestrating session run them. R1 fails: the content is hostile, not a
process of the user.

**Decision.** Security-relevant. **Medium by parity with 1 and 21**, not low: the one difference, that no tool or skill of the
plugin reaches the commands, is not in the scale of that review. Design O.

Tried here, Git 2.54.0: with a `clean` filter in the configuration of the repository and a changed file, `_observe_once` of
`ownership_cli.py` started the filter. It started it again when it was given `analysis_environment()` and nothing else. So the
environment alone does not close it; the analysis tools close it by refusing such a working tree (`git_adapter.py`, the loop
over `filter` and `hook` settings before a working tree is read).

## 4. Designs

Each names who creates and removes what, what an older version sees, the tests and the files. None is built here.

### 4.1 O: the ownership commands run as an analysis

**What binds `ownership_cli.py`.** Not SPEC-065 and no approval. Four evidence records of SPEC-057 (`t014-t016`,
`t017-t019-t042`, `t020-t021`, `t025-t040`) hold its SHA-256 as an input, and the record of that feature has
`evidence_snapshot` in mode `current`. `validate_portable_record` in `scripts/validate_spec_kit.py` then compares every input with
the working tree. Tried in a copy: one byte more gives `Stale evidence input: agent_braid/ownership_cli.py`; without it the
record is accepted. The feature is a draft with `human_review` pending. `f4b09087` (#2074) changed an input of two of these
records and refreshed them and `assurance.json` in the same commit. So an edit is possible in the same way: run the commands
that each record names, write the new hash of the input and what the run gave, and put the new hash of each record in
`assurance.json`. Whether a snapshot of the authorities is also needed was not tried.

| Step | Where |
|---|---|
| 1. The runner gives the ownership commands the environment of an analysis: no user or system configuration, the overrides for the monitor and the hook files, no fetch, absolute `PATH`. `_OWNERSHIP_OPTIONS` goes | `_git_result` in `git_adapter.py` |
| 2. The refusal of a working tree whose configuration has a `clean` or `process` filter or defines a hook becomes one function. The analysis calls it as now; `_observe_source` calls it for a working tree before the first look. The answer is `ERR-UNOBSERVABLE-SOURCE`, and `unknown` (`unobservable`) in `report-recovery`. A commit source is still answered | `git_adapter.py`, `ownership_cli.py` |
| 3. `report-recovery` asks no `git status`. "Uncommitted" comes from the two commands that the observation already runs, the diff against `HEAD` and the list of untracked files. A working tree whose index has a submodule entry is `unknown` (`unobservable`): what is uncommitted inside it would not be seen. The `status` form leaves `AUDIT_FORMS` | `ownership_cli.py`, `git_analysis_env.py` |
| 4. A Git that is too old is refused as in an analysis (`git_refusal`, with the repository as the place to fetch from) | `ownership_cli.py` |
| 5. The user's ignore file is read as in an analysis (`user_excludes_file`) | `ownership_cli.py` |

- **Creates and removes:** nothing new.
- **An older version:** none of the four commands is covered ([COMPATIBILITY.md](../../tooling/COMPATIBILITY.md): "They can change
  or go in any version"), so no notice is due. A row in the migration notes says what is refused now: a working tree with a
  filter or a configured hook, one with a submodule in `report-recovery`, and an old Git. A file that a filter of the user's
  own configuration would change can count as changed, as in an analysis.
- **Tests:** in `tests/test_git_repository_programs.py` the test that today shows the filter starting turns round: refused, and
  nothing started; the same for a hook in the configuration, for a submodule with a monitor and a filter under `report-recovery`,
  and for an old Git by the stand-in. The test of the three exact forms loses `status`. Then `tests.test_ownership_receipt`,
  `tests.test_recovery_report`, `tests.test_orchestration_bounds` and `tests.test_orchestration_governance`, whose import rule
  (`INTERNAL_IMPORTS`) allows `git_adapter` and not `git_analysis_env`.
- **Documents:** the text at the top of `git_analysis_env.py`, the paragraph in `PLUGIN_PRIVACY.md`, the line of the administrator
  guide, and the four records with `assurance.json`.

**The alternative, not recommended.** Leave the four commands out of the package. No notice is due for it. But they work, the
owner asked that colleagues get every capability that works, and `cli.py` imports the module for its parser.

### 4.2 P: a place that another user can change

One new module, `agent_braid/private_place.py`, with two questions and no other code:

- **`others_can_change(directory)`**: whether a user other than this one and root can add, remove or rename an entry there.
  Yes when its owner is neither; or when its mode lets the group or everyone write and it has no sticky bit, unless the group
  is the private group of this user (the user's primary group, with no other member and no other account that has it as primary
  group); or when an access list allows it. Corrected 2026-12-29: the sticky bit does not stop another user from adding an
  entry, so it counts only for a directory on the way; not for the checkout, its Git directory and what is in that.
- **`others_can_reach(directory)`**: the precedent is `_shut` in `plugin_data.py`. A directory above that only this user can
  enter makes everything below safe, whatever its mode.

The access list is read on macOS through the system library (`acl_get_link_np` and `acl_to_text`, by `ctypes`): an entry that
allows something to anyone but this user counts, a `deny` entry does not, so the list that macOS puts on ordinary home folders
passes. On Linux the group bits of the mode are the mask of a POSIX list, so the mode is enough.

| Use | Where | Closes |
|---|---|---|
| `place` refuses with a new reason and the remedy `own-way` when an entry on the way from the checkout, from its Git directory or from the shared directory of a worktree up to the root can be changed by another user who can reach it; so does a directory below `refs`, `objects`, `logs` and `reftable`, which `_links` walks already | `git_place.py` | 6 and 36 for another user, cases 1, 2 and 4 |
| `_private` asks the access list as well as the mode | `plugin_registry.py`, and the same test in `plugin_mcp.py`, `plugin_notices.py`, `view_export.py`, `view_cli.py` and `view_serve.py` | 38 |

- **Creates and removes:** nothing.
- **An older version:** a repository that was answered can be refused. [COMPATIBILITY.md](../../tooling/COMPATIBILITY.md) says
  that a refusal for safety is not a break and comes with the release notes. `plugin doctor` names the directory and the
  remedy; the reason in an answer names no path, as every reason of `git_place`.
- **What must be measured before the merge,** because a wrong rule refuses ordinary users: the default layout of
  `ubuntu-24.04` (a user with a private group and a mask that lets the group write), of macOS, a checkout below the system
  temporary directory, and a clone of this repository on the CI runner. The corpus of false "safe" answers must give the same
  output.
- **Tests:** with `chmod` on temporary directories: a directory above that everyone can write is refused; with the sticky bit
  it is accepted; below a directory that only the user can enter it is accepted; group write with a private group is accepted
  and with a shared group refused (the group lookup is replaced in the test); a group-writable `refs` is refused. On macOS a
  list with an `allow` entry is refused and one with only `deny` accepted (`chmod +a` in the test). `tests.test_git_place`, the
  tests of the registry and of `doctor`.
- **What it does not see, to be said in `SECURITY.md`:** accounts that only a directory service knows, a list of another kind
  on a network file system, and a volume that ignores ownership, which it refuses.
- **The line for `SECURITY.md`,** as a fourth entry of "What the Git analysis still trusts": the directories on the way to a
  registered checkout and to its Git data, against a process of the same user while a call runs; with what such a process
  could bring into an answer. That is R4.

**If the tech lead wants the same user closed too** (not asked by this judgement): nothing of an answer is given unless every
commit id in it is an object of the registered repository's own store, read through descriptors that were opened before the
first Git command and compared with what `Held` saw; and every path of a working-tree source exists below the descriptor of
the root or is a path of one of those commits. A commit id fixes its content, so what Git read from another place under such
an id is still data of the registered repository. It needs a reader for the index of a pack. It gives nothing against a
process that can read the other repository, which can fetch it into the registered one.

### 4.3 V: one private socket to the viewer

(Dated note, 2026-12-29: built, with eight differences and their reasons in [the inbox amendment](../../../specs/061-activity-viewer/amendment-inbox-20261224.md#the-private-socket-2026-12-29). The most important: the proof before a text is removed, and a path that is too long works.)

To be built after the branch that changes the viewer now. It touches `view_serve.py`, `view_forward.py`, `view_cli.py` and
the acceptance script, which that branch edits.

**The idea.** A port on the own computer is open to every user. A socket file in the runtime directory is not: that directory
is of the user and has mode 0700 (`_open_runtime_dir` checks both), so no other user can connect to a socket in it, put one
there or replace one.

| Part | What changes |
|---|---|
| Viewer | After the port and the owner file, it binds a socket `view-ingest-<port>` in the runtime directory and serves there, with a connection limit of its own, the routes that Agent Braid's own clients use: `POST /hook/pending`, `POST /hook/claude` and the open-code route. The ingest token, the owner token and the proof before a text stay as they are |
| Port | Serves the page, `/open` and the two routes of the host's exporter. A hook that still arrives there is answered 410, and the page shows one line: the hooks of an earlier version must be printed and merged again |
| Sender | Finds the one viewer by its locked owner file as now, connects to the socket of that port, looks at the lock again, sends. It opens no network connection |
| `view open` | Asks for its code over the socket |
| `view env` | Prints a hook that connects to the socket. With the viewer stopped nothing listens there, and nobody else can |

- **Who creates the socket:** the viewer, in its turn of the start lock, after it holds the lock of its owner file. A file of
  that name that is already there belongs to a viewer that has ended, because the name has the port that this viewer has just
  bound; it is removed first.
- **Who removes it:** the viewer at a clean stop, before the owner file. After an unclean end, the next start, in the step
  that removes the stale owner files and with the same proof.
- **A path too long for a socket** (about 100 bytes): `serve` refuses to start and says so. The default directory is far below.
- **What each finding gets.** I1: the token and the envelope go only where another user cannot listen; the socket of a viewer
  that has ended refuses. I7: a listener of another user in a container cannot put a socket there; on Linux a sender in the
  container reaches the real viewer through the shared directory. I2: another user cannot connect, so cannot hold the
  connections that notices and hook events use. I4, second half: no payload leaves without a viewer.
- **An older version.** A viewer that still runs has no socket: the new sender finds none and sends nothing, as for I3; start
  the viewer again after an update. Hooks merged from `0.1.0-alpha.10` keep posting to the port, and only merging the new ones
  ends that: the release notes, `VIEWER.md` and the 410 with its line say so. `view` and the files that Agent Braid keeps are
  not covered by the compatibility statement, so no notice is due.
- **Texts that change:** point 2 of ADR 0051 ("It connects only to `127.0.0.1`"), by a dated note or a new ADR; the inbox
  amendment and the contract `ui-security-privacy.md` of SPEC-061, with the route table; `VIEWER.md`.
- **Tests:** the sender opens no network connection (an audit hook on `socket.connect`); `/hook/pending` and `/hook/claude` on
  the port give 410; the socket is in a directory of the user with mode 0700 and is gone after a clean stop and after the next
  start; a listener on the port of a stopped viewer receives nothing from the printed hook and from the sender; with 32
  connections held on the port a notice is still `sent`; the relay test of `tests.test_view_forward` turns round.
  `tests.test_view_forward`, the tests of `view_serve` and `view_cli`, `tests.test_plugin_hook_check_inbox`,
  `tests.test_spec061_inbox_acceptance`.
- **Not closed by V:** the host's exporter. If the user points it at the port and the viewer is stopped, the host sends its
  telemetry and the ingest token to whatever listens there. That is code of the host and a setting of the user, so it is not in
  the triage; it is the same class as the second half of I4 and needs its own row.

## 5. Order of work

1. **O.** It stands alone and is the only one counted as medium.
2. **P**, with the measurement of ordinary layouts before the merge, and the new line in `SECURITY.md`.
3. **V**, after the viewer branch.
4. The migration notes, the release notes and the dated notes of the three.
5. A reviewer who wrote none of it reads the three pull requests and signs the rows again. This judgement signs no row as
   closed that is open today.

## 6. What only the owner can decide

With O, P and V built and reviewed: **nothing.** The tech lead may edit `SECURITY.md` and add an ADR under decision 9.

Two points go to the owner only if the tech lead does not follow this judgement:

| Point | When | Options | Recommended |
|---|---|---|---|
| The same-user part of 6 and 36 | If the sentence of the other judgement is taken as the rule: only the owner may apply the boundary of `SECURITY.md` | (a) the owner says that a finding whose every way needs a hostile process of the owner's own user or root is not counted under AXM-06 (a); (b) build the check by content at the end of 4.2 | (b) costs more than it gives; (a) |
| The rest of I2: another user can keep the page from loading | If the reviewer's "not security-relevant" of 3.3 is not accepted. No correction is known | (a) the owner accepts it as a published limit; (b) the viewer does not ship in the main package | (a) |

## 7. What was run, and what was not

Run, on macOS arm64 with Git 2.54.0 and Python 3.13, with a home, data and temporary directory of their own:

- the trials named in sections 2, 3.5 and 4.1;
- `tests.test_view_forward` (49 tests) and `tests.test_git_repository_programs` (30 tests): both pass.

Not checked:

- **Another user.** No second account was used. The way of another user in 3.1, 3.2 and 3.4 is from the code and from what the
  system documents about permissions.
- The order in which a kernel frees a port and a lock was read from the order of the code, not measured.
- Linux, Windows, a container, a real host, an older Git, and the built package.
- The complete test suite. In the copy, `scripts/validate_spec_kit.py` as a whole ended with a refusal about that copy
  (unreachable objects), so the binding of 4.1 was tried with the one function that makes it. In the working tree itself,
  with the two documents of this review written, it printed no refusal; its exit status was not kept.
- The three designs are texts. None was built, so none is shown to work, and P can refuse ordinary layouts until it is measured.
- For 14, a name that changes a class. For 28 and 31, a run. For 39 and 61, more than the code.
- The partial clone of the ownership row, the rates of section 19, and the 83 attempts of the inbox review were not repeated.
- Rows that are not in the triage: 7 to 13, the unsigned release, and the pinned files.
