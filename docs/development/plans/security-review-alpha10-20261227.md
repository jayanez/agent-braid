<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Security review of the pilot build: alpha.9 to 10c36e9f

## Scope

- **Range:** `1b9e15c9157efe97f269378991a84a42f20d28de` (alpha.9) to `f70a901b46ec90c9874a002076959caea9fd0815` for passes one to five, whose figures and verdict come first. The later passes go on to
  `10c36e9f445d19c93b0fae83f3f86e82452053f9`, the pilot build; each has its range in the table and its own section below.
- **Files:** `agent_braid`, `integrations`, the build script, the locks, `pyproject.toml` and `.github`: about 215 files, 29,916 lines added, 1,001 removed.
- **Who:** model agents (Claude Opus 5.6). None of them wrote the code. This is not a human review, not an audit by an independent company, and not a proof.

There were eight passes:

| Pass | Up to | What it did and found |
|---|---|---|
| First | `17a69311` | Three reviewers by area (Git, server, install and build); others tried to refute their findings; one covered the whole range. Findings 1 to 20. Approved |
| Second | `13339a31` | One new reviewer. Corrections 1 and 3 could be avoided; 4 and 5 were only partly closed. New: 21, 22, 23 |
| Third | `53c29e52` | The reviewer of the second pass. Corrections 1, 2, 5, 21 and 23 hold. Correction 4 could be avoided in one shape. New: 24 and 25 |
| Fourth | `fcbcd81c` | Two new reviewers attacked the last corrections; a third repeated their main findings, set the severities and wrote the record. Correction 24 holds. Correction 4 could still be avoided in one shape. New: 26 to 30. Changes needed, only in sentences of the pilot documents |
| Fifth | `f70a901b` | One new reviewer checked the difference `fcbcd81c..f70a901b`: the corrected sentences and the new memory estimate. 4, 26, 27 and 29 are closed. New: 31 to 33, all information. Approved |
| Sixth | `2c6bdc8d` | One new reviewer, for the part that the pilot gate names and that no pass had read: `install.sh`, `hook-check` with the modules that do its work, and the wrapper and hooks of the notices companion. New: 34 to 40, two low and five information. Nothing critical, high or medium. Approved for this part |
| Seventh | `dae9381b` | Two new reviewers read the difference `2c6bdc8d..dae9381b`, one for the Git analysis and one for the installer, launcher, registry, telemetry, build and workflows; two others tried to refute what they found. New: 41 to 48, one of them high and outside the packaged plugin. Both parts approved; the high one is corrected in #2096 |
| Eighth | `10c36e9f` | One new reviewer read the difference `dae9381b..10c36e9f`, and one attacked the finished package in what the gate names; two others tried to refute what they found. New: 56 to 61, three low and three information. Nothing critical, high or medium. Both parts approved |

**Severity.** Critical: code execution, loss of credentials or loss of data without an unusual act of the user. High: the same with an ordinary but specific condition, or reading data of a place that was not registered. Medium, low and information are below that.

**Threats considered:** a registered directory whose `.git/config` somebody else wrote (a clone or a fetch never brings one); a local process that exchanges `.git`; hostile fetched branches; use of memory and time.

## What was read and run

- **Read completely in the fifth pass:** the whole difference `fcbcd81c..f70a901b`, the user guide and the administrator guide of the pilot, the analysis environment, the path index and the folding of names.
- **Taken from the fourth pass:** the complete reading of `53c29e52..fcbcd81c` and of the replay step.
- **Taken from passes two and three:** the complete reading of the Git adapter, the place check and the textual merge, and the reading of the replay, MCP runtime and server, plugin router, registry, deletion, plugin commands, package check, path comparison, analyzer, activity viewer, build script, locks, workflows and packaged skills (most of each, or the changes).
- **Read in part:** private Git runtime, laboratory integration prototype, span export, notices companion.
- **Taken from the first pass:** telemetry audit, OpenCode adapter, the discovery part of the registry, and all evidence marked "first pass".
- **Not read line by line by anyone:** much laboratory code (`lightning_*`, many `harness_*`, `forecast_*`, evaluation), and the style sheet, texts and timeline of the viewer page. Their added lines were searched for dangerous calls. There is no `eval`, `pickle`, `os.system` or `shell=True`. Network calls go only to the own computer. The laboratory also starts programs through `/bin/sh -c`; its sessions need an opt-in.
- **Runs:** synthetic repositories, Git 2.54.0, macOS on arm64, Python 3.13. An older Git was only simulated, by a wrapper that removes the variables that such a Git does not know.

Evidence marks: **run** (reproduced in passes two to five), **read**, **first pass**. "Run, area reviewer" means run by one of the two area reviewers of the fourth pass and not repeated by the reviewer who signed that pass.

## Findings 1 to 5

| | Severity | Finding | State at `f70a901b` |
|---|---|---|---|
| 1 | medium | A hook that the repository's configuration defines started when a working tree was analysed | **Corrected** (run). Such a working tree is refused, also when the section has no name. Commits are still analysed |
| 2 | medium | `analyze` and `prepare` started the program that the configuration names to fetch a missing object | **Corrected for a Git that knows `GIT_NO_LAZY_FETCH`** (run in the third pass; the tests for it pass) |
| 3 | medium | The same with a Git older than 2.45 | **Partly corrected, and documented** (run as a simulation in the third pass). `analyze-work` allows no usable transport. `analyze` and `prepare` stay open, because a replay needs the `file` protocol. The administrator guide says so |
| 4 | low | Many paths, or paths with very many parts, fill the memory | **Corrected** (run in the fifth pass). The size is now counted from the parts after Unicode normalization, and a path is checked before it is added. A commit with one such name was refused in 0.3 s at 14 MB; the commit before needed 694 MB. With lists at the limit of 8 MB for one Git listing, no index that was tried took more than about 480 MB. See 31 for the precision of the estimate |
| 5 | low | `analyze` and `prepare` answered for a root that had become a pointer to another repository | **Corrected** (run in the third pass) |

## Other findings

| | Severity | Finding | State and possible fix |
|---|---|---|---|
| 6 | low | A process that exchanges `.git` after the place check can get a file name of a repository that is not registered (first pass, run: 6 of 60 attempts) | Open. Give Git the checked directories and repeat the check at the end |
| 7 | low | A big file of very short lines needs much memory in Git: 10, 30 and 60 MB gave 275, 814 and 1,097 MB (first pass) | Open. Look at sizes first; set a memory limit |
| 8 | low | Many names that differ only in letter case take long (8,000 names each: 20.6 s) and cancel late (first pass). Lists of very deep names also take long: 17 to 32 s for one index at the 8 MB limit (run in the fifth pass; the same before this commit) | Open. Check the deadline inside the loops; limit the entries |
| 9 | low | `git diff` can write the index of the working tree again with new dates (run) | Open, and documented in the administrator guide and the privacy document. Switch off the automatic refresh; compare by content |
| 10 | low | `delete-data` can be led to another place if somebody can exchange the data directory at the right moment (first pass, run). New since alpha.9 | Open. Delete relative to open directories; refuse a directory that others can write |
| 11 | low | An open session goes on counting after consent is withdrawn or data is deleted (first pass) | Open. Read the consent before each write |
| 12 | low | A local build can take old files from an ignored `build/lib` (first pass and read). CI is not affected | Open in `0.1.0-alpha.10`. 2026-12-29: corrected in the source (#2107): the wheel is made from the archive of tracked files |
| 13 | low | The setup skill does not ask for quoting of paths (first pass and read; no model was run) | Open |
| 14 | information | Names that come from Git reach the model without a mark | Open |
| 15 | information | Some MCP messages with unusual numbers are refused as a whole (first pass) | Open |
| 16 | information | `plugin register` prints control characters in a refusal (first pass). New since alpha.9 | Open |
| 17 | information | `delete-data` does not name temporary directories left by a killed analysis; the guide does (first pass). New since alpha.9 | Open |
| 18 | information | The source archive is not checked for paths of the builder (first pass) | Open |
| 19 | information | Test jobs install packages without hashes (first pass) | Open |
| 20 | information | A named pipe as ignore or attributes file makes a call wait up to 30 s (first pass) | Open |
| 21 | medium | `analyze` and `prepare` started the external diff of a checked-out submodule that a branch moves. Also in alpha.9 | **Corrected** (run in the third pass; the tests for it pass) |
| 22 | ~~information~~ high | A setting that hides submodule changes also hides them in commit sources (run). The pairs tried were still `conflicting` or `unknown` | Open. **The severity was wrong**, see [the correction](#correction-of-2026-12-27) |
| 23 | information | A request that is not an object gave an internal error in `analyze` and `prepare` | **Corrected** (run in the third pass) |
| 24 | medium | For commits, `analyze` and `prepare` started the program that the repository's own configuration names as file system monitor, when a source commit moves a submodule entry. Also in alpha.9 | **Corrected** (run). Both tools analyse the repository under the environment of `analyze-work`. With a Git older than 2.31, see 26 |
| 25 | information | The name of the only allowed transport, meant for an old Git, could be matched by an alias (simulation) | **Corrected** (read, and the test for it passes). The name now has a line break. It was not attacked again |
| 26 | medium | With a Git older than 2.31, the three tools can still start the repository's file system monitor, and a working-tree source can also start a hook file of the repository | **Closed by the documents; the code does not refuse such a Git.** The user guide asks for Git 2.31 or later. The administrator guide says what each range of versions can start, and says not to use an older one. Simulated again in the fifth pass: with a working tree nothing starts as with 2.31, and both start as with an older one. A refusal in the code would be stronger |
| 27 | information | The plan said that `EveryProgramTests` sets every program setting that Git documents | **Corrected** (read). The plan and the test now say that it is a list, and what has its own tests |
| 28 | information | A few Git commands of `analyze` and `prepare` still run without the closed environment: the question for the shared Git directory, and the fetch into the temporary repository. They started no program (read; run by an area reviewer) | The comments and the plan now describe this (read). Open: use the closed environment for the question |
| 29 | information | Sentences outside the pilot guides were wrong about the index, the memory limit, a table of defects and the refusal because of a hook | **Corrected** (read). Two smaller points are in 32 |
| 30 | information | The tests do not hold all terms of the memory estimate, nor the cancellation of the new place check | **Partly corrected** (run). A new test measures seven shapes, and another holds the check before a path is added. Of 16 changes made on purpose to the new conditions, 10 made a test fail. The other 6 only move the limit; none can give a wrong answer |
| 31 | information | The memory estimate can be below the real use when many files share a deep directory whose names are one or two non-Latin letters: up to 1.5 times by the memory of Python objects, about 1.8 times by the memory of the process (run) | Open. No practical effect was found, because the 8 MB limit of a Git listing holds first. Count more for each level, or correct the comment in the code |
| 32 | information | The data note says for Git 2.31 or later that nothing is fetched and that no program is started for committed work; for `analyze` and `prepare` this needs 2.45, as the guide that it links says. The plugin document says about 100 MB for 100,000 files in 8 levels; 131 and 166 MB were measured | Open. Correct both sentences |
| 33 | information | Not a security finding. The replay behind `analyze` refuses sources given as branch names and accepts full commit ids (run). alpha.9 also refuses names. It is a refusal, not a wrong answer | Open. Resolve the names first, or say that commit ids are needed |

The laboratory command for parallel integration, which the MCP server does not use, has neither the correction of 2 nor that of 24 (read). Section 17 of the plan says that it keeps its own environment.

## What held

- **Run in the fifth pass, answers of the path index:** 17,896 random indexes and 143,168 questions gave the same answers as `fcbcd81c`, and the same as an index made without the excluded paths.
- **Run in the fifth pass, ordinary sizes:** 200,000 files were accepted in five layouts. A working tree with 120,000 ignored files was answered correctly in about 2 s with 137 MB. A layout with 200,000 names of about 150 characters is refused; the 8 MB limit of a Git listing already refused it.
- **Run in the fifth pass, programs, Git 2.54.0:** with a file system monitor and a hook file in the repository, the analysis of commits, the analysis of a working tree and the replay started nothing.
- **Run in the fourth pass, with Git 2.54.0:** the same for `analyze-work`, `analyze` and `prepare` with ordinary commits and with a branch that moves a submodule.
- **Run, area reviewer, commits:** about 30 kinds of program settings that plain Git starts were put into the configuration, the worktree configuration, included files and a submodule. Nothing started in the three tools. Linked worktrees, a merge in progress, sparse checkouts, a partial clone without its objects and the `reftable` format were among the shapes.
- **Run, area reviewer, working trees:** 12 forms of a filter section and 5 forms of a hook section were refused before Git read the files.
- **Run, area reviewer, commands:** registration, setup, discovery, `doctor` and the dry run of the deletion started nothing.
- **Run, area reviewer, answers:** 55 synthetic repositories gave the same classification on `17a69311` and on `fcbcd81c`, and no false `independent-candidate`. In 52 the whole result was the same. The other three differ on purpose: replace refs and a configured attributes file are now ignored, as in `analyze-work`.
- **Run, area reviewer:** the plan of `prepare` was accepted by `execute` and confirmed by `verify` in the ordinary cases, called directly and not through the server.
- **First pass:** links, foreign owners and unknown names stop the deletion of data.
- **Read:** the viewer's sender uses only the own computer and checks that the viewer still runs. The new workflows fix their actions by commit, have read-only rights, and use no `pull_request_target` and no stored secret.

## Findings that were refuted or lowered

- **1, 2, 3, 21, 24 and 26 are medium and not high.** No clone, fetch or pull brings such a `.git/config` or hook file. Ordinary Git commands start such programs there too. The user guide and the administrator guide tell users to register only what they cloned or made. Finding 26 also needs a Git from before March 2021.
- **26 was narrowed:** ordinary commits are not affected.
- **27** was lowered from low to information: it was a gap in a test and a wrong sentence, and no program starts because of it.
- **4** was low: only the user's own process suffers.
- **5** was low: only commit ids and digests came out, and the caller had to know full commit ids.
- **6, 7 and 8** stay low.
- **31** is information: the real use stayed under the limit in all shapes that a Git listing can hold and that were tried.
- **Refuted:** "the user cannot compare the installed bytes with a published value". The guide has a section for it; the check is manual.

## The four points open from before

1. File names reach the model as they are: information, agreed.
2. An optional file can add text to the server's instructions: information. It is read only from the plugin's own directory (read).
3. `delete-data --home` takes any directory that has the right names: low, together with 10.
4. The step from the build to the tag is done by hand: low, on condition that the package commit and the tree digest are published and compared before the announcement. Not tested.

## What was not checked

- The built package and its launcher.
- Real sessions of Claude Code, Codex and OpenCode, and install, update and removal in them. In the fourth and fifth passes the tools were called inside a Python process and not through the MCP connection.
- Linux and Windows. Any real Git other than 2.54.0. The release notes of Git confirm that 2.31 added configuration through the environment and that 2.45 added the option against lazy fetching; those of 2.45 do not name the variable.
- `execute`, `recover`, `status` and `verify` through the server with a real grant.
- Repositories of another owner. Repositories with SHA-256 are refused (run in the third pass).
- `check-ownership`, which the pilot does not use. It runs Git under the user's own configuration (read).
- Several large path indexes in one request: the limit is for each index, so the sum can be higher (read).
- A process that changes the configuration between the check and the reading.
- The notices companion, beyond reading in part.
- Known vulnerabilities in the bundled Python and packages.
- Publication steps, tag, qualification and managed-settings scripts. The statements of the administrator guide about managed settings and about the pilot build were not repeated.
- Findings 6, 7, 10 to 20 were not reproduced again after the first pass. For 8, only the time of deep names was measured again.
- The complete test suite was not run. In the fifth pass the tests on programs (20), on the pilot documents and moved bases (52) and on ignored directories passed.

## Verdict

Of 33 findings, none is critical or high. Ten are corrected completely: 1, 2 (with a current Git), 4, 5, 21, 23, 24, 25, 27 and 29. Open or partly open are:

- **Medium, 2, both only with an old Git and both documented:** 3 (older than 2.45) and 26 (older than 2.31).
- **Low, 8:** 6 to 13.
- **Information, 13:** 14 to 20, 22, 28, and 30 to 33.

**Approved for the pilot, with Git 2.31 or later, and 2.45 or later recommended.** The statement that stopped the build in the fourth pass is corrected: the pilot guides now name the Git version and what an older Git can start. In the fifth pass no false sentence was found in the pilot guides about Git versions, programs, hooks, the index or memory.

No open finding gives a wrong answer or a false independence, or starts a program of the repository in the pilot's tools with a current Git, as far as these passes could see. The open findings can wait for a later version.

This verdict is for this commit only. A commit that changes code needs its own check.

The [sixth pass](#sixth-pass-installer-hook-check-and-companion) and the [correction of 2026-12-27](#correction-of-2026-12-27) came after this verdict and limit it.

## Sixth pass: installer, `hook-check` and companion

- **Who:** a model agent (Claude Opus 5.6) that wrote none of the code. Not a human review and not a proof.
- **Range:** `1b9e15c9157efe97f269378991a84a42f20d28de` to `2c6bdc8d`. The five Python files that carry `hook-check` are the same bytes in the packaged build (tree digest `4df4c43e...26a4`).
- **This build ships no hook and no companion.** `hook-check` is in the package, but nothing calls it by itself. The findings about it matter for a later build.

**Read completely:** `install.sh` (all 340 lines, not only the difference), the packaged `launch`, `notify-hook.sh`, `hooks.json`, the manifest and README of the companion, the laboratory hook, `plugin_hook_check.py`, `plugin_notices.py`, `plugin_notice_checks.py`, `git_place.py`, `git_textual_merge.py`, `git_analysis_env.py`, `view_forward.py`, `view_hooks.py`, `view_inbox.py`, `view_ingest.py`, and `scripts/check_notices_release.py`.

**Read in part:** `git_process.py` (everything but its start), `plugin_registry.py` (reading and checking of the registry), `view_serve.py` (tokens, owner files, runtime directory), `view_cli.py`, `plugin_cli.py`, `build_native_plugin.py` (companion part), `spec094_measure.py` (how a session is started, environment, places, preflight, latency; not the statistics or the ledger).

**Not read, only loaded:** `view_loom.py`, `view_model.py`, `view_store.py`, `host_registry.py`, `plugin_data.py`.

**Run (macOS arm64, Git 2.54.0, synthetic repositories, isolated homes):**

- **Installer, quoting:** 528 runs with 22 hostile values for `--ref`, `--marketplace` and `--host`, under the macOS `sh` and `dash`. Nothing was executed, and each accepted value arrived as one unchanged argument.
- **Installer, environment:** 16 hostile variables, among them `IFS`, `ENV`, `BASH_ENV`, `CDPATH`, `PS4` and `HOME`. One, `GREP_OPTIONS`, made it refuse; the others changed nothing.
- **Installer, partial failure:** a failure at each of the six host calls gave exit 2, or 3 for the companion, with a true message. 536 cut versions of the script ran no changed command (see 40).
- **Installer with the real Claude Code 2.1.358, native commands only:** a pinned release does not change into another one; a missing tag installs nothing; a home with a space, a quote and `$(...)` works; exported `GIT_*` variables change nothing. A prepared repository as current directory, with its own marketplace, settings and Git address rewriting, did not change what was installed.
- **Installer, printed `chmod` command:** correct for six hostile paths.
- **`hook-check`, where it answers:** silent for an unregistered repository, a link, a missing directory, a nested repository and a `.git` file that names another repository. A log of all file calls shows what it touches there (see 35).
- **`hook-check`, programs:** about 30 program settings, hook files, a transport helper and a missing object started nothing. Prepared Python files in the current directory were not loaded. A relative `PATH` does start a program (see 34).
- **`hook-check`, limits:** a Git that hangs, ignores `TERM`, floods its output or fills the temporary directory ended in at most 2.4 s and left no process of its own. Named pipes in ten places and 15,000 directories did not hold it longer. After `KILL` a temporary directory and the child stay, as documented.
- **What reaches a model:** only the fixed notice with 12 digits of a commit id. Twenty-eight other command forms and a branch name with instructions put nothing into it. The wrapper rejected a decision to allow, an extra member, an escape, 601 characters, two lines and a zero byte.
- **Wrapper:** hostile `HOME`, `AGENT_BRAID_HOME`, `CLAUDE_PLUGIN_ROOT` and handler names were silent with exit 0. A child that never stops was ended after 4.1 s.
- **Inbox events, with a stand-in for the viewer:** only the closed fields left, only to `127.0.0.1` and not through a proxy. An unregistered repository sent nothing. The token was not in the record. A token file that others can read, a redirect and a silent server were handled.
- **Release check:** it accepts this build as `none` and refused four changed builds, with a hook, a link, a hidden directory and a manifest with hooks.
- **Tests:** ten modules passed (320 tests). In `test_check_notices_release`, 18 failures and 1 error came with a temporary directory inside the home, a place that the measurement script refuses on purpose. It was not repeated elsewhere, so it does not count as passed.
- **Changes made on purpose:** 6 of 7 made a test fail (see 37).

**New findings:**

| | Severity | Finding | State |
|---|---|---|---|
| 34 | low | With a relative or empty entry in `PATH`, the analysis tools, `hook-check` and the launcher start a program that the repository carries, also after a plain clone (run: 43 starts in one `analyze-work`). With an absolute `PATH` nothing started. Every `git` typed there starts the same file | Open. Keep only absolute entries; until then say it in the administrator guide |
| 35 | information | `hook-check` opens two link files and lists the directories of a repository that is not registered, when a registered root is a worktree of it. Nothing comes out. A comment says otherwise (run) | Open. Correct the comment; compare the place first |
| 36 | low | The exchange of finding 6 also works against `hook-check`: 7 of 80 attempts gave 12 digits of a commit id of another repository (run) | Open, together with 6 |
| 37 | information | The test for reads outside the workspace does not see metadata or directory listings (run) | Open |
| 38 | information | The checks for a private place see mode bits only, not an access list of macOS, and only three places of the plugin (run) | Open |
| 39 | information | The installer compares the version only for a `--ref` that begins with `agent-braid--v`; following the branch can go back to an older version with exit 0 (run) | Open. The pilot guide uses the checked form |
| 40 | information | A download that is cut in the pipe form can end with exit 0 and nothing installed (run) | Open. The pilot guide does not use the pipe |

**Not checked in this pass:** Linux (only `dash` on macOS), any other Git, real sessions, Codex and OpenCode (only simulated commands), files of another owner, network disks, the real download from GitHub, and the correction of finding 9, which changes code and needs its own check.

**Verdict of the sixth pass:** approved for the pilot, for this part and this commit only. The sentence of the verdict that no open finding starts a program of the repository with a current Git needs the addition: "with a `PATH` that has only absolute entries".

## Correction of 2026-12-27

The independent judges of the gate refuted the build of `2c6bdc8d`, and an audit of the written acceptance then found wrong answers. The
verdict above says that no open finding gives a wrong answer or a false independence. That is false for that build:

- **Finding 22 is high as a wrong answer, not information** (severity of the audit). With `ignore = all` in a committed `.gitmodules`, two
  branches that both move the same submodule and add one file each were `independent-candidate` (run on the packaged server). The replay behind
  `analyze` and `prepare` had the same fault. The pairs that the second pass tried did not show it.
- **Two more false `independent-candidate` that no pass had found** (run): a pair whose own merge was not available while the base had renamed a
  directory (high), and a branch name that a tag or another ref also has (medium).
- **Finding 9 is more than new dates.** `git diff` also holds the lock of the index meanwhile, so a `git add` of the user can fail.

- **One finding of an earlier review was left out of the 33: the release is not signed.** The tag says which package you get, so whoever controls the
  repository on GitHub could change it. The review of 2026-12-26 rated it medium. No reason was recorded for leaving it out, so it stays medium and open. What
  limits it: compare the commit of the package with the one that the release page names.

The build of `2c6bdc8d` was not published. alpha.9, which was already withdrawn, was not tried for these three. The passes above stay as
they were written, and this section holds where they differ. The corrections are in section 18 of the
[path rules](analyzer-path-rule-set-20261224.md); the build that has them needs its own pass.

## Seventh pass: `2c6bdc8d` to `dae9381b`

Independent model agents (Claude Opus 5.6) that did not write the code. This is not a human review and not a proof.

**Git analysis, approved.** Read completely: the difference of the adapter, the analysis environment, the reasons and the server router, and the current text of the modules
that they use. Run on macOS arm64 with Git 2.54.0 and synthetic repositories:

- About 27 settings that name a program or change what Git does, and hook files, with a submodule, a linked worktree and three forms of index: nothing started. The same
  repository started four markers under plain `git status` and `git diff`.
- No file in `.git` or in the working tree changed, except the date of a shared index file, which is documented.
- Twelve hostile forms of the index (a pipe, a directory, a link, 513 MB, a false header, a cut file) were refused or gave `unknown`.
- 138 independent pairs of 296 random histories merged cleanly in three orders. This search is weak: it also found nothing on `2c6bdc8d`. The project's own cases carry that point.

**Installer, launcher, registry, telemetry, build, workflows and runbook, approved.** Among the runs: 1,945 cut lengths of the installer, of which none ran a command that
changes a host; 5,568 printed lines to run again, with nothing injected; a hard stop at every file operation of the registry, after which the registry was the old or the new
one; the package of `dae9381b` with `.` in `PATH` inside a repository with five programs of its own, of which none started; the tests that `hook-check` reads nothing outside a
registered workspace.

**State of the earlier findings.** Closed (run): 9 and 22, and 34 for the packaged plugin. Wider: 8, see 43. Partly corrected: 40 (a cut download installs nothing, but can still end with
exit 0). Documented: 39. Open, run again: 6 (1 of 144 attempts), 7, 16 and 20. The others did not change.

| | Severity | Finding | State |
|---|---|---|---|
| 41 | **high** | `agent-braid tooling install`, the standalone installation without the plugin, configured `python -m agent_braid`. Python looks in the current directory first, so a clone with a directory `agent_braid` ran its own code when the host started the server there (run). Also in alpha.9. **The packaged plugin is not affected:** `launch` uses `-I` | Corrected in #2096 with `-E -P`. An entry that exists changes with `agent-braid tooling update` |
| 42 | low | A tag of a remote named like a full commit id made every analysis of that commit refuse (run). New since `2c6bdc8d`. Never a wrong answer | Corrected in #2096 |
| 43 | low | A cancelled or late call went on through all pairs once the base had been asked: 12.0 s more for 66 large pairs (run) | Corrected in #2096. The time that a large request needs stays |
| 44 | low | The rest of 34: `install.sh` and the Python installation still started programs of the current directory with a relative or empty entry in `PATH` (run) | Corrected in #2096 |
| 45 | information | The script that measures the time to a first answer did not end when its shell ended, and did not check its values itself (run). It is not in the package | Corrected in #2091 |
| 46 | information | `SECURITY.md` named Git 2.31 for `analyze` and `prepare` too, which need 2.45 | Corrected in #2096 |
| 47 | information | No test held the check that the index is a regular file (run) | Corrected in #2096 |
| 48 | information | After a stop at one moment only `registry.json.earlier` is left, and `doctor` does not name it (run). No data is lost, and the plugin document names the file | Open |

**Found while the corrections were reviewed.** Two reviews of #2096, with a check of each finding, and the judgement of the written acceptance lines. All were run on macOS arm64.

| | Severity | Finding | State |
|---|---|---|---|
| 49 | medium | An installation of 41 that exists kept the old entry after the documented update of the package, and `doctor` said nothing (run on the three hosts) | Corrected in #2096: `doctor` says `outdated` and names the next step, and [INSTALL.md](../../tooling/INSTALL.md) says to run `tooling update` |
| 50 | medium | `analyze-git` on the command line gave a false `independent-candidate` when `core.worktree` of the repository named a directory below it with a copy of a file (run). The plugin refused that repository | Corrected in #2096: refused in the adapter too. The first form of the correction made four ownership commands fail from a directory below; that was found in review and corrected before the merge |
| 51 | low | With `-P` alone, an empty or relative entry of `PYTHONPATH` still named the current directory (run) | Corrected in #2096 with `-E` |
| 52 | low | The rest of 44: `analyze` and `prepare` of the servers that start without the command line, and two private environments, still used a relative entry of `PATH` (run) | Corrected in #2096 |
| 53 | low | The rest of 42: a tag named like the commit of the base blocked a worktree source, and a file named like a commit id of the request refused the call (run). Never a wrong answer | Corrected in #2096 |
| 54 | low | The wrapper of the notices companion, which this release does not have, started `id` and `ls` of the current directory with a relative entry of `PATH` (run) | Corrected in #2096 |
| 55 | information | In a declaration for the ownership commands, `base: {"ref": "x"}` takes the tag without a word when `x` is also a branch (run). The plugin does not offer these commands | Open |

**Not checked:** Linux, Windows, any other Git, a real session, a real download, the workflows on GitHub, a full disk during the copy of the index, and several calls at once with
large indexes.

**Verdict of the seventh pass:** approved for the pilot plugin at `dae9381b`. No finding of medium or higher is open in what it read. The correction of 41 to 44 changes code, so the
build that has it needs its own check.

## Eighth pass: `dae9381b` to `10c36e9f`, and the package

Independent model agents (Claude Opus 5.6) that did not write the code. This is not a human review and not a proof.

**The difference, approved.** The two packages differ only in the nine changed modules, their compiled files, the metadata, the inventories and the source archive, and every one equals the
source commit. Run on the packaged server on macOS arm64 with Git 2.54.0: names, files and refs like commit ids; six hostile values of `PATH` in directories full of planted programs; a
cancellation at seven moments; a redirected working tree. 1,275 random pairs gave the same classes as the build before; 359 independent pairs merged cleanly to one tree in all six orders. That search
is weak evidence. Taking back each of seven corrections made a test fail.

**The package as a whole, approved for what the gate names.** Among the runs:

- `launch` in 20 hostile environments, inside a repository with planted modules and programs: nothing planted ran.
- About 45 settings that name a program, 14 hook files, filters and a submodule, in registration, diagnosis and the three analyses: nothing started and no file of the repository changed.
- After the one-step registration `execute` is not offered and is refused. With the runtime turned on it is refused without a grant and with a changed plan.
- 24 forms of a repository that points to another one with marked names: no marked name came out of registration, analysis, `doctor` or `hook-check`.
- `hook-check` can be started by hand in this variant, and nothing in the package calls it. For a directory that is not registered it opened no file and started no program.
- 342 cut lengths of the installer ran no command that changes a host. 60 hard stops during a change of the registry left the old or the new file.
- The real deletion (`delete-data`) ran in synthetic homes, in the check of the findings and in the qualification. `telemetry purge` and `system-one purge` were only read in this pass.

| | Severity | Finding | State |
|---|---|---|---|
| 56 | low | Two variables of OpenTelemetry stop the server at its start, with the cause in the log of the host: `OTEL_PROPAGATORS` with a propagator that is not in the package, such as `b3`, and `OTEL_PYTHON_TRACER_PROVIDER`. `doctor` says `ok` (run). Also in alpha.9. Nothing is sent, run or lost. After the publication: Claude Code 2.1.358 did not pass the two variables to the server, in `claude mcp list` and not tried in a session | Open. The [administrator guide](../../pilot/ADMIN_GUIDE.md) and the release notes say it. Remove the variables before the server loads its library |
| 57 | low | `doctor` shows the version of Git and says `ok` also below 2.31, which the guide says not to use (run with a stand-in). It weakens the documents that close 26 | Open. The administrator guide says it. Make it a problem in `doctor` |
| 58 | low | The administrator guide said that every file that Agent Braid did not write blocks the deletion. Inside one analysis directory of the results every file counts as a result and is deleted after the question (run) | Corrected in #2091, in the administrator guide and in the data note, which had the same sentence. `NATIVE_PLUGINS.md` had it right |
| 59 | information | A revision with a zero byte gives an internal error and not a refusal (run) | Open |
| 60 | information | `doctor` of the standalone installation does not see an old entry that somebody wrote by hand with `-m` joined to another option (run) | Open. The installer never wrote one |
| 61 | information | Four helpers for synthetic repositories and laboratories keep a relative entry of `PATH` (two run, two read). No command of the plugin reaches them | Open |

**Open after eight passes.** Critical and high: none. Medium: three. Two need an old Git (3, below 2.45; 26, below 2.31, closed only by the documents), and the release is not signed. Low: ten
(6, 7, 8, 10, 11, 12, 13, 36, 56 and 57). The rest are notes.

**Not checked:** Linux at run time in this pass, any other real Git, a real session, a real download, the activity viewer, known vulnerabilities of the bundled libraries, and most of the commits since
alpha.9 line by line.

**Verdict of the eighth pass:** approved for the pilot plugin at `10c36e9f`, with the three medium findings named above in the texts of the release.

## Note of 2026-12-29 on findings 6, 7, 8 and 36

Corrected after alpha.10, so the published package does not have it. The rows above stay as they were written. What changed, the measurements and what stays
open are in section 19 of the [path rules](analyzer-path-rule-set-20261224.md).

- **6 and 36, corrected in part.** The place is checked again before an answer is given or sent. An exchange of `.git` or of the checkout gave no foreign
  answer. One of a directory above the checkout that a new entry in it follows still did (1 of 60 attempts), and one inside the Git directory is not seen. The checked
  directories are not given to Git, as the row proposed: Git opens a path in `GIT_DIR` by its name each time as well, so that would not help.
- **7, corrected with a limit on size.** A file above 8 MB gives `unknown` or an unavailable merge, with the reason. No limit on memory was set, because macOS has none
  for a process that would do it.
- **8, corrected.** The comparison no longer visits every pair of spellings, and a call can be cancelled in it. The same holds for the loop over files with one
  last name that the correction of 7 added to the merge as text; its first version compared each file with all the others and could not be cancelled. No new limit on entries was set. A list of very
  deep names still takes its time.

## Note of 2026-12-29 on findings 3, 10, 11, 13, 17, 26, 32, 56, 57 and 59

Corrected in the source after alpha.10, so the published package does not have it; 32 is only about sentences. The rows above stay as they were written.

- **3 and 26 (medium), #2099.** A Git older than 2.31 is refused by the analyses, the hook check, `register` and `setup`. With a Git older than 2.45.1, `analyze` and
  `prepare` refuse a partial clone, and a repository whose settings Git does not show; `analyze-work` allows no transport. Left: `check-ownership`, `audit-isolation` and
  the module of `prototype-git`, when a script calls it directly, keep their own environment.
- **10, 11 and 13 (low), #2106.** `delete-data` deletes relative to an open directory and compares each entry with what it listed. The consent is read again before each
  write. The setup skill asks for quoting of every path; no model was run with it.
- **17 (information), #2106.** `delete-data` names the temporary directories that a killed analysis left. It deletes them only when no analysis can still be using them, and says why it keeps the others.
- **32 (information), #2091.** Both sentences are corrected, in the data note and in the plugin document.
- **56 and 57 (low), #2098.** The servers remove the `OTEL_*` variables of their own process. `doctor` fails for a Git below 2.31 or without a readable version.
- **59 (information), #2099.** A revision with a zero byte is refused.

## Note of 2026-12-29 on the unsigned release

Changed after alpha.10, so the published package does not have it. **The finding stays open and medium** until the workflow has run on `develop` and somebody who did not
write the change says whether it closes it. What changed:

- `plugin-build.yml` attests, on `develop` only, the source archive and an inventory with every file of the tag, its `README.md` included.
- A user can [check a release](../../tooling/NATIVE_PLUGINS.md#check-a-release-before-you-install-it), and the [runbook](../../tooling/RELEASE_RUNBOOK.md) stops before the tag when the files have no attestation.

What it leaves: there is no signature of the owner, whoever controls the repository can have other files attested from another commit, and the hosts read `plugin-dist` and
the tag without verifying anything. No attestation has been made yet: the tests use a stand-in for `gh`.

**Later on 2026-12-29.** The workflow has run on `develop` and made its first attestations. Somebody who did not write the change, a model and not a person, [judged them](release-origin-judgement-20261229.md):
the finding closes only on conditions C1 to C3, which need an attested release, three settings of the owner and a checked `plugin-dist`. The runbook has the steps for them now. No attested release exists
and no setting is made, so **the finding stays open and medium.**
