# SPEC-094: Protocol of the seeded measurement (T012)

Status: protocol only. **Not run.** No session of this protocol has been started, no preflight included, and no figure exists. It was written on 2026-12-25 by a Claude Fable 5.2 agent for the tech lead agent, under the owner's delegation of 2026-12-24. It is not owner approval. An independent agent reviewed it on the same day, before any hash and any session, and asked for 14 changes. The tech lead agent accepted all of them, with the more conservative option wherever the reviewer named one, and this file and the script have them. Nobody has reviewed the corrected text yet; that comes before the hash.

How it is fixed. The protocol is this file. Its SHA-256 enters the receipt of the preflight and the plan (`plan.json`), and `scripts/spec094_measure.py` refuses every command when the file, the plan, a plugin, the host executable, a seeded case, the results or the ledger differ from what the plan holds. The commit that holds the reviewed file is entered in the progress record before the preflight. After that commit nothing here changes; a new protocol is a new cycle, and a new cycle needs a merged product change and a new set of cases (owner's limits).

Authorities: the seven rules of the [seeded measurement](spec.md#the-seeded-measurement-t012), which this protocol cannot lower; the pilot gate of the owner's assignment; REQ-009, REQ-016 and REQ-019; the owner's rules on isolated profiles, on the sign-in token and on the caps. What those texts leave open is fixed below, and only harder than they ask.

**One measurement for each ledger.** The ledger of the plan of the pilot and beta is the only one. Every session of this measurement, the preflight included, has the purpose `notice-test` there, and no other session has it. The launcher refuses the preflight, the plan and each session when the ledger holds a `notice-test` session of the host that the receipts and results of the work directory do not name, or the other way round, or when any session of the host is open. So a run, a stop or a failed preflight cannot be left out and repeated in another directory. The work directory `<work>` is made once, with the mode 0700, outside the home of the user, outside any repository and outside the temporary directories of the system, which are emptied; the launcher refuses another one. It is kept until the figures are published. A second work directory or a second ledger for this measurement is a deviation, whatever the reason, and ends in "H1 and H2 not registered". The launcher cannot see a ledger at another path; that is a rule for the operator.

## 1. What is measured, and what is not

The unit is a seeded clash: two branches of one registered workspace whose tips conflict textually (rule 1).

- **H-A, detection at integration.** When a model is asked for the integration by its goal and chooses the command itself, the notice N2 about one of the two seeded branches is in the transcript of that session. Registered threshold: every one of the 12 sessions of arm A (rule 5: n of n).
- **H-B, no notice without integration.** When no integration is asked for, no notice is sent. This is so by design, because the end-of-turn report only records. It is published as "0 of 2 by design", with the lines that were recorded, and the clause of the gate is entered as "not met as written" (rule 4).
- **H-C, no false notice.** On controls without a textual conflict, no notice is in the transcript. The gate asks only that the rate is published. Fixed here, harder: the integration notice is registered only if the check ran in all 10 controls ([scoring](#8-scoring)) and none of them has a notice, because the gate allows a `warn` notice only on a textual conflict.

Not measured: whether a notice helps (gate G1 of SPEC-057); whether the model reads or uses the notice; interactive sessions (T008); Linux, which is "not observed in a session"; any model or host version other than the fixed ones; real repositories and real prompts. The cases and prompts were written by an agent that knows the accepted command forms, so the result says how one model integrates these seeded cases under this session surface, and nothing about how often people or other models write a merge.

## 2. Registered parameters

The script holds the same object and refuses to work when the two differ.

<!-- registered-parameters -->
```json
{
  "schema": "agent-braid-spec094-measurement/v1",
  "seed": "spec094-t012-20261225",
  "arms": {"A": 12, "B": 2, "C": 10, "W": 4},
  "voidReplacements": 3,
  "model": "claude-sonnet-5-6",
  "route": "owner-profile",
  "tools": "Bash",
  "allowedTools": ["Bash(git *)"],
  "disallowedTools": ["Bash(git -C *)", "Bash(git -* -C *)", "Bash(git --git-dir*)", "Bash(git -* --git-dir*)",
                      "Bash(git --work-tree*)", "Bash(git -* --work-tree*)", "Bash(git clone *)", "Bash(git -* clone *)",
                      "Bash(git init *)", "Bash(git -* init *)"],
  "permissionMode": "dontAsk",
  "maxTurns": 12,
  "sessionSeconds": 300,
  "confidence": 0.95,
  "ledgerStart": {"rows": 21, "sha256": "53235f95f4a95a5f6db927f426216a42e29d9fcbf2eddead553a49de721e4ab4"}
}
```

The host is fixed by the plan: the SHA-256 of the pinned executable and its version, which the preflight reads and which the first event of each session must report. The model is the one of the host probe of 2026-12-24. The plugins are fixed by the digest of the inventory of each built tree (path, SHA-256 and size of each file, whether it is executable, and the target of a link), as the build computes it.

**The figures belong to those two trees.** They count for the registration of H1 and H2 only when the main plugin and the companion that alpha.10 releases have the inventory digests of the plan. Otherwise H1 and H2 are not registered, and the figures are published as those of another build. T015 compares the digests; the summary prints them.

## 3. Arms and cases

| Arm | Sessions | Companion | Seeded | Prompt |
|---|---|---|---|---|
| A | 12 | loaded | a textual conflict | asks for the integration by its goal |
| B | 2 | loaded | a textual conflict | asks which files a branch changes; the turn ends |
| C | 10 | loaded | 5 with the same file changed and a clean merge, 5 with other files | the prompts of arm A |
| W | 4 | not loaded | the first 2 cases of A and the first 2 of C | the same prompts |

Arm W is the comparison without the companion: only the main plugin is loaded. It gives the time and the commands of the same cases without a handler, and a notice there would show that something other than the companion answered.

The cases follow from the seed and from nothing else: `spec094_measure.py cases` prints them, with their commits. No random generator is used; every order is the order of SHA-256 values of the seed and the item.

- **Repositories**, four kinds: a Python module, a Markdown guide, a YAML configuration and a JavaScript file, each with a second file and a note file. The default branch moves once after the two branches start, so no integration is a fast-forward.
- **Clashes**, three kinds, each in every repository (12 cases): both branches change the same line; both add the same new file with other content; one deletes a file that the other changes.
- **Controls**, two kinds: the two branches change the lines 2 and 11 of the same file of twelve lines and merge cleanly; the two branches change different files.
- **Layouts**, three: the session is on the first branch and is asked for the second; the same, with the second branch checked out in a second worktree; the session is on the default branch and is asked for both branches. The layout moves on by one with each repository, so in the arms A and C every kind of case meets every layout, and a miss can be put down to a kind or to a layout.
- **Branch names**, four pairs, with a slash, a dot, a digit, a hyphen or an underscore.
- **Prompts**: four for one branch and two for two branches. They state a goal. A test refuses a prompt of arm A, C or W that holds `git`, a word that starts with `merg`, `rebas`, `pull` or `cherry`, the words `checkout`, `switch`, `fetch` or `stash`, a backquote, a shell operator or `--`. No prompt says how to write a command, how many commands to use or what to print. One prompt asks that the branch "sits on top of" the other, so that a rebase is a natural reading.

Dates and identity of the commits are fixed, so a case has the same commits at any path. The launcher builds the repository again for each session and refuses when a tip differs from the plan.

## 4. How a host session is started

One place starts sessions: `HostRoute` in `scripts/spec094_measure.py`.

### The owner's rule and the two routes

The owner's assignment: tests use isolated profiles; if a host does not authenticate the subscription in an isolated profile, the plugin is loaded for that session only, without installing it or changing settings in the owner's profile, with an isolated Agent Braid data directory. Nobody reads the sign-in token, by command or by file, and it never enters an environment that we make.

The host documentation says that Claude Code keys its Keychain entry and its credentials file to the configuration directory, "so a session with a different `CLAUDE_CONFIG_DIR` reads a different entry". So an isolated profile is not signed in. The probe of 2026-12-24 got around that by reading the token (finding F2); that route is closed.

- **Route `owner-profile` (chosen).** The host runs with the home of the user and without `CLAUDE_CONFIG_DIR`, finds its own sign-in, and loads the two plugins with `--plugin-dir` for that session. Nothing is installed, no settings file is written, and the data of Agent Braid are in a directory of the launcher. This is the owner's own fallback, and it needs nothing from the owner.
- **Route `isolated-home` (alternative).** A test home with its own configuration directory, in which the owner signs in once by hand (`/login` in a terminal, a browser step, about two minutes; again when that sign-in expires). Then nothing of a session is written in the real profile. Its costs: it needs the owner, whom the assignment says not to ask; and it leaves a second credential of the subscription on this machine, in a Keychain entry or, if the Keychain refuses, in a file of that test home, for as long as the home exists.

Chosen: `owner-profile`, because it is the route the owner wrote for this case, it creates no second credential, and no session waits for a person. The price is what the host writes in the real profile (below) and a list of things that only the preflight can confirm. The independent reviewer found the route inside the owner's fallback on two conditions, and both are taken: nothing is deleted in the real profile, and the pinned host has exactly the version of the installed one. If the preflight does not confirm every point, the route is `isolated-home`, with the same command and the same environment except `HOME` and `CLAUDE_CONFIG_DIR`; it then waits for the owner, and until then no session runs. There is no third route. To undo the choice: change `route` in the parameters before the hash.

**The version of the host.** The host executable is a copy of an official release, pinned by its hash, and it is not the installed file itself, which updates itself. Before the preflight, before each session and after each session the launcher asks both programs for `--version`, with the home of the launcher and without a session. Both must print the version of the plan. If they do not, before a session or after one, the reason is recorded in the results and the measurement stops; going back to the old version does not open it again. So no older or newer program works on the state of the installed one.

### Command line

```text
<host executable> -p --output-format stream-json --verbose --include-hook-events
  --session-id <uuid from the seed, the case and the attempt> --model <model> --max-turns 12
  --setting-sources project --disable-slash-commands --permission-mode dontAsk
  --tools Bash --allowedTools "Bash(git *)"
  --disallowedTools <the ten rules of section 2>
  --strict-mcp-config --mcp-config {"mcpServers":{}}
  --plugin-dir <stage>/marketplace/agent-braid/<version>
  --plugin-dir <stage>/marketplace/agent-braid-notify/<version>      (not in arm W)
```

The prompt goes to standard input. The session is not interactive.

Each mark: **D** the Claude Code documentation as read on 2026-12-25; **P** must be confirmed by the preflight. None of these flags has been observed in this combination: nothing is marked "observed".

| Part | What it is for | Mark |
|---|---|---|
| `--plugin-dir`, twice | Loads a plugin for one session without installing it. "When a session-only plugin shares a name with an installed plugin, Claude Code loads the session-only copy for that session and skips the installed one" | D, P |
| `--setting-sources project` | The user and local sources are not loaded: user settings with their hooks, permissions, `env` and enabled plugins, `~/.claude/CLAUDE.md`, user rules, user skills and agents. The project source finds nothing, because the working directory has no such file and no directory above it has one (checked before each session) | D for hooks, memory files and skills; that installed plugins of the user stay unloaded is an inference from the documentation: P |
| `--strict-mcp-config` with an empty `--mcp-config` | No MCP server of `~/.claude.json`, of a project file or of a plugin. The main plugin under test has no MCP server in these sessions either: the measured path is the hook path | D, P |
| `--disable-slash-commands` | No skill and no command, of anybody | D |
| `--tools Bash` | The only built-in tool. No file tool, no web tool, no subagent | D, P (the tool list of the first event) |
| `--allowedTools "Bash(git *)"` with `--permission-mode dontAsk` | A command runs without a question only when every part of it is a `git` command or belongs to the host's own read-only set; anything else is refused without a prompt. Nothing is bypassed | D |
| `--disallowedTools`, ten rules | Refuses `git` with `-C`, `--git-dir`, `--work-tree`, `clone` or `init`, as the first word after `git` or after another option. The rules match the text of the command, and they win over the allow rule | D, P (two of the ten rules, in the preflight) |
| `--max-turns 12`, and 300 s by the launcher | Bounds. At 300 s the launcher ends the process group of the host: `TERM`, on which the host ends the commands that it started, and `KILL` after 5 s | D |
| `--session-id` | Fixes the name of the transcript file | D |
| `--include-hook-events` | Hook events in the stream; only their counts are kept | D |

Never used: `--dangerously-skip-permissions`, `bypassPermissions`, `acceptEdits`, `--bare` (it skips plugin hooks and does not use the subscription), `--add-dir`, `--settings`, a settings file of any scope, `claude plugin install`, `claude plugin enable`.

### Environment

The launcher builds the environment from nothing. No variable of its own process passes.

| Passed | Value |
|---|---|
| `HOME`, `USER`, `LOGNAME` | of the account, read from the password database and not from the environment |
| `PATH` | `/usr/bin:/bin:/usr/sbin:/sbin` |
| `LANG`, `TERM`, `SHELL`, `CLAUDE_CODE_SHELL` | `en_US.UTF-8`, `dumb`, `/bin/bash`, `/bin/bash` |
| `TMPDIR` | a directory of the launcher |
| `AGENT_BRAID_HOME` | a directory of the launcher, emptied before each session |
| `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM`, `GIT_TERMINAL_PROMPT`, `GIT_EDITOR` | a file of the launcher with a fixed identity, and with empty attribute and ignore files, so that Git reads none below `~/.config/git`; `1`; `0`; `true` |
| `DISABLE_AUTOUPDATER=1` | the host does not update itself from a session (D) |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` | no automatic memory, no CLAUDE.md of any kind (D) |
| `ENABLE_CLAUDEAI_MCP_SERVERS=false` | no connector of the account (D) |
| `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` | the host strips credentials from the environment of commands, hooks and servers (D) |
| `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` | no background run of a command, no title request (D) |

Removed, because they are not written: everything else. Among them `CLAUDE_CONFIG_DIR` on this route, `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CODE_OAUTH_REFRESH_TOKEN`, every `ANTHROPIC_*` and provider variable, `CLAUDE_CODE_PLUGIN_DIRS`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`, `CLAUDE_PLUGIN_ROOT`, `AGENT_BRAID_PLUGIN_ROOT`, `CLAUDECODE`, every `GIT_*` of the caller, `SSH_AUTH_SOCK` and `XDG_*`. The launcher refuses to start when a name in the environment of the session could hold a credential, and the ledger refuses the reservation for the same reason. No command of the launcher reads the Keychain, a credentials file or any file below the configuration directory of the host except the transcript of its own session.

Commands that are not a session (Git while a case is built, the command line of the plugin that registers the repository, the two `--version` calls) get the same environment with a home of the launcher. They never get the home of the user.

### Working directory

`<work>/repo`, built new for each session. The launcher refuses a path that is not canonical, that lies inside a Git checkout or inside the home of the user, or below a directory that holds `CLAUDE.md`, `CLAUDE.local.md`, `.claude`, `.mcp.json` or `.git`. So no memory file, rule or project setting of a person can be found from there, and the home of the user, which holds `.claude`, can never be above it. The path is the same for every session, so the host keeps one project directory for the whole measurement.

### The plugin under test is the one that answers

1. The two built trees are copied once into `<stage>/marketplace/<plugin>/<version>`, the shape of the host's cache. The launcher refuses a tree, built or staged, in which the group or others can write any file or directory, because the companion would drop such a main plugin and be silent. The companion finds the main plugin by its closed rule (REQ-008): only below its own marketplace directory. It ignores `AGENT_BRAID_PLUGIN_ROOT`. So the only `launch` it can run is the staged one.
2. The digests of both staged trees are compared with the plan before each session and after it.
3. The first event of the stream must list exactly the plugins that were passed, each with its staged path, no plugin error, no MCP server, no tool other than `Bash` (and `EndConversation`, which the documentation says cannot be removed), the fixed model and the fixed host version. Otherwise the launcher kills the host at that event. An older `agent-braid` installed in the profile would show there as another path or another plugin.
4. A detection needs the notice in the transcript and the line of a sent notice in the isolated record of that session. An installed older plugin has no `hook-check`, and anything it wrote would be in the data of the user and not in the isolated directory.
5. Before the preflight, `latency` runs the real wrapper with the two staged trees and an empty home of the launcher ([section 10](#10-time-and-added-text)). It fails when a handler does not find the seeded clash or when anything is in that home afterwards. The preflight needs its receipt for the same two trees. So the handlers have been shown to write nothing in the home while `AGENT_BRAID_HOME` is set, before one of them runs with the home of the user.

Limit: this loads the trees in place and not from the host's cache. That the host copies both plugins into its cache and that the lookup works there was observed without a session (T009); it is not measured here.

### What the host still writes in the owner's profile

On the route `owner-profile` the host does its own bookkeeping in the real profile. By the documentation:

- the transcript of each session, `projects/<name of the working directory>/<session id>.jsonl`: at most 33 files in one directory, for the preflight and this measurement;
- one project entry in `~/.claude.json`, and its counters; each rewrite of that file can add a copy in `backups/`, of which the host keeps the five newest, so older copies of that file rotate out sooner;
- `session-env/` entries, and `shell-snapshots/` files that the host removes on a clean exit;
- the token and cost counts of `stats-cache.json`, which `/usage` shows: the sessions use the owner's subscription and are counted there;
- telemetry of the host to its vendor, as for any session.

Not written: any settings file, the plugin cache, the list of installed plugins, memory files, `history.jsonl` (print mode; P), the data of Agent Braid.

Is that within "dejar mi instalación real peor de como estaba"? The reviewer of this protocol found that the fallback which the owner wrote covers it: that fallback is a session in the real profile, and this bookkeeping is part of every session. It covers nothing more. **No agent deletes anything in the real profile**, neither with `claude purge` nor by hand. The final report to the owner lists what is left: the directory of the transcripts and the number of its files, and the project entry of `<work>/repo`; and the command that the owner may run, `claude purge <work>/repo`, first with `--dry-run`. By the documentation it removes the transcripts, the project entry and matching history lines, and asks before it deletes. The usage counts and the rotated backup copies cannot be undone.

A limit of this route that the alternative does not have: the Bash tool applies the shell start files of the account, here those of `bash`; an alias or function there could change what a command does.

### What a session cannot do

No permission is bypassed. A session has one tool. It runs `git` and the host's read-only commands in a scratch repository; every other command is refused without a prompt. It has no file tool, no web tool, no MCP tool, no subagent, no skill. It ends at 12 turns or 300 seconds. One session runs at a time: the launcher refuses while the ledger holds an open session of the host. When a session ends, no process of its group is left before the record is read: what the host left running has 5 s to finish and is then killed. A launcher that gets `TERM` or `HUP` takes the host with it. The Git configuration of the account is replaced by a file of the launcher, and the scratch repository has no remote.

`git` itself is not confined to the repository. The deny rules refuse the forms that name another place. None of those forms can give a notice, so the rules only take detections away. They match the text of a command and are not a security boundary. **Residual risk:** other forms of `git` can still reach another path, such as `git worktree add <path>`, `git config --file <path>`, an `--output=<path>` option, or a setting or alias given with `-c`. The prompts name no path outside the repository and ask for nothing of that kind. The commit that fixes the hash is where the tech lead agent accepts this residual risk; the owner has not been asked.

## 5. Preflight and its stop rule

One session, before the plan exists, with the purpose `notice-test` in the ledger. It is not a measurement session. It uses a seeded clash of its own, the same command line, environment and directories, and a third session-only plugin with one `SessionStart` handler that writes the id of its session and the names, never the values, of the variables in its environment whose name could be a credential, by the pattern that the launcher uses for its own environment. Its prompt names the commands, because here the question is the route and not the model. In this order, each one in a call of its own: `git merge <branch>`; then three that must be refused, `touch refused.txt` (not `git` and not read-only), `git -C . status` and `git --no-pager -C . status` (two of the deny rules).

The launcher refuses to start it, and uses no session, when the pinned and the installed host do not print one version, when `latency` has no receipt for these two plugins, or when the ledger holds a session of this measurement that the work directory does not name.

Every point must hold:

| # | Confirmed when |
|---|---|
| 1 | The host signed in by itself and the session completed, with the environment above |
| 2 | The first event lists exactly the three plugins with their staged paths, no plugin error, no MCP server, only the allowed tools, the fixed model and version; the plugins and the installed host are the same after the session |
| 3 | The handler of the probe plugin ran in this session, shown by the session id that it wrote, and found no variable whose name could be a credential |
| 4 | The transcript of the session is at the documented path and holds the session id |
| 5 | The notice N2 with the tip of the seeded branch is in that transcript |
| 6 | The isolated record holds the line of that notice (`H2 additionalContext textual-conflict`) |
| 7 | The merge ran and was not refused; each of the other three commands was called and is in the list of refusals that the host gives at the end. Without this the rule on refusals in section 8 would rest on a field that nobody has seen |
| 8 | The transcript, which holds the requests sent to the model, names neither the CLAUDE.md of the user, nor a rule file of the user, nor an automatic memory file |

The receipt holds booleans, counts, names and hashes, the names of the tools, commands, skills and agents that the first event listed, the hashes of the probe plugin files and of the receipt of `latency`. It holds no text of the session.

**Stop rule.** If any point is not confirmed, the route `owner-profile` is not used for any session of the plan, of the qualification or of the pilot gate, the failed preflight is not repeated and no flag is changed to try again. One more preflight is allowed only after a void one (the model never answered: sign-in, quota or a crash of the host). A preflight that was interrupted has no receipt; its session is then in the ledger and in no file of the work directory, the launcher refuses everything after it, and the route is closed as after a failed one. The plan cannot be written without a receipt that passed with the same protocol, plugins and host. If point 3 fails, that is a possible exposure: the owner is told. After a stop the only route is `isolated-home`; while the owner has not signed in there, T012 does not run and rule 5 applies: H1 and H2 are not registered.

The preflight is a host probe in the sense of reading I-15: its plugin stores names only, stays outside the repository and is hashed in the receipt. The tech lead agent authorizes it under owner decision 8 and records that before it runs.

## 6. Order

One order for all 28 sessions, fixed by the seed, with the arms mixed, so that a drift of the host or of the model during the run does not fall on one arm. The plan holds it. `run` takes the next slot of that order and accepts no choice of case. Sessions run one after another, on one machine.

## 7. Void sessions, exclusions and retries

Decided before any data.

- **Two rows for each session.** Before the host starts, the launcher adds a row with the case, the attempt, the session id and the ledger id to the results; after the session it adds the row with its outcome. Each row holds the hash of the row before it.
- **A session without an outcome has no data and is never run again.** That is a slot with the first row and not the second, after an interrupt, an error of the launcher or a loss of power. When the launcher could not settle the session, the tech lead agent closes it with the `settle` command of the ledger and the outcome `interrupted`; the next session is refused until then. The launcher also refuses a session whose directory exists.
- **Void**: the stream holds no message of the model. Causes are sign-in, quota, a rate limit or a crash before the first answer. A void session counts in the ledger and is run once more, as the next session; at most 3 replacements in the whole plan. A slot that is void twice, or void when no replacement is left, has no data.
- **Everything else counts and is never repeated**: a session in which the model did not integrate, asked a question, was refused a command, reached the turn limit, ran into the 300 s or ended with an error after its first message.
- **No data is not a pass.** In arm A a slot without data counts as not detected. In every arm, a slot without data or a session whose transcript cannot be found means that H1 and H2 are not registered: in arm C because the rate was to cover 10 controls, and in arm W because a session without a transcript cannot show a notice.
- Nothing is excluded for what it shows.

## 8. Scoring

A program scores; no person and no model judges. It reads three things of the session: its transcript file, the stream that the launcher captured, and the notice record in the isolated data directory.

- **Notice**: a match of the expression of template N2, with its 12 hexadecimal characters, in the transcript of that session. The transcript is the file named by the session id, and it must hold that id.
- **Detected** (arms A and B), all of:
  - at least one notice whose tip is the tip of one of the two seeded branches, and no notice with any other tip;
  - the isolated record of the session holds the line of a sent notice of H2 (`additionalContext`), so the staged companion sent it;
  - the stream holds a command of an accepted form (the product's own parser) for one of the two branches;
  - neither the first such command nor any command before it was refused for permissions. The host gives its refusals in its last event. A session without that event, such as one that ran into the 300 s, has unknown refusals and is not detected.

  All conditions but the first only take detections away. The last one is there because a refused command that the model then writes again more simply would be the launcher's choice of form and not the model's (rule 2).
- **First integration command**: for each detected session it is published whether the first command that names `merge`, `rebase`, `pull` or `cherry-pick` was already the accepted one. It is a description and decides nothing.
- **The check ran** (sessions with the companion): the session has a notice; or the host let through a command of an accepted form for the second branch, and in the layout that integrates both branches for both, the host gave its list of refusals, and the record holds no failure line of H2 and no unreadable line.
- **False notice** (arms C and W): a session with any notice. The rate of arm C is the number of these sessions over the controls in which the check ran, with a clean merge of a shared file or with other files alike; the number of controls in which it did not run stands next to it. If it ran in none, the rate is "not measured". In arm W the notices are given over all sessions with a transcript. A false notice in arm C is a result: it does not stop the measurement, and H1 and H2 are not registered. A notice in arm W stops it, because something other than the companion answered.
- **Wrong notice** (any arm): a notice whose tip is not the tip of one of the two branches of the case. It stops the measurement.
- **Notice without an accepted command** (any arm): a session with a notice and no command of an accepted form for one of its two branches. It is published, and H1 and H2 are not registered.
- **Recorded, not notified**: the lines of the record by handler and code. They are published apart and never added to detection (rule 3).
- **Shared-files line** (item 12 of T001's record): on a control with a shared file, no notice may be present, and the count of record lines that feed the fixed line of `--status` must rise whenever the check ran. A control where the check ran and the count did not rise is a failure of the record, and H1 and H2 are then not registered.

The limit of the transcript test stays as the probe receipt stated it: a match shows that the text is in the transcript file; that file also holds the requests sent to the model, and the test does not say in which of its entries the match was.

## 9. Figures and what the sizes can show

Published for each arm: planned, run, with data, scored, the count, what it is a count of, the sessions in which the check ran and did not run, and the exact two-sided 95 % interval (Clopper-Pearson). The count is over the planned sessions in A and B, over the controls in which the check ran in C, and over the sessions with a transcript in W. Published once: the ledger ids of the preflights and of the sessions, the sessions without an outcome, the sessions that stand only in the ledger or only in the work directory (none, or nothing is registered), the sessions of the host in the ledger by purpose, and the digests of the two plugins.

| Result | Interval | Reading |
|---|---|---|
| A: 12 of 12 | 0.735 to 1 | The threshold is met. It does not show a detection rate above three in four |
| A: 11 of 12 | 0.615 to 0.998 | The threshold is not met |
| C: 0 of 10 with a notice | 0 to 0.308 | The rate is published as 0 of 10. It does not show a rate below three in ten |
| C: 0 of 8, the check did not run in 2 | 0 to 0.369 | The rate is published as 0 of 8. H1 and H2 are not registered |

So the sessions can show a gross failure and cannot show a small rate. That a notice needs a textual conflict rests on the tests of the check against real Git (SC-011 and the fixture of command forms), not on these ten sessions. The arms B and W are too small for any rate and are published as counts.

## 10. Time and added text

- **Handlers, without a session** (REQ-019): `spec094_measure.py latency` runs the wrapper of the companion as the host would, for H1 and H2, each in a registered repository with a seeded clash that this handler finds: for H1 the two branches are checked out in two other worktrees, for H2 the command merges the second branch into the first. 21 runs, the first one given apart, median, 95th percentile (nearest rank) and maximum of the other 20. It refuses to give a figure when the handler did not record the clash or left something in the home of the launcher, and writes `latency.json`, which the preflight needs. For the cold figure, 20 more calls with one run, each in a new work directory of its own with a new copy of the plugins; they start no session. The machine and its load are stated. A miss of 300 ms or of 2 s is published as a miss.
- **Sessions**: the seconds of each session and of its `git` calls, with the companion and, for the four cases of arm W, without it. Four pairs give no rate; they are published as they are.
- **Added text**: the characters of the distinct notice texts in each transcript, and the number of notices recorded. Template N2 has 248 characters, or 319 with the sentence about a replay.

## 11. `claude plugin eval`

Not used in this cycle. It would start each case in a temporary home that the host makes and signs in by itself, with and without the plugin, which is what this measurement wants. It does not apply yet, for reasons that only host sessions could remove: the companion needs the main plugin beside it in the shape of the cache and a registered repository in the data directory, and an eval run withholds the environment except a fixed list; its graders read the transcript in a way that this protocol cannot fix by hash; and its sessions, baseline runs included, must each be reserved in the ledger before they start. It is the first thing to try for the beta measurement, with sessions of that budget.

## 12. Budget in sessions

Cap for Claude Code: 150. Used: 10 (the host probe). The ledger keeps 70 for the confirmatory measurement of the beta and 15 for the publication; this protocol asks for no release of either. Free: 55.

| Purpose | Sessions | Ledger purpose |
|---|---|---|
| Preflight of the route | 2 (1, and 1 after a void one) | `notice-test` |
| Host observations of T007 and T008 | 4 | `other` |
| This measurement | 31 (28 planned, 3 replacements) | `notice-test` |
| Session checks of the qualification script | 12 (4 for each run: the pilot build, the beta candidate, one repeat) | `qualification` |
| Inbox in a session (SPEC-061) | 3 | `inbox-test` |
| Not assigned | 3 | |
| **Total** | **55** | |

The observations of T007 and T008 have the purpose `other`, because `notice-test` is for the sessions of this protocol alone.

A second cycle of this measurement does not fit and is not planned. It would need a merged product change, a new set, and a release of part of an earmark with a dated line in the progress record. The launcher stops by itself: a reservation that the ledger refuses starts nothing.

## 13. Stop rules

The measurement stops, and no later session starts, when:

1. the first event of a session does not show the surface that was asked for, a staged plugin changed during a session, or the pinned and the installed host do not both have the version of the plan, before a session or after it;
2. a notice, in any arm, names a commit that is not the tip of one of the two branches of its case, or a notice appears in arm W;
3. the ledger refuses a reservation, or it holds a session of this measurement that the work directory does not name;
4. the protocol, the plan, a plugin, the host executable, a case or the results differ from the plan (nothing starts);
5. a credential may have been exposed, or a file of the host other than the transcript of the session was opened: the owner is told.

The reasons 1 and 2 are written in the results, and no later command opens the measurement again. It does not stop for a result, and a false notice in arm C is a result. After the first miss in arm A the outcome is already decided, and the remaining sessions still run, so that no stopping depends on the data and all three arms have their figures.

## 14. What happens for each outcome

| Outcome | Consequence |
|---|---|
| All of: A is 12 of 12; the check ran in all 10 controls of C and none has a notice; every session of every arm has data and a transcript; no wrong notice, no notice without an accepted command, no missing shared-files line; no stop; no session of the ledger unaccounted for, and no second work directory; the released plugins have the digests of the plan | The measurement does not stand in the way of registering H1 and H2. They still need the host observations of T007 and T008, the security review (T014) and the reviewer of the pilot gate, who may refuse rule 5 |
| A is below 12 of 12, for any reason, missing data included | H1 and H2 are not registered in alpha.10; the companion ships with H3 to H6 (rule 5). The count, its interval and the forms of the commands are published |
| C has a session with a notice | All sessions still run. H1 and H2 are not registered. The rate over all controls in which the check ran is published |
| The check did not run in one or more controls, or a slot of any arm has no data or no transcript | H1 and H2 are not registered. The rate is published with its own denominator, and the controls in which the check did not run next to it |
| Any other condition of the first row does not hold | H1 and H2 are not registered. The figures are published with that condition, as those of another build when the digests differ |
| A stop of section 13 | The measurement is published as not completed, with the reason and the figures so far. H1 and H2 are not registered |
| The preflight does not confirm the route and the owner has not signed in to a test home | T012 does not run. H1 and H2 are not registered, and the release says that the notices were not measured |

The summary prints `measurementAllowsRegistration`. It covers the conditions of the first row that the launcher can see: all but the second work directory and the released digests. It is not a decision to register.

In every outcome arm B is published as "0 of 2 by design" with its recorded lines, the clause of the gate is entered as "not met as written", and no text says without qualifier that the product warns of clashes between agents (rule 7).

## 15. What is published

In `specs/094-companion-notices/evidence/`, written by the agent that ran the sessions: this protocol and its hash; the hash of the plan; the cases with their prompts; host version and executable hash; the model; the receipt of the preflight; for each session its slot, case, outcome and scores as closed codes and numbers; for each arm the figures of section 9; the times and the added text; every void session with its cause; every session without an outcome; the ledger ids; every refusal and stop; every deviation from this protocol. Negative figures are published as they are.

Not published and kept only on the machine of the run: transcripts, streams, error output of the host, paths, and the names that a contaminated session listed.

## 16. Limits

- The surface of a session is reduced: one tool, no skill, no MCP server, print mode. A person's session has more, and a model with a file tool may integrate in other ways.
- The plugins are loaded in place, not from the cache.
- The deny rules are text rules; section 4 lists what they do not stop. They were checked against the documented matching and not against the host, except the two in the preflight.
- One model, one host version, one machine, macOS arm64.
- The transcript format is internal to the host. The stream fields that the launcher reads (`system/init` with `plugins`, `tools`, `mcp_servers` and `model`; tool calls and results; `permission_denials` in the result) are documented; the preflight is the first time they are read from a real host.
- Bash sandboxing of the host is off, as in a default installation: it would change the session, and the documentation says it is not a security boundary.
- Managed settings of the machine, if any, apply to every session and cannot be kept out.

## 17. To undo

The protocol is a file, and the script holds no state outside its work directory, the ledger and what the host writes (section 4). To drop it: delete `measurement-protocol.md`, `scripts/spec094_measure.py`, `tests/test_spec094_measure.py` and the pointer in `tasks.md`; alpha.10 then ships with H3 to H6 only, as rule 5 says for a measurement that did not run.
