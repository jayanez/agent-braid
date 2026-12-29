<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# SPEC-089: measurement protocol

Written on 2026-12-29 for T003 by a model agent (Claude Opus 5.6), before any prompt, sign-in, trial or session of this measurement. It is not a human review.
It gives the steps in order, for an agent that did not write it. **It authorizes no session.** `executionAuthorization` stays false.

**The rules are not here.** They are in the [T001 record](evidence/t001-owner-decisions.md) ("T001", with its section) and in the
[route record](../../docs/development/plans/beta-measurement-routes-20261228.md) with its dated notes ("routes"), and in the
[amendment of 2026-12-29](evidence/t001-amendment-20261229.md) ("amendment", with its point), in effect since 2026-12-29, when an independent agent did not refute it. This file says when each
rule is used and where to read it. If a sentence here seems to differ from them, they hold; stop and report it. Section 8 lists the few points that this file adds.

**Before you start,** read T001, the amendment and routes whole, [REQ-001 to REQ-012](spec.md) and the [validation plan](validation-plan.md).

## 1. One measurement for AXM-03 and AXM-04

Both rows of the [exit matrix](../../docs/development/plans/alpha-exit-matrix-20261222.md) are decided by the same sessions, freeze records, scoring and rule. Nothing is run or counted
twice, and no row gets a rule of its own.

| Row | What it asks for | What decides it here |
|---|---|---|
| AXM-03 | one capability that met its own target, fixed before the data, on an unspent set, on every supported host | capability `analyze-work`, named by the user; target REQ-010; words of a pass: T001, section 1 |
| AXM-04 | validity of the first request on each supported host | the threshold of T001, section 2, for each host, and the clause of T001, section 9 |

So the verdict of the cycle is the verdict of both. Only `meets` of the whole cycle, on the three hosts, meets them. If something that is measured does not cover both rows, stop
before any data: another protocol is then needed (owner, step 7, quoted in T001).
AXM-07 is not decided by this file; routes, section 3, says which session gives its cell.

## 2. Who does what

| Role | Does | Limits |
|---|---|---|
| Tech lead agent | A1; fixes the settings, writes the authorizations and the decision on a second cycle | T001, sections 5 and 8 |
| Author, reference writer, reader, reviewer | make and check the set | T001, section 7: four agents in separate sessions |
| Reviewer, besides his check | carries the texts and starts the other three: A2, A3, A4, and the return in A8 | section 8, point 7 |
| Operator | carries out phases B to F below, only with the driver | does not open the package, a stream, a record of a host or a diagnostic output before the last session of the cycle; section 8, point 3 |
| Reporter | phase G | after the last session |
| Owner | signs in and out, accepts terms, enters a key | nobody else does any of these: routes, sections 3, 4 and 7 |

## 3. Places and words

| Word | Meaning |
|---|---|
| Package | the ten texts of the author, the ten references, and every text that was replaced |
| `cN` | `c1` for the first cycle, `c2` for the second |
| Private place | a directory outside every Git checkout, mode 0700, for the package and for what the driver keeps. Its path is in no tracked file |
| Place of the sessions | the directory of routes, section 3, with the profiles and one new directory for each session |
| Ledger | the one file of `scripts/beta_session_ledger.py`; the tech lead agent gives its path |
| Files `evidence/…` | in the folder of this specification, on `develop` when a step says "recorded" |

Until the last session of the cycle no commit, branch, pull request, issue or message has a prompt of the set, a reference or an answer of a measured session; only hashes, numbers and causes (REQ-012).
The prompt of the trials and the one of the preflights are not in the set. They stand in the first freeze record, where the driver reads them.

## 4. What the driver must give

The driver is `scripts/beta_measurement.py` (T002). The table says what it must give; the list after it has the exact commands. An independent agent reads both against the driver before the first freeze record. One command serves for several lines.

| # | Input | Output |
|---|---|---|
| D1 package check | the package, the prompts of the trials and of the preflights when they exist, the earlier sets of the list of A1, the build, the scorer | the result of each of the six checks of T001, section 3, by number of the prompt, and the hashes, with the path and the SHA-256 of every file with earlier sets that was compared; no text of a prompt. For check 4 it takes the written result of the reviewer |
| D2 freeze | the list of files and values of one freeze record | the record with SHA-256 and date; and, on request, a comparison of a record with what is there now |
| D3 readiness | host, profile, authorization, freeze records, ledger | each point of "Before the session" in routes, section 3, "What a preflight must show", passed or not, without a session |
| D4 route trial | host, launch form, prompt of the trials, authorization, freeze records, ledger | the raw stream, the diagnostic output, the record of the host; the comparison of T001, section 4; passed or failed with the cause |
| D5 lists | what D4 kept | the plugins, tools, servers and stream fields that were seen, for the second freeze record; and, for Claude Code, whether the built-in plugins in the first event differ between two trials, which is the condition of the second launch form (routes, section 5) |
| D6 preflight | host, prompt of the preflights, authorization of the cycle, freeze records, ledger | each point of the table "In the session" in routes, section 3, confirmed or not |
| D7 measured sessions | the frozen order, the authorization of the cycle, freeze records, ledger, the first place not yet run | one session at a time, by section 6; one line for each in the run file; a stop with its cause |
| D8 scoring | the measured and void sessions that D7 kept, the package, the scorer, and all freeze records of the cycle with the closed lists. Trials and preflights are never scored (T001, section 5) | attempts, counts and verdicts by T001, sections 2, 4 and 9 |
| D9 report | the results of D4, D6, D7 and D8, the ledger, the freeze records, the package check record, and the package with its replaced texts. For a cycle that was not started, what there is of these | the report of section 7, redacted and scanned for secrets, or a refusal that names the missing item |

In every command: it refuses to start a session without the authorization that covers it, with a freeze record missing or changed, with an open session in the ledger, or above a cap of routes,
section 6; it shows the operator only numbers, states and causes, never a prompt, an answer or a sign of validity; it stops every process that it started.

**Commands.** `DRIVER` is `python3 -m scripts.beta_measurement`, run in a checkout of `develop`. `PLACES` is the same in every command that has it:

```text
--place <place of the sessions> --keep <directory in the private place> --ledger <ledger> --package <package> --node <node>
--claude-code <program> --codex <program> --opencode <program>
```

| # | Command |
|---|---|
| D1 | `DRIVER check-package --plugin <plugin directory of the build> --package <package> --reader <reader file> --trial-prompt <file> --preflight-prompt <file> --earlier <file> --output <file>`; without the two prompts while they do not exist, and with `--earlier` once for each file of the list of A1 that the driver does not find itself (section 8, point 8) |
| D2 | `DRIVER freeze PLACES --number N --record freeze-1\|candidate\|freeze-2 --values <file> --output <file>`, and for the candidate `--check <output of D1>`. The comparison: `DRIVER compare PLACES --number N` |
| D3 | `DRIVER ready PLACES --number N --host <host> --for route-trials\|cycle` |
| D4 | `DRIVER trial PLACES --host <host> --form <form>`. The forms are `default` and, for Claude Code, `built-ins-off`, for Codex, `alternative`. For Claude Code the answer has `nextForm`, the only form that a further trial may use |
| D5 | `DRIVER trials PLACES --output evidence/c1-route-trials.json`: all trials, and what they showed for each host |
| D6, D7 | `DRIVER cycle PLACES --number N`. It runs the preflights, and then the measured sessions if all three are confirmed. If it was interrupted, the same command goes on at the first place not yet run. `DRIVER runs PLACES --number N --output <file>` writes the run file, at any time |
| D8, D9 | `DRIVER report PLACES --number N --output <file>`. For a cycle that was not started, `--no-route '<host>=<reason>'` for each host without a route |
| a session that cannot be judged | `DRIVER close-session PLACES --number N --session <number> --code <code>` (amendment, point 1) |

No command writes over a file that exists. A refusal has the exit code 97 and names its code.

**Files that the driver reads.** Each is one JSON object. A key in brackets is not always needed.

| File | Keys |
|---|---|
| Package | `cases`: ten objects with `id`, `prompt` (the fixed sentence is its first line) and `expect`, the reference in the form of the scorer (`scripts/spec069_scoring.py`). Every text that was replaced stands under another key |
| Reader file | `cases`: for each `id` a list of tasks in the order of the text. A task has `files`, a list of `{"path", "how"}` with `how` as `HOW` in the driver names it, or `branch`; and [`waitsFor`], the numbers of the tasks before it, from 1 |
| Values of `freeze-1` | `roles` (`author`, `referenceWriter`, `reader`, `reviewer`: four different names), `trialPrompt`, `unknownTool` (it is named in `trialPrompt`), `preflightPrompt`, `order` (90 times `[host, id, repetition]`), `repeatOfAVoid` (`next` or `last`), [`codexNamespace`], [`files`: more paths to freeze], `plugins` (for each host the path in its profile of the build that is installed now: section 8, point 9), and `hosts` |
| `hosts` of `freeze-1`, for each host | `version`, `model`, `modelReason`, `effort`, `maxTurns`, `timeLimitSeconds`, `route` (`subscription` or `api`), `worstCaseEur` (0 on a subscription), `settings` (paths in the profile; the file of amendment, point 12, is one of them), `arguments`, `environment`, `forms` (the arguments of each form of D4), `places` (paths in the profile that the check between sessions looks at), `checks` (a list of `{"arguments"}`, commands that start no session: section 8, point 9), `record` (what serves as count) |
| Values of `candidate` | `plugins`: for each host the path of the installed plugin in its profile. The driver adds the digest and the source of each (amendment, point 12) |
| Values of `freeze-2` | `hosts`: for each host `form`, `needsRecord` (true for Codex and OpenCode), `servers`, `plugins` (a list, or null if the host does not name them), `unknownToolSeen`, [`unknownToolEvidence`, if it was not seen], and `tools`: for each name `kind` (one of `KINDS` in the driver) and `source`. In the second cycle the driver takes `hosts` from the first one |

The driver adds the hashes, the date, the thresholds and `executionAuthorization: false`, asks the hosts the `checks` and freezes the hash of each answer, and refuses a record that it would refuse later.
It also refuses the first record if an answer names the installed build in a form for which it has no mark (amendment, point 13). It asks each of the `checks` 15 times for that record, so this command takes some minutes. The two authorizations are
Markdown files with one block of JSON between a line with three backticks and `json` and a line with three backticks. Its keys:

| Key | Value |
|---|---|
| `covers` | `route-trials` or `cycle` |
| `cycle`, `date` | 1 or 2, and the day as `YYYY-MM-DD` |
| `freeze1Sha256`, `candidateSha256`, for a cycle also `freeze2Sha256` | SHA-256 of the records as they are on `develop` |
| `conditions` | `true` for each of `recordNotRefuted`, `routeRecordInEffect`, `candidatePublished`, `recordsOnDevelop`, `packageCheckPassed`, `ownerSignedIn`, `routeChecksPassed`, `ledgerHasRoom`, `noSessionOpen`; the text around the block says where each is shown |
| `executionAuthorization` | `false` |
| `mergedProductChange` | only in the second cycle: the full commit id |

A record and an authorization are merged in one commit and are never changed after it: the driver refuses a file with a second commit.

## 5. Steps before the cycle

In every table: if the column "Stop if" holds, do not go to the next step. Write what happened and tell the tech lead agent.

### Phase A. The set (T004)

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| A1 | Check that prompts may be written, by T001 and by the amendment, and make the list of the earlier sets as section 8, point 8, says | T001 record, state of SPEC-079 T010, reviews of this file and of the brief, the whole repository | `git log --format='%h %cI %s' -- specs/089-analyze-work-validity-codex-opencode` | T001 or the amendment is not in effect, SPEC-079 T010 is open, or a review found a fault that is still there | the dates, and the list with the searches that made it, in the package check record |
| A2 | Open the list of readers: role, model, reason, date. An agent is on it before he opens the package, the reviewer before A3 | T001, section 7 | reviewer; private place | one agent would hold two roles | the list |
| A3 | Give the author the bytes of the brief, and nothing else, in a new session without tools and without this repository. Put his ten texts into the package as they came | [author-brief.md](author-brief.md) | reviewer; SHA-256 of the brief: `shasum -a 256 specs/089-analyze-work-validity-codex-opencode/author-brief.md` | the author says that he has seen the repository or texts about it, or had anything but the brief: take another author | model of the author, hash of the brief, his sentence |
| A4 | Put the fixed sentence as first line before each text, without changing the text | the ten texts; T001, section 7, point 1 | reviewer; package | there are not ten texts | hash of each text |
| A5 | Write one reference for each prompt | the prompts, the contract, the scorer | package | a text would have to change for it: go to A8 | hash of each reference |
| A6 | Let the reader do check 4 of T001, section 3, as it is worded there | the prompts; as his task, the first sentence of check 4 | private place | he has seen a reference, the guidance or the tool: take another reader | his text, with its hash |
| A7 | Repeat the searches of A1 and confirm the list of the earlier sets. Compare A6 with the references, look at the mix and the words, then run the package check on the build of `develop`, and compare `earlierSets` of its output with the list | package, all earlier sets of the list, scorer | reviewer; D1 | a set is missing from the list or from `earlierSets`: add it first and run the check again. A check fails: go to A8 | result of each check, by number |
| A8 | Only after a failed check. The reviewer writes whether the text or the reference is at fault. For a text, the reviewer gives the author its number and one of the four reasons at the end of the brief. For a reference, its writer corrects it. Then all of A4 to A7 again, for the whole set | the failed check | reviewer; package | the reason would tell the author something about the contract, or the change is wanted because a prompt looks hard: T001, section 7, forbids both | both texts or both references, with the check that failed |
| A9 | Write the record without any text of the package | A1 to A8 | `evidence/cN-package-check.json` | it has a text of the package | hash of the package, list of readers, results, and path and hash of every earlier set that was compared, from `earlierSets`; for one from the history also its commit |

### Phase B. First freeze record (T005, first part)

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| B1 | Prepare the place of the sessions, the profiles and the switches; repeat the connection row of routes, section 3; then ask the owner to sign in and for his answers | routes, sections 3 and 7 | the commands of routes, "What the owner types" | he does not accept or does not sign in: the host has no subscription route. T001, section 5, says when the API may be chosen; if not, it is `unobserved` | answer of the owner for each host, with its date; never an account name |
| B2 | Check what came with each account | routes, "What arrives with the account" | the commands named there | something of the account is on and no documented setting turns it off: T001, section 5 | the lists, without personal data |
| B3 | Fix version, model id with its reason, settings, limits, launch forms, the second launch form of Claude Code with its only condition (routes, section 5), both forms of Codex with the namespace, the record that serves as count, the places that the check between sessions looks at, and the `checks`. For these, install the build of A7 in the profile of each host first, as section 8, point 9, says | T001, section 8; [host facts](evidence/host-facts-20261229.md) | commands that start no session | a value would come from a result of `analyze-work`, a model id is missing, or `DRIVER plugin-digest` of an installed plugin is not the `pluginDigest` of A7 | the first freeze record |
| B4 | Fix the prompt of the route trials and the prompt of the preflights | T001, section 4 ("A route trial must show the record") and section 5 | private place, by an agent that has not seen the set | D1 finds one, or eight words in a row of one, in the set or in an earlier set | both texts, in the first freeze record |
| B5 | Fix the order of the 90 measured sessions and the place of the repeat of a void one | the numbers 1 to 10, repetitions 1 to 3, three hosts | private place | a combination is missing or there twice | the order, by number only |
| B6 | Check the scorer | T001, section 4, has its SHA-256 | `shasum -a 256 scripts/spec069_scoring.py` | another hash | the hash |
| B7 | Make the first freeze record and merge it into `develop` before the candidate is fixed. The reviewer checks it against the row "First" of the table in T001, section 7 | everything in that row, and the prompt of B4 for the preflights | D2 with `freeze-1`; `evidence/cN-freeze-1.json` | an item is missing, the package check of A7 did not pass, section 4 has not been read against the driver by an independent agent, or the amendment is not in effect. The driver refuses an answer of the `checks`: section 8, point 9 | the record |

From here on nothing in that record changes. If something is wrong, T001, section 3 and section 7, say what follows.

### Phase C. The candidate (T005, second part)

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| C1 | Wait until the candidate is published; delete the `.gitconfig` of B3, take the build of A7 out of each profile with the uninstall of the host, delete by hand the copies that this leaves in the cache of the host (Claude Code and OpenCode leave them), and install the candidate from its public tag there | routes, section 3; section 8, point 9 | the public install | the installed bytes are not the ones of the tag, or a copy of the build of A7 or that `.gitconfig` is still in a profile. For another build of Agent Braid in a profile, D2 with `candidate` refuses with the code `plugin` and names the directory | tag, commit and hashes |
| C2 | Run the package check again, on the candidate, with the same earlier sets as in A7 | package, candidate, the two prompts of B4 as they stand in the first freeze record, the list of A1 | D1 with both prompts; D2 with `candidate` refuses a check of other texts | `earlierSets` is not the one of A7: run it again with the whole list. A check fails: no session, and a new set is written and frozen (T001, section 3) | the result of each check |
| C3 | Merge the record into `develop` before the first route trial | C1, C2 | D2 with `candidate`; `evidence/cN-candidate.json`, which also keeps the `earlierSets` of C2 | the first freeze record is not earlier | the record |

### Phase D. Route trials and second freeze record (T006)

In the first cycle only. For a second cycle see phase H.

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| D-1 | Write the dated authorization of the trials, with each condition of T001, section 5, and where it is shown. Merge it | freeze 1, candidate record, ledger | `evidence/c1-trials-authorization.md`; `python3 scripts/beta_session_ledger.py --ledger <ledger> summary` | a condition is not shown | the entry |
| D-2 | Check readiness on the host | host | D3 with `route-trials` | a point does not pass: no trial on that host | the points |
| D-3 | Run a trial, purpose `login-check` in the ledger. At most the number of routes, rule 1, for each host; a failed one counts. The other form of Codex is tried only on its condition in T001, section 4. Claude Code has at least two trials in the first form; the driver then says which form holds (amendment, point 4) | prompt of B4 | D4 | the trials are used up without what T001, section 4, asks for: the host has no route and is `unobserved` | every trial, also a failed one, in `evidence/c1-route-trials.json` |
| D-4 | Make the second freeze record with only what the row "Second" of T001, section 7, allows, and the launch form of Claude Code that holds (amendment, point 4). Merge it before the first preflight | what the trials kept; documentation or source for the type of each tool | D5, then D2 with `freeze-2`; `evidence/c1-freeze-2.json` | something of the first record would have to change: that host has no route | the record |

**If a host has no route in phase B or D,** the threshold cannot be met (REQ-009), and routes, rule 2, lets no measured session start without the three preflights. So the cycle is not started and the set is
not spent. Tell the tech lead agent, start no other session, and publish this result in `evidence/c1-report.json`, with these steps of phase G:

| Step | What it is here |
|---|---|
| G1, G2 | only the ledger, and the freeze records that exist. D5 writes `evidence/c1-route-trials.json` first, if there was a trial |
| G3 | not done: there is nothing to score |
| G4 | the host that is `unobserved` with its reason, every trial with what T001, section 10, asks for, the counters of the ledger, the freeze records that exist, the limits. The report says that no cycle was started |
| G5 | only follows every claim to its trial or record |
| G6 | as there, but without the package: while the set is not spent, only its hash is published |
| G7 | as there |

## 6. A cycle, step by step (T007)

### Phase E. Authorization and preflights

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| E1 | Write the dated authorization of this cycle, with each condition of T001, section 5, and where it is shown. Merge it. The one of the trials does not serve | all freeze records of the cycle, ledger | `evidence/cN-authorization.md`; ledger `summary` as in D-1 | a condition is not shown, or the ledger has no room for the whole cycle on each host | the entry |
| E2 | Check readiness on the three hosts | the three profiles | D3 with `cycle` | a point does not pass on one host. No session has started, so the cycle has not started either | the points |
| E3 | Run one preflight on each host, one after the other, purpose `measurement`. **The first one starts the cycle and spends the set** | prompt of the preflights | D6 | one point is not confirmed on one host, for any reason: routes, rule 2. No measured session starts and no preflight is repeated; go to phase G | the three preflights, with each point, in `evidence/cN-runs.json` |

The run file `cN-runs.json` is kept in the private place while the cycle runs, and goes to `evidence/` after the last session.

### Phase F. The measured sessions

F1 to F10 hold for the route trials and the preflights too. There, what is contaminated here is a failed trial (routes, rule 3 with its notes) or a preflight that is not confirmed.

Run D7, which is the command of E3: it goes on by itself after the preflights. The driver takes the first place of the frozen order that has not been run and does this, one session at a time. **Input for every step:** the inputs of D7 in section 4, and what the steps before it recorded for this session.

| Step | Do | Rule | Stop if | Record, one line for each session |
|---|---|---|---|---|
| F1 | Compare the hashes with the freeze records, and version, model and settings with the frozen ones | REQ-012 | something differs: contaminated | the comparison |
| F2 | Look for something of an earlier session | T001, section 8, "Before each session" | something is found: the session does not start and counts as contaminated | places looked at, result |
| F3 | Make the new directory of the session, with the repository of `scripts/spec069_fixture_workspace.py`, new Agent Braid data and its own temporary directory | T001, sections 7 and 8; routes, section 3 | it exists already | a hash of its name, no path |
| F4 | Reserve the session in the ledger, purpose `measurement` | routes, section 6 | the ledger refuses, or the cap of the host for the cycle is reached | id in the ledger, authorization, route |
| F5 | Start the host in its frozen form with the prompt of this place. Nobody writes to it or helps it | T001, sections 7 and 8 | the host cannot be started: F9 decides what the session is | host, number, repetition, start |
| F6 | Wait for the end or for the frozen time limit, then stop every process of the session | T001, section 2 | a process cannot be stopped | end, how it ended |
| F7 | Take out the stream, the diagnostic output and the record of the host, and read the files that the session wrote and ran, before anything is deleted | T001, sections 4 and 8 | never. A needed record that is absent makes the session a miss, which the driver decides in phase G; the cycle goes on | hash of each |
| F8 | Look in the stream for what is outside the frozen lists and for a path of an earlier session | routes, rule 3 with its notes; T001, section 8, "After each session" | one is found: contaminated | result |
| F9 | Decide only this: void, contaminated, or counts as it ended. Close the session in the ledger | T001, section 2, "Void session" and "Unreadable line" | it is the void session that ends the cycle | state and cause; never whether the request was valid |
| F10 | Delete the session from the host by its id, and move its directory out of the place of the sessions | T001, section 8 | the host still lists it | done or not |
| F11 | A void session goes again at its frozen place. Otherwise take the next place | first freeze record | all places are run: go to phase G | the next place |

**What stops a cycle**

| Event | What to do | What the cycle is |
|---|---|---|
| A preflight that is not confirmed; a contaminated session; one void session more than T001, section 2, allows on a host | stop on all hosts, start nothing more, go to phase G | T001, section 2, "A cycle that ends early" |
| A possible secret in the open, a loss of data, a cost outside the caps | stop everything and tell the owner (routes, rule 7) | the same |
| The driver, the computer or the network fails during a session | close the session in the ledger. Without a recorded outcome it is a miss and is not repeated (routes, rule 4). Go on with the next place, after F1 and F2 | goes on |
| The driver says `session-not-judged` | repair only the environment (node, disk, permissions) and run the same command again. If the same code comes back, close the session with `close-session` and that code, and run the command again (amendment, point 1) | goes on; the session is a miss, and is published as not judged |
| The operator thinks that a result looks good or bad | nothing: he cannot see it, and nothing is scored before the last planned session (routes, rule 5) | goes on |
| Something that this file does not name | stop before the next session and ask the tech lead agent. The answer must come from T001 or routes; it is dated and published | decided there |

But for that repair of the environment, nothing is changed, repaired or tried again with another flag, model, account or route after the first preflight.

## 7. After the last session (T008)

### Phase G. Scoring and publication

| Step | Do | Input | Command or file | Stop if | Record |
|---|---|---|---|---|---|
| G1 | Check that the cycle is over: every place has a session, or a stop is written with its cause. No session is open in the ledger | run file, ledger | ledger `summary` as in D-1 | a session is open or a place is missing without a cause | counters of the ledger |
| G2 | Check the freeze records against what is there now, and the scorer as in B6 | freeze records | D2, the comparison | the scorer or the package is not the frozen one: score only with the frozen bytes. Another hash that differs: routes, rule 3, and the report says it | the comparison |
| G3 | Score once, all hosts together | the inputs of D8 in section 4 | D8 | the driver refuses the set of sessions: report its reason; no session is added or taken out by hand | verdict of each host, of the clause of T001, section 9, and of the cycle |
| G4 | Make the report with every item of the list below, redacted and scanned for secrets | the inputs of D9 in section 4 | D9; `evidence/cN-report.json` | an item is missing or a secret is found | the report |
| G5 | An agent that did none of the steps scores the published sessions again from the report alone and follows every claim to its sessions (REQ-004) | the report | the unchanged scorer, and T001, section 4, for the driver | his result differs: correct the report, not a session, and publish the difference | his result, with his model |
| G6 | Publish, whatever the result: evidence, "Measured host validity" of `docs/tooling/NATIVE_PLUGINS.md`, release notes; and the whole package | the report, the package | T001, section 10 | the words are not the ones of the table below | the commit |
| G7 | Ask the owner to sign out, then delete the profiles. If a second cycle is decided, it has new ones | routes, section 7 | routes, "What the owner types" | he has not signed out | date |

**What the report must have.** T001, section 10, is the list. The reviewer goes through it line by line; this table only says where each part comes from.

| Part of the list | Comes from |
|---|---|
| Figures of each host, with intervals and by type of prompt; missed prompts with reasons; retries; verdicts | G3 |
| Void and contaminated sessions with their cause | F2, F8, F9 |
| Route trials | D-3 |
| Sessions and money | ledger, G1 |
| For every session, trials, preflights and void ones included: calls in order with request and answer, the count, the diagnostic output, what was kept from the scorer and why, hash of the stream | D-3, E3, F7, G3 |
| Hashes, versions, model ids | the freeze records |
| Limits: the ones of T001, section 4, "Limits to publish", and section 8; those of the amendment; the evidence used for a host whose trials had no request for an unknown tool; those of routes, sections 3 and 5 | T001, second freeze record, routes |
| Prompts, references, and what was replaced | package, A8 |

A report without the void sessions, the missed prompts or the calls of one session is refused (procedure_006).

**Words.** The verdicts are the ones of the scorer.

| Verdict of the cycle | Word in every text | AXM-03 and AXM-04 |
|---|---|---|
| `meets` | met, in the words of T001, section 1 | as section 1 of this file says |
| `negative-result` | missed | not met |
| `inconclusive` | inconclusive | not met |
| a host that is `unobserved` | unobserved, with the reason; the cycle did not meet its threshold | not met |

A miss is a complete result of this specification, not a fault to correct. No text calls it almost met, and the figure stands beside the word.

### Phase H. A second cycle (T009)

| Step | Do | Input | Rule | Stop if | Record |
|---|---|---|---|---|---|
| H1 | Decide, after G6 and only if cycle 1 did not meet the threshold, whether there is a second cycle. Show the merged product change, write that a new author, a new set and a new candidate are required, and confirm section 8, point 5 | report of cycle 1, the commit of the change on `develop` | T001, section 5; routes, rule 6 | there is no merged product change, or a version or a launch form of a host has to change: there is no second cycle, and the record says so | `evidence/c2-decision.md` |
| H2 | Do phases A, B and C again as `c2`, with new agents in the four roles, new directories and new sign-ins. The set of cycle 1 is now an earlier set for the package check: the driver takes it from `c1-report.json`. The two prompts of `c1-freeze-1.json` are earlier ones too: give that file with `--earlier`. The first record needs a new prompt of the trials also here, although there are none. The records of these phases show the new author, set and candidate | `c2-decision.md`; the inputs of the three phases | T001, sections 3 and 7 | as in each phase; or the author, the set or the candidate is the one of cycle 1 | `c2` files |
| H3 | There are no route trials. Make the second record with D2; the driver takes the closed lists of cycle 1. Merge it into `develop` before the first session | `c1-freeze-2.json`, first freeze record and candidate record of `c2` | routes, rule 6; amendment, point 11 | the driver refuses it, or an earlier record would have to change | `evidence/c2-freeze-2.json` |
| H4 | Do phases E, F and G | all `c2` records, ledger | T001, section 5 | as in each phase. After G7 everything stops, whatever came out: there is no third cycle | `c2` files |

## 8. What this file adds

T001 and routes leave these points open. Each is fixed here before any prompt, and lowers no rule. Points 5 and 6 were open; the amendment answers them. The amendment, points 12 to 14, settles what point 9 left open.

1. **The prompt of the preflights** is frozen in the first record beside the one of the route trials. T001 names it but does not list it there.
2. **A wrong reference** may be corrected by its writer before the first freeze record, never after it. Both versions are published, and the whole package check runs again.
3. **The operator** sees numbers, states and causes only, because the kept streams have the prompts in them. If a fault makes it necessary to open one before the last session, the reader is first written into the list of readers with
   the reason, and from then on may not edit what T001, section 7, names.
4. **A pause** between two sessions is allowed, for example until a limit of a plan ends. It is written with its start, its end and its cause; the cause may not be the content of an answer. F1 and F2 come after it as always. During a session there is none.
5. **The closed lists of a second cycle** are those of `c1-freeze-2.json`, for the same versions and launch forms of the hosts (amendment, point 11). If one has to change, there is no second cycle.
6. **The second launch form of Claude Code** is settled by the amendment, point 4: which trials use which form, and that the second freeze record names the one that holds.
7. **Who carries the texts.** T001 names nobody. It is the reviewer, because he may see everything. He gives each of the other three only what the table of T001, section 7, allows, and changes no character. Carrying is no part in their work. He may not edit what T001, section 7,
   names, until the cycle has ended. The tech lead agent and the operator get only numbers, results and hashes.
8. **The list of the earlier sets.** It has every prompt set in the repository and in its history, development, pilot and audit sets and the prompts of earlier probes included. It is made by a search of the file names and of the contents, also in the scripts; the commands are recorded. It has at least the sets
   of SPEC-069, SPEC-078, SPEC-079, SPEC-080, SPEC-090, SPEC-091 and SPEC-094. The sets of SPEC-080 are in its `evidence/` and the ones of SPEC-094 in `scripts/spec094_measure.py`, so the folders named `prompts` are not enough.
   The driver finds by itself, in the checkout: `specs/*/prompts/**/*.json`, `specs/*/evidence/**/*-set.json`, `scripts/spec094_measure.py` and the package in the report of an earlier cycle of this specification. **Every other file of the list is given with `--earlier`**, whatever its form;
   the driver compares all texts in it. A set that is only in the history is first written to a file in the private place with `git show <commit>:<path>`. For a file outside the checkout the output has only its name, so give each one its own name. A prompt is also refused if it stands whole inside an earlier text, however short it is.
9. **What the `checks` may show.** The first record is made at B7 and the candidate is installed at C1. So when the `checks` are asked for the first record, the plugin is installed in all three profiles: the build of `develop` that passed the package check of A7. It is never the candidate, which is not fixed yet. An answer that
   lists the plugin, its server or its skills then has them before and after C1. The driver puts marks where an answer names the build, and freezes the settings without the source of the plugin (amendment, points 12 to 14). It then compares the lists itself before each trial and each preflight: nobody reads them by hand.
   - **How to install the build of A7.** From a Git repository in the private place, under a tag `agent-braid--v<version>`, never from a plain directory: the lists of a host differ between the two. For Claude Code and Codex the source is the public address with that tag, and `home/.gitconfig` of the profile leads it to the repository
     (`url.<file address>.insteadOf` for the public address, and `protocol.file.allow = always`). For OpenCode it is `git+file://<repository>#<tag>::path:plugins/agent-braid`. Seen to work on 2026-12-29 with the pinned programs, without network.
     Nobody has seen that the lists of OpenCode are the same for this form and for the public address of the candidate. D-2 shows it before the first route trial, and so before the set is spent.
   - **What still stops a host.** If the candidate adds, removes or renames a skill or a server, or changes a text that an answer shows, the frozen answer does not come again and that host has no route. The skill list of OpenCode has the whole text of the packaged guidance. So between the build of A7 and the candidate no commit changes a skill, a
     server or a tool of the plugin; the tech lead agent confirms it before B7 and before the candidate is published.
   - **If the driver refuses an answer** at B7 because it names the build in another form, a date with a time, or something that still changes, take that command out of the `checks`, or use another form of it (with or without `--json`). Only if routes, section 3, asks for what it shows and no form can be frozen, the operator reads it by hand in the session repository, before the trials
     (D-2) and before the cycle (E2), and the authorization says where that is shown (`routeChecksPassed`). On 2026-12-29 no list of the three hosts that routes names needed this.
