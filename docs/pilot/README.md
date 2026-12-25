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

What can change before that build, and where the kit speaks of it:

| Change | Text to check |
|---|---|
| the notices companion is in the build | the two "Notices" sections, the administrator guide, the invitation, the data and licence note and the release notes: see [the companion in the build](#the-companion-in-the-build). SPEC-094 T013 also asks the guide to quote the fixed sentence about files in common and the command that prints it; today only the full answers do |

`tests/test_pilot_docs.py` runs without a host. It checks that the commands, options and links exist, and that the registration preview, the example
answers, the refusals and the usage-count lines are what the product prints. It does not check sizes, times, digests or anything of Claude Code.

The [managed settings](ADMIN_GUIDE.md#managed-settings) of the administrator guide were tried on a disposable Linux runner with the published
`0.1.0-alpha.9`, without a login and without a session. `scripts/try_managed_settings.py` takes the examples from the guide and fails when a result differs.
The workflow "Try the managed settings of the pilot guide" runs it when a pull request changes that guide, the script or the workflow; it can also be
started by hand. The script refuses to run on any other machine.

The guide was rendered to PDF at commit `98d74074`; later edits kept its size, and it must be rendered again for the published build. It fits one A4 or Letter page at 10 pt with 10 mm margins and compact spacing (line height 1.3). With the wider
spacing of a GitHub page, or at 12 pt, it takes two.

## The companion in the build

The companion has two parts: the notices, and the events for the inbox. `scripts/build_native_plugin.py` can make three builds. None of them is
published for `0.1.0-alpha.10`, and which one the pilot gets is not decided:

| Build | Option |
|---|---|
| Notices and inbox | `--include-notices` |
| Only the inbox events | `--include-notices inbox`. The description and the README of that companion say that it sends no notice |
| No companion | none; this is the default |

In the first two cases, check every text on the build and then remove the word "conditional". The installer option is `--with-notices` for both, and
`plugin notices --status` does not say which of the two is installed.

| Text | Notices and inbox | Only the inbox events | No companion |
|---|---|---|---|
| "Notices" in the [guide](GUIDE.md#notices) and in the [full answers](EXAMPLES.md#notices) | keep | delete | delete |
| [Administrator guide](ADMIN_GUIDE.md): the conditional item in "Processes", the last item of "Not covered by the deletion", the sentence on the companion at `allowManagedHooksOnly`, and the one on `--include-notices` in "Verify a build" | keep | keep, but write "inbox events" for "notices", except in the two options | delete |
| [Invitation](INVITATION_DRAFT.md): the item in brackets on the companion | keep | delete, or describe the inbox | delete |
| [Data and licence note](../tooling/DATA_AND_LICENSE_NOTE.md), section 9 | keep | delete the two "Notice" rows, the item on temporary directories, the sentence on silence and the `--mode audit` text. Correct the title | delete the section |
| [Release notes](../tooling/RELEASE_NOTES_ALPHA10.md), last section | keep | delete the "Notices" item. Correct the title. Add a line that begins "No notice is sent because", with the reason | delete the section, with its link to section 9 |

If the title of section 9 changes, change the link to it in the release notes too. If this section goes, remove the links to it.
