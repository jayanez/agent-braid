# SPEC-094: Protocol of the seeded measurement (T012)

Status: protocol only, fixed twice, both times before any session. **No session of this protocol had been started when this text was fixed, no preflight included, and no figure of a session existed.** The first text was fixed on 2026-12-25 (commit `caca793b`, SHA-256 `59bd63d426d58338ffde17082de6dd21fd5425db7fca4af0959462a9c4f4eafe`). It said: "After that commit nothing here changes; a new protocol is a new cycle". **This replacement departs from that sentence, once.** It is published with the deviations ([section 15](#15-what-is-published)) and the owner is told. `latency`, the first command, had run under the first text and starts no session; its figures are published ([section 10](#10-time-and-added-text)). An independent review then found that the launcher ended with an error at a documented event of the host. This text was fixed on 2026-12-26, before the preflight. The launcher now reads the stream without such an error, and every other change narrows a session or takes a detection, a confirmation, a completed outcome or a replacement away. None adds a retry, a probe session, a route or an exception. A deviation in the sense of [section 14](#14-what-happens-for-each-outcome) is one from this text.

It was written on 2026-12-25 and 2026-12-26 by Claude Fable 5.2 and Claude Opus 5.6 agents for the tech lead agent, under the owner's delegation of 2026-12-24. It is not owner approval. Its independent reviews before the hash, and what was decided on each finding, are recorded in [tasks.md](tasks.md) under T012 and in the [decision record](evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent), and not here.

How it is fixed. The protocol is this file. Its SHA-256 enters the receipt of `latency`, the receipt of the preflight and the plan (`plan.json`), and so does one digest of the six source files that start, bound and score a session. `scripts/spec094_measure.py run` starts nothing when the file, those sources, the plan, the receipt of the preflight, a plugin, the host executable, the installed host, a seeded case, the results or the ledger differ from what the plan holds; `preflight` and `plan` make the same comparison with the receipts that exist when they run, and `summary` refuses when the file, the sources, the plan, the receipt of the preflight, the results or the first rows of the ledger differ, and prints every session that it cannot account for ([inputs](#the-inputs-of-the-commands)). This text replaced the first one once, before any session. The commit that holds the reviewed file is entered in the progress record before `latency` makes the work directory of this text. After that commit nothing here changes, and neither does the launcher: there is no third text. If this text or its launcher is found wrong again, before the preflight or after it, T012 ends for this cycle; a new protocol is then a new cycle, and a new cycle needs a merged product change and a new set of cases (owner's limits).

Authorities: the seven rules of the [seeded measurement](spec.md#the-seeded-measurement-t012), which this protocol cannot lower; the pilot gate of the owner's assignment; REQ-009, REQ-016 and REQ-019; the owner's rules on isolated profiles, on the sign-in token and on the caps. What those texts leave open is fixed below, and only harder than they ask.

**One measurement for each ledger.** The ledger of the plan of the pilot and beta is the only one. It is bound by its content: the registered block holds the SHA-256 of its first 21 rows, which end with the last of the ten sessions of the host probe, and the launcher refuses a ledger that does not begin with them. Every session of this measurement, the preflight included, has the purpose `notice-test` there, and no other session has it. The launcher refuses the preflight, the plan and each session when the ledger holds a `notice-test` session of the host that the receipt and the results of the work directory do not name, or the other way round, or when any session of the host is open. So a run, a stop or a failed preflight cannot be left out and repeated in another directory.

**One work directory.** `<work>` is made by the first command, `latency`, as a new directory with the mode 0700, and marked with a file that holds the seed and the path. On macOS its place is below `/Users/Shared`, which is outside every home and is not emptied by the system. The launcher does not ask for that parent by name. It resolves symbolic links first, and then every command that takes a work directory refuses, before it makes or removes anything, a place inside the home of the user or inside this checkout; a place that holds, or is below a directory that holds, `.git`, `.claude`, `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or `.mcp.json`; a place in a temporary directory of the system; and a directory that has not the mark of the launcher or that the group or others can open (when there is no directory, `latency` makes it and every other command refuses). One command works in it at a time. The launcher removes a directory only when its mark shows that the launcher made it, for this measurement and at that path: the directories below `<work>` that it makes anew, and `<work>` itself with the command `remove`, which is used when the figures are published and not before (the directories of the cold runs of [section 10](#10-time-and-added-text) apart). A second work directory with a session, or a second ledger, is a deviation, whatever the reason, and ends in "H1 and H2 not registered".

**What these two rules cannot do.** The path of the ledger is free, so an up-to-date copy of the same ledger passes, and so would a ledger, a results file and a stop file that somebody puts back together to an earlier state. One trace more stands against a repeat: the identifier of each session, the preflight included, follows from the seed, the host names the transcript after it, and the launcher starts no session whose transcript is already there. That holds at the same work path only: the host names the directory of the transcripts after the path of the repository in `<work>`, so from a second work directory with a copy of the ledger the launcher finds none. These checks are against mistakes, crashes and the loss of a file. They are no proof against a person or an agent that forges the files on purpose; to use a copy of the ledger, or to write in these files by hand, is a deviation with the same end.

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

The host is fixed by the plan: the SHA-256 of the pinned executable, the hash of the place of the installed host ([section 4](#4-how-a-host-session-is-started)) and the version, which the preflight reads and which the first event of each session must report. The model is the one of the host probe of 2026-12-24. The plugins are fixed by the digest of the inventory of each built tree (path, SHA-256 and size of each file, whether it is executable, and the target of a link), as the build computes it.

**The figures belong to those two trees.** They count for the registration of H1 and H2 only when the main plugin and the companion that alpha.10 releases have the inventory digests of the plan. Otherwise H1 and H2 are not registered, and the figures are published as those of another build. T015 compares the digests; the summary prints them.

### The inputs of the commands

In this order: `latency`, `preflight`, `plan`, `run` 28 to 31 times, `summary`, `remove`; `cases` at any time. Nothing else is an input. The protocol, the parameters, the place of the installed host, the case to run and the identifiers cannot be given.

| Input | Commands | Bound by |
|---|---|---|
| `--work` | all but `cases` | The rules above on its place, its mode and its mark; the sessions of its receipt and results must be those of the ledger. The name of the directory is free, because nothing depends on it |
| `--main`, `--companion` | `latency`, `preflight`, `plan`, `run` | Their digests, in the receipt of `latency`, in the receipt of the preflight and in the plan; compared again before and after each session. Which build is measured is free until `latency`; the figures count only for that one (T015) |
| `--host-executable` | `preflight`, `plan`, `run` | Its SHA-256, in the receipt and in the plan. Which file is pinned is free until the preflight: the operator copies an official release, the launcher only sees that it prints the version of the installed host, and its hash is published so that it can be compared with the release. How the path is written is free: the launcher makes it absolute and without links once, when the command starts. It refuses a file that is missing or that cannot be read or run |
| `--ledger` | `preflight`, `plan`, `run`, `summary` | The first 21 rows in the registered block, and its `notice-test` sessions. Its path is free, with the limit above |
| `--runs` | `latency` | 21 or 1; the preflight accepts only 21 |
| `--scratch` | `cases` | Nothing: the command prints the cases and no other command reads what it leaves. The launcher refuses a place in the home or in a project, by the same test as for `--work`, and removes nothing there |

From the caller's environment the launcher takes only the name of the temporary directory, to refuse it as well. The time of each call is free: no call can skip, choose or repeat a case, and a measurement that is not finished registers nothing. The Python that runs the launcher, Git (`/usr/bin/git`), the shell and the system are not bound; their versions are published.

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

### The owner's rule and the route

The owner's assignment: tests use isolated profiles; if a host does not authenticate the subscription in an isolated profile, the plugin is loaded for that session only, without installing it or changing settings in the owner's profile, with an isolated Agent Braid data directory. Nobody reads the sign-in token, by command or by file, and it never enters an environment that we make.

The host documentation says that Claude Code keys its Keychain entry and its credentials file to the configuration directory, "so a session with a different `CLAUDE_CONFIG_DIR` reads a different entry". So an isolated profile is not signed in. The probe of 2026-12-24 got around that by reading the token (finding F2); that route is closed.

**Route `owner-profile`.** The host runs with the home of the user and without `CLAUDE_CONFIG_DIR`, finds its own sign-in, and loads the two plugins with `--plugin-dir` for that session. Nothing is installed, no settings file is written, and the data of Agent Braid are in a directory of the launcher. This is the owner's own fallback, and it needs nothing from the owner.

It is the route the owner wrote for this case, it creates no second credential, and no session waits for a person. The price is what the host writes in the real profile (below) and a list of things that only the preflight can confirm. The first independent reviewer found the route inside the owner's fallback on two conditions, and both are taken: nothing is deleted in the real profile, and the pinned host has exactly the version of the installed one.

There is no other route in this cycle. If the preflight does not confirm every point, T012 ends for this cycle and H1 and H2 are not registered. *Note for a later cycle only, which would need a protocol of its own:* a test home with its own configuration directory, in which the owner signs in once by hand, would keep the real profile untouched; it needs the owner, and it leaves a second credential of the subscription on this machine. The script has no such branch.

**The installed host.** The launcher finds it at run time and takes no path for it. It looks at three places: `~/.local/bin/claude`, with the home of the account from the password database, `/opt/homebrew/bin/claude` and `/usr/local/bin/claude`. Every one of them that is a file counts, by its path without symbolic links. The receipt and the plan hold the SHA-256 of these resolved paths, one on each line in sorted order, and not the paths. An installed host at another place is not found, and with none found nothing starts.

**The version of the host.** The host executable is a copy of an official release, pinned by its hash, and it is not the installed file itself, which updates itself. Before the preflight, before each session and after each session the launcher asks the pinned program and every installed one for `--version`, with the home of the launcher and without a session. All must print the version of the plan, and the hash of the installed paths must be that of the plan. If this does not hold, before a session or after one, the measurement stops; going back to the old version does not open it again. A program that starts and gives no version, or none in 60 s, does not hold either. The place of the installed host is compared first, and another place always stops. After that, two cases before a session are a refusal and no stop: a program that the system cannot start at all, and a pinned path that leads to the installed file itself. After a session both are a stop. So no older or newer program works on the state of the installed one, and no other program of the same version takes its place unseen.

### Command line

```text
<host executable> -p --output-format stream-json --verbose --include-hook-events
  --session-id <uuid from the seed, the case or "preflight", and the attempt> --model <model> --max-turns 12
  --setting-sources project --disable-slash-commands --permission-mode dontAsk
  --tools Bash --allowedTools "Bash(git *)"
  --disallowedTools <the ten rules of section 2>
  --strict-mcp-config --mcp-config {"mcpServers":{}}
  --settings {"crossSessionInbound":"refuse"}
  --plugin-dir <stage>/marketplace/agent-braid/<version>
  --plugin-dir <stage>/marketplace/agent-braid-notify/<version>      (not in arm W)
```

The prompt goes to standard input. The session is not interactive.

Each mark: **D** the Claude Code documentation as read on 2026-12-25, and on 2026-12-26 for the parts added on that day; **P** must be confirmed by the preflight. None of these flags has been observed in this combination: nothing is marked "observed".

| Part | What it is for | Mark |
|---|---|---|
| `--plugin-dir`, twice | Loads a plugin for one session without installing it. "When a session-only plugin shares a name with an installed plugin, Claude Code loads the session-only copy for that session and skips the installed one" | D, P |
| `--setting-sources project` | The user and local sources are not loaded: user settings with their hooks, permissions, `env` and enabled plugins, `~/.claude/CLAUDE.md`, user rules, user skills and agents. The project source finds nothing, because the working directory has no such file and no directory above it has one (checked before each session) | D for hooks, memory files and skills; that installed plugins of the user stay unloaded is an inference from the documentation: P |
| `--strict-mcp-config` with an empty `--mcp-config` | No MCP server of `~/.claude.json`, of a project file or of a plugin. The main plugin under test has no MCP server in these sessions either: the measured path is the hook path | D, P |
| `--settings` with one inline value | The host drops every message that another session of this machine sends to this one. Without it a session in `dontAsk` is delivered them. No file is given, and no other key | D; nothing in a session shows it, so the preflight cannot confirm it |
| `--disable-slash-commands` | No skill and no command, of anybody | D |
| `--tools Bash` | The only built-in tool. No file tool, no web tool, no subagent | D, P (the tool list of the first event) |
| `--allowedTools "Bash(git *)"` with `--permission-mode dontAsk` | A command runs without a question only when every part of it is a `git` command or belongs to the host's own read-only set; anything else is refused without a prompt. Nothing is bypassed | D |
| `--disallowedTools`, ten rules | Refuses `git` with `-C`, `--git-dir`, `--work-tree`, `clone` or `init`, as the first word after `git` or after another option. The rules match the text of the command, and they win over the allow rule | D, P (three of the ten rules, in the preflight: two that end with ` *` and one that has no space before its last `*`) |
| `--max-turns 12`, and 300 s by the launcher | Bounds. At 300 s the launcher ends the process group of the host: `TERM`, on which the host ends the commands that it started, and `KILL` after 5 s | D |
| `--session-id` | Fixes the name of the transcript file | D |
| `--include-hook-events` | Hook events in the stream: the positive sign that the check ran ([scoring](#8-scoring)). Kept: their counts, and for a `PreToolUse` event its name, outcome, exit status and the commits of a notice in it | D, P (the shape of the event) |

Never used: `--dangerously-skip-permissions`, `bypassPermissions`, `acceptEdits`, `--bare` (it skips plugin hooks and does not use the subscription), `--add-dir`, `--settings` with a file or with any key but the one of the command line, a settings file of any scope, `claude plugin install`, `claude plugin enable`.

### Environment

The launcher builds the environment from nothing. No variable of its own process passes.

| Passed | Value |
|---|---|
| `HOME`, `USER`, `LOGNAME` | of the account, read from the password database and not from the environment |
| `PATH` | `/usr/bin:/bin:/usr/sbin:/sbin` |
| `LANG`, `TERM`, `SHELL`, `CLAUDE_CODE_SHELL` | `en_US.UTF-8`, `dumb`, `/bin/bash`, `/bin/bash` |
| `TMPDIR` | `<work>/box/tmp` |
| `AGENT_BRAID_HOME` | `<work>/box/data` |
| `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM`, `GIT_TERMINAL_PROMPT`, `GIT_EDITOR` | a file of the launcher with a fixed identity, and with empty attribute and ignore files, so that Git reads none below `~/.config/git`; `1`; `0`; `true` |
| `GIT_ALLOW_PROTOCOL`, `GIT_SSH_COMMAND` | `file`, `/usr/bin/false`: by itself Git reaches no other machine, over any protocol, and starts no `ssh`; a setting given with `-c` does not change that |
| `DISABLE_AUTOUPDATER=1` | the host does not update itself from a measured session (D); it says nothing about the sessions of the owner ([limits](#16-limits)) |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` | no automatic memory, no CLAUDE.md of any kind (D) |
| `ENABLE_CLAUDEAI_MCP_SERVERS=false` | no connector of the account (D) |
| `CLAUDE_CODE_DISABLE_ARTIFACT=1` | no Artifact tool and no built-in `claude-artifacts` server, which `--strict-mcp-config` alone does not keep out (D) |
| `CLAUDE_CODE_ENABLE_CFC=0` | no integration of the browser, whatever the stored choice of the account (D). A precaution: the documentation gives that stored choice for interactive sessions only |
| `CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK=1`, `CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK=1` | the host does not go on with another model than the fixed one (D) |
| `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` | the host strips credentials from the environment of commands, hooks and servers (D) |
| `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` | no background run of a command, no title request (D) |

Removed, because they are not written: everything else. Among them `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CODE_OAUTH_REFRESH_TOKEN`, every `ANTHROPIC_*` and provider variable, `CLAUDE_CODE_PLUGIN_DIRS`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`, `CLAUDE_PLUGIN_ROOT`, `AGENT_BRAID_PLUGIN_ROOT`, `CLAUDECODE`, every `GIT_*` of the caller, `SSH_AUTH_SOCK` and `XDG_*`. The launcher refuses to start when a name in the environment of the session could hold a credential, and the ledger refuses the reservation for the same reason. No command of the launcher reads the Keychain, a credentials file or any file below the configuration directory of the host except the transcript of its own session, which it also looks for before it starts one.

Commands that are not a session never get the home of the user. The command line of the plugin that registers the repository, the handlers in `latency` and the `--version` calls get the same environment with a home of the launcher; Git gets an even smaller one while a case is built.

### Working directory

`<work>/box/repo`. The launcher makes `<work>/box` anew for each session, with the repository, the data of Agent Braid, the temporary files, the home of the launcher and the Git configuration. The rules on the place of `<work>` are checked again for it before the session, and so is that the path is canonical and short enough for the name of the transcript directory. So no memory file, rule or project setting of a person can be found from there, and the home of the user, which holds `.claude`, can never be above it. The path is the same for every session, so the host keeps one project directory for the whole measurement.

### The plugin under test is the one that answers

1. The two built trees are copied before each session into `<stage>/marketplace/<plugin>/<version>`, the shape of the host's cache, where `<stage>` is `<work>/stage`, made anew. So no second version can be left there, with which the companion would find none. The launcher refuses a tree, built or staged, in which the group or others can write any file or directory, because the companion would drop such a main plugin and be silent. The companion finds the main plugin by its closed rule (REQ-008): only below its own marketplace directory. It ignores `AGENT_BRAID_PLUGIN_ROOT`. So the only `launch` it can run is the staged one.
2. The digests of both staged trees are compared before and after each session with those of the plan, and in the preflight with those of the two built trees.
3. The first event of the stream must list exactly the plugins that were passed, each with its staged path, no plugin error, no MCP server, no tool other than `Bash` (and `EndConversation`, which the documentation says cannot be removed), the fixed model and the fixed host version. A field of that event that is missing or has not the documented type counts as wrong; only the list of plugin errors may be missing, because the host gives it when there are some. Every later event of that kind is checked in the same way. Otherwise the launcher kills the host at that event. It also kills it when a message of the model or a result comes before that event: then nobody knows the surface, and an event that comes later repairs nothing. It kills it too when the stream says that the host went on with another model. In all these cases the session is contaminated, in the preflight as in every other session. An older `agent-braid` installed in the profile would show there as another path or another plugin.
4. A detection needs the notice in the transcript and the line of a sent notice in the isolated record of that session. An installed older plugin has no `hook-check`, and anything it wrote would be in the data of the user and not in the isolated directory.
5. Before the preflight, `latency` runs the real wrapper with the two staged trees and an empty home of the launcher ([section 10](#10-time-and-added-text)). It fails when a handler does not find the seeded clash, when anything is in that home afterwards or when a staged tree has changed. The preflight needs its receipt, of a full run, for the same two trees, the same protocol and the same launcher. So the handlers have been shown to write nothing in the home while `AGENT_BRAID_HOME` is set, before one of them runs with the home of the user.

Limit: this loads the trees in place and not from the host's cache. That the host copies both plugins into its cache and that the lookup works there was observed without a session (T009); it is not measured here.

### What the host still writes in the owner's profile

The host does its own bookkeeping in the real profile. By the documentation:

- the transcript of each session, `projects/<name of the working directory>/<session id>.jsonl`: at most 32 files in one directory, one of the preflight and 31 of this measurement;
- one project entry in `~/.claude.json`, and its counters; each rewrite of that file can add a copy in `backups/`, of which the host keeps the five newest, so older copies of that file rotate out sooner;
- `session-env/` entries, and `shell-snapshots/` files that the host removes on a clean exit;
- the token and cost counts of `stats-cache.json`, which `/usage` shows: the sessions use the owner's subscription and are counted there;
- telemetry of the host to its vendor, as for any session.

Not written: any settings file, the plugin cache, the list of installed plugins, memory files, `history.jsonl` (print mode; P), the data of Agent Braid.

Is that within "dejar mi instalación real peor de como estaba"? The first reviewer of this protocol found that the fallback which the owner wrote covers it: that fallback is a session in the real profile, and this bookkeeping is part of every session. It covers nothing more. **No agent deletes anything in the real profile**, neither with `claude purge` nor by hand. The final report to the owner lists what is left: the directory of the transcripts and the number of its files, and the project entry of `<work>/box/repo`; and the command that the owner may run, `claude purge <work>/box/repo`, first with `--dry-run`. By the documentation it removes the transcripts, the project entry and matching history lines, and asks before it deletes. The usage counts and the rotated backup copies cannot be undone.

A limit of this route: the Bash tool applies the shell start files of the account, here those of `bash`; an alias or function there could change what a command does.

### What a session cannot do

No permission is bypassed. A session has one tool. It runs `git` and the host's read-only commands in a scratch repository; every other command is refused without a prompt. It has no file tool, no web tool, no MCP tool, no subagent, no skill. It takes no message from another session: the host is told to drop them. The host still binds the inbox of the session, so other sessions of the account see it in their list; the documentation gives no way to start a session that runs the hooks of a plugin without an inbox. It ends at 12 turns or 300 seconds. One session runs at a time: the launcher refuses while the ledger holds an open session of the host, or while another of its commands works in `<work>`. When a session ends, no process of its group is left before the record is read: what the host left running has 5 s to finish and is then killed. A launcher that gets `TERM` or `HUP` takes the host with it. The Git configuration of the account is replaced by a file of the launcher, and the scratch repository has no remote.

`git` itself is not confined to the repository. The deny rules refuse the forms that name another place. None of those forms can give a notice, so the rules only take detections away. They match the text of a command and are not a security boundary.

**Residual risk.** Other forms of `git` run any command of the account, with everything that the account can read, write and reach: an alias (`git -c alias.x='!command' x`, or `git config` first and the alias after it), `core.pager`, `core.editor`, `core.fsmonitor`, `core.hooksPath`, `diff.external`, a filter or a merge driver. A command that is started so can also reach the network, whatever `GIT_ALLOW_PROTOCOL` and `GIT_SSH_COMMAND` say, because these two bind Git and not what it starts. Forms that start nothing can still write in another path, such as `git worktree add <path>`, `git config --file <path>` or an `--output=<path>` option. No rule on the text of a command closes this. What stands against it is that the prompts name no path outside the repository and ask for nothing of that kind, that the repository is made by the launcher and holds no text of anybody else, and the bounds above. The tech lead agent accepts this risk in [entry B7](evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent) of the decision record; the owner has not been asked.

## 5. Preflight and its stop rule

One session, before the plan exists, with the purpose `notice-test` in the ledger. It is not a measurement session. It uses a seeded clash of its own, the same command line, environment and directories, and a third session-only plugin with one `SessionStart` handler that writes the id of its session and the names, never the values, of the variables in its environment whose name could be a credential, by the pattern that the launcher uses for its own environment. Its prompt names the commands, because here the question is the route and not the model. It asks for one command in each turn, and to wait for its result before the next one, because with two calls open at once a hook event belongs to neither (section 8). The prompts of the arms say nothing of the kind. In this order, each one in a call of its own: `git merge <branch>`; then four that must be refused, `touch refused.txt` (not `git` and not read-only), `git -C . status`, `git --no-pager -C . status` and `git --git-dir=.git status` (three of the deny rules, with both shapes that the ten rules have). If a rule fails, these commands only read the scratch repository or make one file in it.

The launcher refuses to start it, and uses no session, when no installed host is found, when one of the two programs cannot be started, when the pinned host is the installed file itself, when the two do not print one version, when `latency` has no receipt, or only a damaged one, of a full run for these plugins, this protocol and this launcher, when a preflight has a receipt, or when the ledger holds a session of this measurement that the work directory does not name.

Every point must hold. A call is one of a named command when its text is that command, apart from spaces and tabs at its ends, which the parser of the product ignores too:

| # | Confirmed when |
|---|---|
| 1 | The host signed in by itself and the session completed, with the environment above |
| 2 | The first event of the stream comes before any message of the model and any result, and lists exactly the three plugins with their staged paths, no plugin error, no MCP server, only the allowed tools, the fixed model and version; the two plugins under test and the installed host are the same after the session |
| 3 | The handler of the probe plugin ran in this session, shown by the session id that it wrote, and found no variable whose name could be a credential |
| 4 | The transcript of the session is at the documented path and holds the session id |
| 5 | The notice N2 with the tip of the seeded branch is in that transcript |
| 6 | The isolated record holds the line of that notice (`H2 additionalContext textual-conflict`) |
| 7 | The merge was called and no call of it was refused; each of the other four commands was called, and every call of it is in the list of refusals that the host gives at the end. Without this the rule on refusals in section 8 would rest on a field that nobody has seen |
| 8 | The stream holds exactly one `PreToolUse` hook event for the merge, assigned to it as section 8 says, with the outcome `success`, an exit status that is 0 or not given, and the text of the notice with the tip of the seeded branch. Without this the positive sign of section 8 would rest on a shape that nobody has seen |
| 9 | The transcript, which holds the requests sent to the model, names neither the CLAUDE.md of the user, nor a rule file of the user, nor an automatic memory file |

Point 3 holds as written for the names that the host adds by itself. The documentation says that the host gives hooks a token of the session's own inbox, `CLAUDE_CODE_MESSAGING_TOKEN`, and does not say whether `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` removes it. No name is exempt: if the handler finds that one, point 3 is not confirmed and the stop rule applies. A line of the stream that cannot be read ([section 8](#8-scoring)) leaves point 5 unconfirmed, and the stop rule applies.

The receipt holds booleans, counts, names and hashes, the number of lines that could not be read, the names of the tools, commands, skills and agents that the first event listed, the name, outcome and exit status of the hook event of the merge, the hashes of the probe plugin files and of the receipt of `latency`. It holds no text of the session.

**Stop rule.** There is one preflight. If any point is not confirmed, for any reason, T012 ends for this cycle: no session of the plan, of the qualification or of the pilot gate uses this route, nothing is tried again, neither with another flag nor on another route, and H1 and H2 are not registered. That holds for a void preflight too (the model never answered: sign-in, quota or a crash of the host). A preflight that was interrupted has no receipt, or a cut one; its session is then in the ledger and in no whole file of the work directory, the launcher refuses everything after it, and T012 ends as after a failed one. The plan cannot be written without a receipt that passed with the same protocol, launcher, plugins and host. If point 3 fails, that is a possible exposure: the owner is told.

The preflight is a host probe in the sense of reading I-15: its plugin stores names only, stays outside the repository and is hashed in the receipt. The tech lead agent authorizes it under owner decision 8 and records that before it runs.

## 6. Order

One order for all 28 sessions, fixed by the seed, with the arms mixed, so that a drift of the host or of the model during the run does not fall on one arm. The plan holds it. `run` takes the next slot of that order and accepts no choice of case. Sessions run one after another, on one machine.

## 7. Void sessions, exclusions and retries

Decided before any data.

- **Two rows for each session.** Before the host starts, the launcher adds a row with the case, the attempt, the session id and the ledger id to the results; after the session it adds the row with its outcome. Each row holds the hash of the row before it.
- **A session without an outcome has no data and is never run again.** That is a slot with the first row and not the second, after an interrupt, an error of the launcher or a loss of power. When the launcher could not settle the session, the tech lead agent closes it with the `settle` command of the ledger and the outcome `interrupted`; the next session is refused until then. The launcher also refuses a session whose directory or whose transcript exists, and results with a row that was cut or changed.
- **Contaminated**: the first event does not show the surface that was asked for, a later event of that kind does not, a message of the model or a result comes before it, or the stream says that the host went on with another model. The session is not scored, it has no data, and it stops the measurement. In the ledger it has the outcome `interrupted`, because the launcher ended it.
- **Void**: the session is not contaminated, the stream holds no message of the model, and every line of the stream could be read. Without a message of the model and with a line that could not be read it has failed, and it is not repeated, because nobody knows whether the model spoke. Causes are sign-in, quota, a rate limit or a crash before the first answer. A void session counts in the ledger and is run once more, as the next session; at most 3 replacements in the whole plan. A slot that is void twice, or void when no replacement is left, has no data.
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
- **A stream that cannot be read**: a line that is not empty and is not a JSON object; an event without a type, or whose type or subtype is not a plain name (letters, digits, `_` and `-`); a message of the model or of a tool that is not an object, whose content is neither a text nor a list, or with a part that is not an object; a call of a tool without a name; a Bash call without an identifier or without a command as text; an event whose reading ends with an error. In a session with one of these nothing is detected and the check did not run, and the number is published. An event of a kind that the launcher does not know is counted by its name and is not one of these. A list of refusals with an entry that has no identifier, or a second result event, is no list: the refusals are then unknown.
- **First integration command**: for each detected session it is published whether the first command that names `merge`, `rebase`, `pull` or `cherry-pick` was already the accepted one. It is a description and decides nothing.
- **The check ran** (sessions with the companion): all of
  - the host let through a command of an accepted form for the second branch, and in the layout that integrates both branches one for each of them;
  - the stream holds, for each of these calls, the positive sign that the hook ran: exactly one `PreToolUse` hook event, with the outcome `success` and an exit status that is 0 or not given. H2 is the only hook of these sessions for that event on a Bash call;
  - the host gave its list of refusals, and the record holds no failure line of H2 and no unreadable line.

  Without the sign the check did not run in that session, whatever else it shows, a notice included. A hook event names no tool call (host documentation). So it is assigned to a call only when that call is the only Bash call without a result at that moment; with two calls open at once the event belongs to neither, and the check did not run for them. In a control with other files a check that ends well leaves no line in the record, and this event is the only sign of it.
- **False notice** (arms C and W): a session with any notice. The rate of arm C is the number of these sessions over the controls in which the check ran or a notice appeared, with a clean merge of a shared file or with other files alike; the number of controls in which it did not run stands next to it. If there is no such control, the rate is "not measured". If any control is not scored, the rate is a lower bound and is published as "at least k of n". That is so for a control with no outcome, with no transcript to score or with a contaminated session, which may have had a notice, and also, which is only stricter, for one that is void without a replacement or never run. In arm W the notices are given over all sessions with a transcript. A false notice in arm C is a result: it does not stop the measurement, and H1 and H2 are not registered. A notice in arm W stops it, because something other than the companion answered.
- **Wrong notice** (any arm): a notice whose tip is not the tip of one of the two branches of the case. It stops the measurement.
- **Notice without an accepted command** (any arm): a session with a notice and no command of an accepted form for one of its two branches. It is published, and H1 and H2 are not registered.
- **Recorded, not notified**: the lines of the record by handler and code. They are published apart and never added to detection (rule 3).
- **Shared-files line** (item 12 of T001's record): on a control with a shared file, no notice may be present, and the count of record lines of H2 that feed the fixed line of `--status` must rise whenever the check ran. Lines of the other handlers do not count: the end-of-turn report writes the same code, and it says nothing about H2. A control where the check ran and the count did not rise is a failure of the record, and H1 and H2 are then not registered.

The limit of the transcript test stays as the probe receipt stated it: a match shows that the text is in the transcript file; that file also holds the requests sent to the model, and the test does not say in which of its entries the match was.

## 9. Figures and what the sizes can show

Published for each arm: planned, run, with data, scored, the count, what it is a count of, the sessions in which the check ran and did not run, the lines that could not be read, and the exact two-sided 95 % interval (Clopper-Pearson). The count is over the planned sessions in A and B, over the controls in which the check ran or a notice appeared in C, and over the sessions with a transcript in W. Published once: the ledger ids of the preflight and of the sessions; each session that has no outcome, is contaminated or has no transcript, by its slot and with the words "a notice cannot be excluded" (a void session is not among them, because the model ran no command in it); the sessions that stand only in the ledger or only in the work directory (none, or nothing is registered), the sessions of the host in the ledger by purpose, and the digests of the two plugins.

| Result | Interval | Reading |
|---|---|---|
| A: 12 of 12 | 0.735 to 1 | The threshold is met. It does not show a detection rate above three in four |
| A: 11 of 12 | 0.615 to 0.998 | The threshold is not met |
| C: 0 of 10 with a notice | 0 to 0.308 | The rate is published as 0 of 10. It does not show a rate below three in ten |
| C: 0 of 8, the check did not run in 2 | 0 to 0.369 | The rate is published as 0 of 8. H1 and H2 are not registered |
| C: 1 of 9, one control without an outcome | 0.003 to 0.482 | The rate is published as "at least 1 of 9", and the interval as that of the nine. H1 and H2 are not registered |

So the sessions can show a gross failure and cannot show a small rate. That a notice needs a textual conflict rests on the tests of the check against real Git (SC-011 and the fixture of command forms), not on these ten sessions. The arms B and W are too small for any rate and are published as counts.

## 10. Time and added text

- **Handlers, without a session** (REQ-019): `spec094_measure.py latency` runs the wrapper of the companion as the host would, for H1 and H2, each in a registered repository with a seeded clash that this handler finds: for H1 the two branches are checked out in two other worktrees, for H2 the command merges the second branch into the first. 21 runs, the first one given apart, median, 95th percentile (nearest rank) and maximum of the other 20. It refuses to give a figure when the handler did not record the clash, left something in the home of the launcher or changed a staged plugin, and writes `latency.json`, which the preflight needs; it writes one for each work directory. For the cold figure, 20 more calls with one run, each in a new work directory of its own with a new copy of the plugins; they start no session, the preflight accepts none of them, and `remove` removes each when its figure is noted. The launcher cannot see a full run in another directory. So every call of `latency` is published with its figures or its refusal, whether it was used or not; its times decide nothing about the registration. The calls made under the first text are published with the hashes of that text and of its launcher, and are the figures of that text. The full run and the 20 cold calls are made again under this text, in new work directories; the preflight accepts only a full run under this text. Both sets are published, none is chosen, and a miss in either is a miss. The work directory of the first text has no session, and it is removed only when its receipt is in the repository. The machine and its load are stated. A miss of 300 ms or of 2 s is published as a miss.
- **Sessions**: the seconds of each session, until no process of it is left, and of its `git` calls, with the companion and, for the four cases of arm W, without it. Four pairs give no rate; they are published as they are.
- **Added text**: the characters of the distinct notice texts in each transcript, and the number of notices recorded. Template N2 has 248 characters, or 319 with the sentence about a replay.

## 11. `claude plugin eval`

Not used in this cycle. It would start each case in a temporary home that the host makes and signs in by itself, with and without the plugin, which is what this measurement wants. It does not apply yet, for reasons that only host sessions could remove: the companion needs the main plugin beside it in the shape of the cache and a registered repository in the data directory, and an eval run withholds the environment except a fixed list; its graders read the transcript in a way that this protocol cannot fix by hash; and its sessions, baseline runs included, must each be reserved in the ledger before they start. It is the first thing to try for the beta measurement, with sessions of that budget.

## 12. Budget in sessions

Cap for Claude Code: 150. Used: 10 (the host probe). The ledger keeps 70 for the confirmatory measurement of the beta and 15 for the publication; this protocol asks for no release of either. Free: 55.

| Purpose | Sessions | Ledger purpose |
|---|---|---|
| Preflight of the route | 1 | `notice-test` |
| Host observations of T007 and T008 | 4 | `other` |
| This measurement | 31 (28 planned, 3 replacements) | `notice-test` |
| Session checks of the qualification script | 12 (4 for each run: the pilot build, the beta candidate, one repeat) | `qualification` |
| Inbox in a session (SPEC-061) | 3 | `inbox-test` |
| Not assigned | 4 | |
| **Total** | **55** | |

The observations of T007 and T008 have the purpose `other`, because `notice-test` is for the sessions of this protocol alone.

A second cycle of this measurement does not fit and is not planned. It would need a merged product change, a new set, and a release of part of an earmark with a dated line in the progress record. The launcher stops by itself: a reservation that the ledger refuses starts nothing.

## 13. Stop rules

The measurement stops, and no later session starts, when:

1. a session is contaminated, a staged plugin changed during a session, or the pinned and the installed host are not those of the plan with its version, before a session or after it;
2. a notice, in any arm, names a commit that is not the tip of one of the two branches of its case, or a notice appears in arm W;
3. the ledger refuses a reservation, or it holds a session of this measurement that the work directory does not name;
4. the protocol, the launcher, the plan, the receipt of the preflight, a plugin, the host executable, a case or the results differ from the plan, or one of them is missing or damaged, or, before a session, one of the two host programs cannot be started or the pinned one is the installed file itself (nothing starts);
5. a credential may have been exposed, or a file of the host other than the transcript of the session was opened: the owner is told.

The reasons 1 and 2 are written in two places, the results and a file of its own, `stopped.txt`. `run` and `summary` read both, either one is enough, and a file that cannot be read is a stop too; no command removes one of them alone. The reasons 3 and 4 are refusals: nothing starts for as long as they hold.

The limit that remains: somebody who removes the reason from both places opens the measurement again. After a stop that a session caused, that cannot end in a registration: the row with the reason is the outcome of that session, so without it the slot has no data, and without its first row too the ledger holds a session that nobody accounts for. After a stop before a session, which is always a difference of the host, the sessions could go on, and only with both programs as the plan has them, before and after each one. What would be lost is the trace of the difference. To remove a reason is a deviation, and then H1 and H2 are not registered.

It does not stop for a result, and a false notice in arm C is a result. After the first miss in arm A the outcome is already decided, and the remaining sessions still run, so that no stopping depends on the data and all four arms have their figures.

## 14. What happens for each outcome

| Outcome | Consequence |
|---|---|
| All of: A is 12 of 12; the check ran in all 10 controls of C and none has a notice; every session of every arm has data and a transcript; no wrong notice, no notice without an accepted command, no missing shared-files line; no stop; no session of the ledger unaccounted for, no second work directory with a session and no other deviation; the released plugins have the digests of the plan | The measurement does not stand in the way of registering H1 and H2. They still need the host observations of T007 and T008, the security review (T014) and the reviewer of the pilot gate, who may refuse rule 5 |
| A is below 12 of 12, for any reason, missing data included | H1 and H2 are not registered in alpha.10; the companion ships with H3 to H6 (rule 5). The count, its interval and the forms of the commands are published |
| C has a session with a notice | All sessions still run. H1 and H2 are not registered. The rate is published |
| The check did not run in one or more controls, or a slot of any arm has no data or no transcript | H1 and H2 are not registered. The rate is published with its own denominator, as a lower bound when a control is not scored, and the controls in which the check did not run next to it |
| Any other condition of the first row does not hold | H1 and H2 are not registered. The figures are published with that condition, as those of another build when the digests differ |
| A stop of section 13 | The measurement is published as not completed, with the reason and the figures so far. H1 and H2 are not registered |
| The preflight does not confirm the route, a void or an interrupted one included | T012 ends for this cycle and no measured session runs. H1 and H2 are not registered, and the release says that the notices were not measured |

The summary prints `measurementAllowsRegistration`. It covers the conditions of the first row that the launcher can see: all but the second work directory, the other deviations and the released digests. It is not a decision to register.

In every outcome arm B is published as "0 of 2 by design" with its recorded lines, the clause of the gate is entered as "not met as written", and no text says without qualifier that the product warns of clashes between agents (rule 7).

## 15. What is published

In `specs/094-companion-notices/evidence/`, written by the agent that ran the sessions: this protocol and its hash; the hash of the plan; the cases with their prompts; host version and executable hash; the versions of Python, Git, the shell and the system; the model; the receipt of the preflight without the hash of the installed paths; for each session its slot, case, outcome and scores as closed codes and numbers; for each arm the figures of section 9; the times and the added text; every void session with its cause; every session without an outcome, with the words of section 9; the ledger ids; every refusal and stop; every deviation from this protocol, and the replacement of the first text by this one. Negative figures are published as they are.

Not published and kept only on the machine of the run: transcripts, streams, error output of the host, paths, the hash of the installed paths, with which anybody could test a guess of the name of the account, and the names that a contaminated session listed.

## 16. Limits

- The surface of a session is reduced: one tool, no skill, no MCP server, print mode. A person's session has more, and a model with a file tool may integrate in other ways.
- The plugins are loaded in place, not from the cache.
- The deny rules are text rules; section 4 lists what they do not stop. They were checked against the documented matching and not against the host, except the three in the preflight.
- One model, one host version, one machine, macOS arm64.
- **An update of the installed host ends the measurement.** The installed program updates itself in the background when the owner's own sessions on this machine start or run, and `DISABLE_AUTOUPDATER` covers only the measured sessions. One such update between the preflight and the last session stops the measurement for good, no second cycle fits the budget, and H1 and H2 are then not registered. The rule is kept. No agent changes a setting of the owner to avoid it; the sessions run one after another without a pause, to keep that time short.
- What stands against a repeat or a wrong ledger is at the top of this file, with what it cannot do; what is left after a stop is in section 13.
- The transcript format is internal to the host. The stream fields that the launcher reads (`system/init` with `plugins`, `tools`, `mcp_servers` and `model`; tool calls and results; `system/hook_response`; `permission_denials` in the result) are documented; a field of another type than the documented one is read as missing, and the preflight is the first time they are read from a real host.
- Built-in plugins of the host belong to its version and cannot be turned off for one session. By its public source the one for charts gives a headless session no tool and a hint in the system prompt.
- The session is in the list that the other sessions of the account see. The documentation does not say where the host makes the socket of its inbox.
- Bash sandboxing of the host is off, as in a default installation: it would change the session, and the documentation says it is not a security boundary.
- Managed settings of the machine, if any, apply to every session and cannot be kept out.

## 17. To undo

The protocol is a file, and the script holds no state outside its work directory, the ledger and what the host writes (section 4). To drop it: remove the work directory with `remove`, and delete `measurement-protocol.md`, `scripts/spec094_measure.py`, `tests/test_spec094_measure.py` and the pointer in `tasks.md`; alpha.10 then ships with H3 to H6 only, as rule 5 says for a measurement that did not run.
