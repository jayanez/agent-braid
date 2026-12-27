<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot protocol

**State: draft.** No pilot has started and there is no result. The person who runs the pilot is called "the owner" here.

## Purpose

To learn if a small team finds Agent Braid useful in normal work with Claude Code, and to find wrong answers early. Three to five
people, two weeks, build `0.1.0-alpha.10`. This build gives an answer when somebody asks for one. It has no automatic notices, so the pilot says
nothing about them.

It is **not** a scientific study. The group is small, chosen by the owner and not compared with anything. It cannot show that the
tool saves time or that `independent-candidate` is always right. It does not count as independent validation, which stays `pending`.

## What is asked of a participant

1. Read the [guide](GUIDE.md), install the plugin and register one repository that you are allowed to use with it.
2. Use it when you have two or more pieces of work at the same time. Do not invent work for it.
3. Do not take `independent-candidate` as permission to merge. Review and test as usual.
4. If an answer looks wrong, tell the owner on the same day. Say which word you got and what happened. No code is needed.
5. At the end, answer the questions below. This should take a few minutes.

## Voluntary

- You can say no, or stop on any day, without giving a reason. Taking part or not has no effect on your work or on how it is
  evaluated.
- To stop, turn the plugin off or remove it, and delete its data ([steps](GUIDE.md#turn-it-off-or-leave)).
- You can take part and send no counts. You can skip any question.

## What is never collected

The owner does not ask for, and does not accept:

- code, diffs, commit messages, or names of files, branches, repositories or customers;
- prompts, transcripts or logs of Claude Code;
- the reports or the registry that Agent Braid keeps on your machine;
- names, accounts, screenshots, or a list of who takes part, in anything that is published.

Agent Braid does not send anything to the owner. Nobody looks at your machine or at your use of Claude Code.

## What you may choose to send

- **Your answers** to the questions, in your own words.
- **A description of a wrong answer**, without names and code. If you can, make a small example with invented files.
- **Usage counts.** They are off. If you want, turn them on, look at them and send the file yourself.

To turn them on: the first `setup` line shows the change and its `previewDigest`. Put that value in the place of `DIGEST` in the second one, and then
reconnect `agent-braid` in `/mcp`. In a terminal:

```sh
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch
"$AB" plugin setup --telemetry local
"$AB" plugin setup --telemetry local --apply --preview-digest DIGEST
```

Later, `report` shows what was counted, and `export` writes a file for you to read, and to send or not. In a new terminal, set `AB` again first:

```sh
"$AB" telemetry report
mkdir -m 700 ~/braid-export
"$AB" telemetry export ~/braid-export/counts.json
```

The export writes a file only if something was counted since the last one. If not, it answers `"status": "empty"` and there is no file.

The counts are totals for each day: calls, answers, refusals and rough duration. These are some of the lines of a real report of the
published `0.1.0-alpha.10`:

<!-- example: counts -->
```text
2026-12-27 mcp analyze-work ok calls all 8
2026-12-27 mcp analyze-work ok classification conflicting 6
2026-12-27 mcp analyze-work ok classification independent-candidate 6
2026-12-27 mcp analyze-work ok classification unknown 3
2026-12-27 mcp analyze-work refused calls all 1
2026-12-27 mcp analyze-work refused refusal-reason other 1
```

They have no names, paths or content. They do have dates, and in a group of five the owner can know who sent a file, so they are
**not anonymous**. A file that you sent cannot be taken back by deleting your data. To turn the counts off, use `--telemetry off` in the same two
steps, and then reconnect: a session that is open goes on counting until then.

**What the owner does with it.** Keeps it in private, uses it only for the decision about this pilot, and deletes it 30 days after the
pilot ends. Only group results are written down, with no name of a person or a company.

## Questions

At the end of the two weeks:

1. Did an answer change something that you did? Which kind of decision?
2. Did it say `independent-candidate` for two pieces of work that then broke each other?
3. Would you keep it installed?

Optional: did you get a first answer within 30 minutes of starting the installation? About how many times a week did you use it? How many
`conflicting` answers were of no use? What stopped you?

## When it stops

| Criterion | What happens |
|---|---|
| Somebody reports a wrong `independent-candidate` | the owner pauses the pilot, tells everybody the same day and tries to reproduce it |
| A false `independent-candidate` is confirmed. For example: two branches changed the same file, and the answer for them was `independent-candidate` | the pilot ends and the build is withdrawn |
| A critical or high security problem in the build, or an update that loses data | the pilot ends and the build is withdrawn |
| Fewer than three in five participants get an answer within 30 minutes | stop, and fix the installation first |
| From the second week, the median participant uses it once a week or less | stop: it is not useful enough as it is |
| More than 30 % of the calls are refused | stop, and fix the refusals first |
| The company or a participant asks for it | stop for that person, or for everybody |

**What to report as wrong.** Every case in which `independent-candidate` turned out to be false, whatever the cause: the same file, a file that `main` had changed
since then, or two different files that broke each other. The example in the table is only an example. The owner confirms or rejects each report and
writes down the reason.

**Refusals by design count.** The tool also refuses on purpose when the tasks of a plan share no file. The usage counts put this under
`other`, together with real errors, so it cannot be taken out. In the example above, 1 of 9 calls (11 %) was refused, and it was of this kind. After you change the registration of a repository, for example with a new worktree, an open session
refuses the analyses of that repository until it reconnects; after a change of the counts, it refuses those of every repository. If the counts were on when that session started, these
refusals count too, under `reconnect-required`, so the owner can see how many they are. Nothing is taken out of the 30 %: when it is passed, the pilot stops, and the owner asks people what they
were trying to do.

The use per week and the refusals come from what people choose to tell or send. If too few do, the result is "not known", not "passed".

## After the pilot

The owner writes a short record: how many people started and finished, the answers as a group, which criteria were met, and what is
not known. A good result permits a wider alpha. It does not make the product a beta, and it proves nothing about other teams.
