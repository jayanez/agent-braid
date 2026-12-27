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

The guide was rendered to PDF again on 2026-12-27, with the text of this commit. It fits one A4 or Letter page at 10 pt with 10 mm margins and compact
spacing (line height 1.3). The final text, with the tag and the commit in place, is **pending the published build**.

## The checks of the pilot build

These ran on 2026-12-27 on the pilot build itself, without a session of Claude Code. The kit takes from them only the figures next to the words
"pilot build"; its other observed values are still from the commits above. The build is one artifact, made on Linux by the [build workflow](../../.github/workflows/plugin-build.yml):
commit `10c36e9f`, run 52126119807, `treeSha256` `8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a`. A second build of the
same commit, run 52126176058, has the same digest. It has the [corrections of the security review](../tooling/RELEASE_NOTES_ALPHA10.md#not-validated). It is not published yet.

| Where | Passed | Failed | Not run |
|---|---|---|---|
| macOS arm64, with Claude Code 2.1.358 | 26 | 0 | 4, which need a session |
| Linux x86_64, on an `ubuntu-24.04` runner with Claude Code 2.1.358, without a login | 26 | 0 | the same 4 |
| macOS arm64, on a runner without Claude Code | 18 | 0 | 12 |

The [corpus](../../examples/analysis/false-safe-corpus.json) gave 0 false "independent" answers in 157 cases in each row. A check that was not run is
not a pass. Nothing was observed in a session on any system. The Linux row and the runner row are from run 52127732571. The marketplace was a local one.

The commands of the guide were also followed on this build, in three new home directories on macOS arm64 with Claude Code 2.1.358, from a local copy of the
tag and without a session. The registration preview and the example answers, asked over stdio, were the ones of the kit, `plugin doctor` verified 7498
files, the deletion left no data and the last line left no plugin file. The four lines that check the package commit gave what the
[administrator guide](ADMIN_GUIDE.md#verify-a-build) says. The commands were also pasted, line by line, in an interactive zsh, the default shell of macOS, and all ended without an error.

**Steps, time and size to a first answer.** Six steps: get the installer, run it, set `AB`, register and answer `y`, reconnect or open a new session, and ask. The
commands of the three runs, with a script that asked over stdio in place of the last two steps, took 8.0 to 10.1 s on a Mac that was busy with other work. **That is not the time of
an installation:** nothing came from the network, and nobody had to read, type or sign in. The download, also
measured on that local copy, is one shallow clone of 114,239,533 bytes (about 109 MiB). On
disk Claude Code keeps about 920 MiB. The time from the network is pending the published build.

## No automatic notices

The build has no companion for notices, so nothing warns a user by itself, and no text of the kit may promise it. An experimental companion
exists in the source. Its checks for conflicts were tested on made-up repositories only. The one preflight of their measurement ran on 2026-12-26
and was not confirmed, so **they were not measured**: nobody knows whether they work in a session, and no detection figure and no rate of false notices exists.
Its events for the inbox of the activity viewer were not run in a session either, and wait for a later version. The
[release notes](../tooling/RELEASE_NOTES_ALPHA10.md#no-automatic-notices) and
[entry B13](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent) say more.
