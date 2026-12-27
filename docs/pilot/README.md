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

**Steps, time and size to a first answer.** Six steps: get the installer, run it, set `AB`, register and answer `y`, open a new session or run `/reload-plugins`, and ask.
On 2026-12-27 the four commands were run over the network, from GitHub, in a new home directory for each run. The clock went from the `curl` line until
`analyze-work` of the installed server gave the three pairs of the guide. The repository was the small example of the guide, two files and three branches, made before the clock started, and the automatic updates of Claude Code were
turned off. Three runs on each system; none failed and none is left out:

| System | Slowest run | The three runs | Download and installation alone | Download size divided by the time of that phase |
|---|---|---|---|---|
| Linux x86_64, an `ubuntu-24.04` runner of GitHub, Git 2.56.1 | **8.4 s** | 8.4, 8.3 and 7.8 s | 6.4 to 6.9 s | 16 to 17 MiB/s |
| macOS arm64, one Mac busy with other work, Git 2.54.0 | **14.0 s** | 14.0, 13.5 and 12.3 s | 9.8 to 10.8 s | 10 to 11 MiB/s |

**This is not a person's time, and no time is promised.** A script typed the four commands and answered `y` at once. Two of the six steps were replaced: nobody opened a
session, and the question went to the installed server over stdio, not in words through Claude, so reading, typing, the time of the model and its choice of the tool are
not in the figure. Claude Code 2.1.358 was there before the clock started, without a login. The package came from a candidate branch, because the tag did not
exist yet; every run installed the commit that the tag is to name. The Mac kept its keychain closed to the commands. The last column is lower than the speed of the network, because that
phase also unpacks and copies the plugin. A slower network needs longer: the
download is one shallow clone of 114,159,499 to 114,212,262 bytes (about 109 MiB). On disk Claude Code keeps about 920 MiB.

The records have the time of each phase: [Linux](../development/evidence/pilot-first-answer-20261227/linux-x86_64.json) and
[macOS](../development/evidence/pilot-first-answer-20261227/macos-arm64.json). The [script](../../scripts/measure_first_answer.py) and the text of the guide were fixed by their
hashes [before the first run](../development/plans/beta-progress.md#decision-log). After the runs, some sentences of the guide outside its commands were corrected, among them the one about opening a session, and the script got a stricter check of its values and a better end of failed runs. The commands of the guide are the same, and each record has the hashes of its run. The same measurement with the published tag is **pending the published build**.

## No automatic notices

The build has no companion for notices, so nothing warns a user by itself, and no text of the kit may promise it. An experimental companion
exists in the source. Its checks for conflicts were tested on made-up repositories only. The one preflight of their measurement ran on 2026-12-26
and was not confirmed, so **they were not measured**: nobody knows whether they work in a session, and no detection figure and no rate of false notices exists.
Its events for the inbox of the activity viewer were not run in a session either, and wait for a later version. The
[release notes](../tooling/RELEASE_NOTES_ALPHA10.md#no-automatic-notices) and
[entry B13](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent) say more.
