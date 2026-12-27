<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot kit

Everything that a small, voluntary team pilot of Agent Braid needs. It is for `0.1.0-alpha.10`,
[published on 2026-12-27](../../specs/046-native-ai-plugins/release-acceptance-alpha10.md). No pilot has started, and nobody has been invited.

| Part | For |
|---|---|
| [Guide](GUIDE.md), one page | a colleague who tries it |
| [Full answers and details](EXAMPLES.md) | the same colleague, for the long examples |
| [Administrator guide](ADMIN_GUIDE.md) | IT and security |
| [Protocol](PROTOCOL.md) | everybody: what is asked, what is never collected, when it stops |
| [Invitation](INVITATION_DRAFT.md) | the owner, to adapt and send |
| [Owner tasks](OWNER_TASKS.md) | the owner: what nobody else can do |

## What was run

Every command, example answer and observed value of the kit was run again on 2026-12-27 with the published `0.1.0-alpha.10`, installed from its public tag,
in new home directories on macOS arm64 with Claude Code 2.1.358. Only the home directory is shortened to `~`. No session of Claude Code was started: the
questions went to the installed server over stdio. The example answers were the same, character by character. One sentence of the answers page and some values of the administrator guide and the data note were wrong or had changed, and are
corrected. **Not run:** a session, Linux (its figures come from the runner below), a Git older than 2.31 (only simulated) and WSL.

`tests/test_pilot_docs.py` runs without a host. It checks that the commands, options and links exist, and that the registration preview, the example
answers, the refusals and the usage-count lines are what the product prints. It does not check sizes, times, digests or anything of Claude Code.

The [managed settings](ADMIN_GUIDE.md#managed-settings) of the administrator guide were tried on a disposable Linux runner with the published
`0.1.0-alpha.10`, without a login and without a session. `scripts/try_managed_settings.py` takes the examples from the guide and fails when a result differs.
The workflow "Try the managed settings of the pilot guide" runs it when a pull request changes that guide, the script or the workflow; it can also be
started by hand. The script refuses to run on any other machine.

The guide was rendered to PDF again on 2026-12-27, with the tag and the commit in place. It fits one A4 or Letter page at 10 pt with 10 mm margins and compact
spacing (line height 1.3).

## The checks of the pilot build

These ran on 2026-12-27 on the pilot build, before it was published and without a session of Claude Code. The published tag has the same files. The build is one artifact, made on Linux by the [build workflow](../../.github/workflows/plugin-build.yml):
commit `10c36e9f`, run 52126119807, `treeSha256` `8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a`. A second build of the
same commit, run 52126176058, has the same digest. It has the [corrections of the security review](../tooling/RELEASE_NOTES_ALPHA10.md#not-validated).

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
turned off. Three runs on each system with the published tag, and three before it from a candidate branch with the same files; none failed and none is left out:

| System and source | Slowest run | The three runs | Download and installation alone | Download size divided by the time of that phase |
|---|---|---|---|---|
| **Published tag,** Linux x86_64, an `ubuntu-24.04` runner of GitHub, Git 2.56.1 | **9.7 s** | 9.7, 7.1 and 9.0 s | 5.6 to 8.2 s | 13 to 19 MiB/s |
| **Published tag,** macOS arm64, one Mac busy with other work, Git 2.54.0 | **23.5 s** | 23.5, 13.2 and 14.9 s | 10.5 to 20.0 s | 5 to 10 MiB/s |
| Candidate branch, the same kind of Linux runner | **8.4 s** | 8.4, 8.3 and 7.8 s | 6.4 to 6.9 s | 16 to 17 MiB/s |
| Candidate branch, the same Mac | **14.0 s** | 14.0, 13.5 and 12.3 s | 9.8 to 10.8 s | 10 to 11 MiB/s |

**This is not a person's time, and no time is promised.** A script typed the four commands and answered `y` at once. Two of the six steps were replaced: nobody opened a
session, and the question went to the installed server over stdio, not in words through Claude, so reading, typing, the time of the model and its choice of the tool are
not in the figure. Claude Code 2.1.358 was there before the clock started, without a login. Every run installed the
commit that the tag names. The Mac kept its keychain closed to the commands. The last column is lower than the speed of the network, because that
phase also unpacks and copies the plugin. A slower network needs longer: the
download is one shallow clone of 114,156,396 to 114,212,262 bytes (about 109 MiB). On disk Claude Code keeps about 920 MiB.

The records have the time of each phase. Published tag: [Linux](../development/evidence/pilot-first-answer-20261227/tag-linux-x86_64.json) and
[macOS](../development/evidence/pilot-first-answer-20261227/tag-macos-arm64.json). Candidate branch: [Linux](../development/evidence/pilot-first-answer-20261227/linux-x86_64.json) and
[macOS](../development/evidence/pilot-first-answer-20261227/macos-arm64.json). The [script](../../scripts/measure_first_answer.py) and the text of the guide were fixed by their
hashes [before the first run of the candidate branch](../development/plans/beta-progress.md#decision-log). After those runs, some sentences of the guide outside its commands were corrected, among them the one about opening a session, and the script got a stricter check of its values and a better end of failed runs. The commands of the guide are the same, and each record has the hashes of its run.

## No automatic notices

The build has no companion for notices, so nothing warns a user by itself, and no text of the kit may promise it. An experimental companion
exists in the source. Its checks for conflicts were tested on made-up repositories only. The one preflight of their measurement ran on 2026-12-26
and was not confirmed, so **they were not measured**: nobody knows whether they work in a session, and no detection figure and no rate of false notices exists.
Its events for the inbox of the activity viewer were not run in a session either, and wait for a later version. The
[release notes](../tooling/RELEASE_NOTES_ALPHA10.md#no-automatic-notices) and
[entry B13](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent) say more.
