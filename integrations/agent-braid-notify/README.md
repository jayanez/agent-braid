# Agent Braid notices (experimental)

A second, optional plugin for Claude Code. Its state is `advisory`: it informs and does not prevent. It is for
operators who run several agents on one repository and want to hear about a textual conflict without asking for it.
It is not part of the `agent-braid` plugin, which never installs it and works without it.

**What this version does.** The hooks run, find the main plugin and call its `hook-check` command. The check for
`git merge` and `git rebase`, the end-of-turn report and the events for the inbox exist and were tested on synthetic
repositories and a local viewer only, never in a session.

## Install

It needs Claude Code 2.1.358 or later, and the `agent-braid` plugin from the same Git marketplace. The
[installer](https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/NATIVE_PLUGINS.md#notices-companion-experimental-unreleased)
adds both, and this plugin only with its option:

```sh
sh install.sh --host claude --with-notices
```

At the end the installer looks whether this plugin can find the main one. If it cannot, the installer says why and ends
with exit code 3, and this plugin does not count as installed: it would run and say nothing.

## What the model receives

The model receives one experimental notice, sent together with the result of `git merge <branch>` or
`git rebase <branch>`; the end-of-turn report is recorded and not sent.

- The notice can only follow these two forms, with one local branch and only the options of a closed list: `--no-ff`, `-m` with one
  quoted text and others that change neither what is merged nor into what. The list is in Piece 3 of SPEC-094. With a
  variable such as `GIT_DIR` in the environment of the session, no notice is sent. A merge through `gh` is not seen.
  Writes through `Bash` are not seen.
- Hooks fail open, and you or managed settings can disable them. So silence is never evidence that there is no conflict.
- The status command prints this sentence: "Pairs that changed the same files and merged cleanly were seen in {n} check(s).
  A clean merge does not show that the work is independent."

The plugin never allows, denies, changes or stops a tool call. Whether the notices are useful is not measured.

## When it is silent

- In a directory outside the repositories that you registered with Agent Braid. Those sessions get no notice and are not
  reported to the inbox.
- When the host reports a working directory that is not canonical. On Claude Code 2.1.358 on macOS the host reported a
  canonical one for a session that was started through a link.
- When the marketplace was added from a local directory. The installer does not add the plugin in that case.
- Right after an update, while two versions of the main plugin are in the cache of the host.
- When the group or others can write to the main plugin in the cache of the host. The host creates that cache with your
  `umask`, and `002`, which is common on Linux, leaves it writable by the group. The installer therefore runs
  the commands of Claude Code without write permission for the group and others. **An update that Claude
  Code makes itself uses your own `umask`, so with `002` it can silence this plugin again.** See
  [If it stays silent](#if-it-stays-silent).
- When `AGENT_BRAID_HOME` makes the data directory a relative path. It would be inside the repository of the session, so
  nothing runs and nothing is recorded.
- When the data directory, or `notify` in it, belongs to another user or gives the group or others any right. Nothing runs
  and nothing is recorded; `plugin notices --status` shows the mode `off` and which directory it is. Both need mode 700.
- When the main plugin is missing. When it is only **disabled**, this plugin still finds it and still runs.

### If it stays silent

`plugin notices --status` counts the failures. The code `guard-error:runtime-not-found` says that this plugin did not find
the main one. The causes are in the list above: the main plugin is missing, two versions of it are in the cache, or the
group or others can write to it, which is the usual cause after an update with `umask 002`. Run the installer again: it
names the cause, and for the last one it prints the command that corrects it, of this form:

```sh
chmod -R go-w '<configuration directory of Claude Code>/plugins/cache/agent-braid/agent-braid'
```

Neither this plugin nor the installer changes a permission.

## What it costs

- Every `git` command of the model waits for one handler, at most 5 seconds. The end-of-turn check runs in the background.
- Context that is sent at the end of a turn costs one more model turn. This version sends none.
- `-p` runs can end before a background handler: they can lose inbox events and recorded lines.

## Turn it off

`launch` is the file of that name in the installed `agent-braid` plugin.

```sh
"/installed/plugin/launch" plugin notices --status        # mode, counts and failures
"/installed/plugin/launch" plugin notices --mode off      # nothing runs any more
"/installed/plugin/launch" plugin notices --mode audit    # it records, and tells the model nothing
"/installed/plugin/launch" plugin notices --inbox off     # only the inbox events stop
"/installed/plugin/launch" plugin notices --inbox-text on # also send the text of a question; off without this
"/installed/plugin/launch" plugin notices --reset         # as after a fresh install: mode warn
claude plugin disable agent-braid-notify@agent-braid --scope user
claude plugin uninstall agent-braid-notify@agent-braid --scope user
```

A fresh install starts in the mode `warn`. The mode is a file of your user account. An agent with shell access can change
it; only advisory text depends on it.

## What it stores

In the directory `notify` of the Agent Braid data directory, readable only by you:

- `notices.log`: one line for each notice, would-be notice and failure, with the time, the handler, the mode and a fixed
  code. No path, branch, commit, command, prompt or session identifier. It is never sent. Old lines go after 14 days at
  most if the main plugin keeps writing, and the file stays near 256 KiB.
- `mode`, `inbox` and `inbox-text`: your settings.

The text of a question is never stored. With `--inbox-text on` it goes to the viewer on this computer, through a socket file in a directory that
only your user can open, and only if that viewer was started with `--inbox-text`. Otherwise the viewer gets the question without its text. The text
stays in memory there. To remove a text that the viewer already holds, stop the viewer; `--inbox-text off` stops new ones only.
Leave `--inbox-text` off where a container that you do not trust shares the runtime directory of the viewer and runs as your
user: it could take the place of the viewer.

Uninstalling leaves these files. `launch plugin delete-data` removes the record and keeps the settings, so that a plugin
that you turned off does not come back on; `--reset` removes the settings.

## What was observed

The host behaviour was observed on Claude Code 2.1.358 (latest channel), macOS arm64; later versions are not observed; on
that day the stable channel was 2.1.352, where the companion is not installed. Those observations used probe plugins, not
this plugin: the receipt is the
[SPEC-094 probe of 2026-12-24](https://github.com/jayanez/agent-braid/blob/develop/specs/094-companion-notices/evidence/probe-20261224.md).
**This plugin itself was not observed in any session.**

| Surface | What was observed, with probe plugins | Receipt | Host version |
|---|---|---|---|
| Non-interactive main session | Context from a `PreToolUse` hook reached the model | O1.1 | 2.1.358 |
| Interactive main session | Background hooks fired and delayed no dialog. Delivery of a notice: not observed | O4.1, O4.7 | 2.1.358 |
| Subagent | Hooks fired | O10.1 | 2.1.358 |
| Subagent in its own worktree | Hooks fired, with the worktree as working directory | O10.2 | 2.1.358 |
| Workflow agent | Hooks fired | O10.4 | 2.1.358 |
| Agent teams | not observed | none | none |
| Desktop application and cloud sessions | not observed | none | none |
| Linux | not observed in a session | none | none |

- The effect on `/plan` was checked statically only.
- Parallel hook calls were not observed.

The design, its limits and its open tasks are in
[SPEC-094](https://github.com/jayanez/agent-braid/blob/develop/specs/094-companion-notices/spec.md). Software:
AGPL-3.0-only. This text: CC-BY-SA-4.0.
