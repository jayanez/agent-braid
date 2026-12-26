<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot kit

Everything that a small, voluntary team pilot of Agent Braid needs. It is a draft: no pilot has started, nobody has been
invited, and the build that it names is not published yet.

| Part | For |
|---|---|
| [Guide](GUIDE.md), one page | a colleague who tries it |
| [Full answers and details](EXAMPLES.md) | the same colleague, for the long examples |
| [Administrator guide](ADMIN_GUIDE.md) | IT and security |
| [Protocol](PROTOCOL.md) | everybody: what is asked, what is never collected, when it stops |
| [Invitation](INVITATION_DRAFT.md) | the owner, to adapt and send |
| [Owner tasks](OWNER_TASKS.md) | the owner: what nobody else can do |

## What was run

The commands and answers were run on 2026-12-25 on macOS arm64, in an isolated home directory, against a local build of
`0.1.0-alpha.10` from the **pre-release commit `a5ef9547`** of `develop`. Only the home directory is shortened to `~`. No Claude Code
session was started. The example answers and the usage counts were run again, from the source and without a build, at the
**pre-release commit `8fdfa405`**, because the tool answers more cases since then.

**Every observed value and answer in the kit is therefore pending a run on the published build,** also where no mark repeats it: sizes,
counts, digests, example answers, refusals and stored data. Steps that could not be run at all, because they need the published
tag or Claude Code, carry the mark **pending the published build**.

`tests/test_pilot_docs.py` runs without a host. It checks that the commands, options and links exist, and that the registration preview, the example
answers, the refusals and the usage-count lines are what the product prints. It does not check sizes, times, digests or anything of Claude Code.

The [managed settings](ADMIN_GUIDE.md#managed-settings) of the administrator guide were tried on a disposable Linux runner with the published
`0.1.0-alpha.9`, without a login and without a session. `scripts/try_managed_settings.py` takes the examples from the guide and fails when a result differs.
The workflow "Try the managed settings of the pilot guide" runs it when a pull request changes that guide, the script or the workflow; it can also be
started by hand. The script refuses to run on any other machine.

The guide was rendered to PDF at commit `98d74074`. It was changed since then, and it must be rendered again for the published build. It fits one A4 or Letter page at 10 pt with 10 mm margins and compact spacing (line height 1.3). With the wider
spacing of a GitHub page, or at 12 pt, it takes two.

## The checks of the pilot build

**The build below is from before the corrections of the security review, and it will not be published.** A new one is made, the checks are repeated on it,
and every figure of the kit next to the words "pilot build" is replaced.

These ran on 2026-12-26 on the pilot build itself, without a session of Claude Code. The kit takes from them only the figures next to the words
"pilot build"; its other observed values are still from the commits above. The build is one artifact, made on Linux by the [build workflow](../../.github/workflows/plugin-build.yml):
commit `568fb2b3`, run 51867311111, `treeSha256` `267887f2c852cecdecc138a0ce6fe005b96832c44c476ec57db558b02e7307be`. A second build of the
same commit, run 51871989428, has the same digest. It is not published yet.

| Where | Passed | Failed | Not run |
|---|---|---|---|
| macOS arm64, with Claude Code 2.1.358 | 25 | 0 | 5: four that need a session, and the comparison of two builds |
| macOS arm64, on a runner without Claude Code | 18 | 0 | 12 |
| Linux x86_64, on an `ubuntu-24.04` runner without Claude Code | 19 | 0 | 11 |

The [corpus](../../examples/analysis/false-safe-corpus.json) gave 0 false "independent" answers in 105 cases in each row. A check that was not run is
not a pass. On Linux the steps of the installer with the command line of Claude Code are among the ones that were
not run, and nothing was observed in a session on any system. The marketplace was a local one, so the download and the time to a first answer
were not measured.

The commands of the guide were also followed on this build, in three new home directories on macOS arm64 with Claude Code 2.1.358, from a local copy of the
tag and without a session. The registration preview and the example answers, asked over stdio, were the ones of the kit, `plugin doctor` verified 7494
files, and the deletion left no data. Two things did not work as written, and are corrected here. Pasted in the default shell of macOS, the lines with an
explanation after `#` failed: nothing was installed or deleted. And 381 MiB of plugin files stayed after the removal. The corrected lines were not yet
followed with Claude Code.

## No automatic notices

The build has no companion for notices, so nothing warns a user by itself, and no text of the kit may promise it. An experimental companion
exists in the source. Its checks for conflicts were tested on made-up repositories only. The one preflight of their measurement ran on 2026-12-26
and was not confirmed, so **they were not measured**: nobody knows whether they work in a session, and no detection figure and no rate of false notices exists.
Its events for the inbox of the activity viewer were not run in a session either, and wait for a later version. The
[release notes](../tooling/RELEASE_NOTES_ALPHA10.md#no-automatic-notices) and
[entry B13](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent) say more.
