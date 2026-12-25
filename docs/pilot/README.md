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
session was started.

**Every observed value and answer in the kit is therefore pending a run on the published build,** also where no mark repeats it: sizes,
counts, digests, example answers, refusals and stored data. Steps that could not be run at all, because they need the published
tag or Claude Code, carry the mark **pending the published build**.

What can change before that build, and where the kit speaks of it:

| Change | Text to check |
|---|---|
| the tool accepts a base branch that has moved | "If `main` has moved" in the guide, "When `main` has moved" in the full answers, known limits in the administrator guide, refusals in the protocol |
| a plan with a directory and a file inside it is answered and not refused | known limits in the administrator guide |
| the check of textual merges is in the tool | the three example answers in the full answers, which gain lines, and the usage counts: run them again |
| the notices companion is in the build | the two "Notices" sections, the administrator guide and the invitation: keep them if it is, delete them if not. SPEC-094 T013 also asks the guide to quote the fixed sentence about files in common and the command that prints it; today only the full answers do |

`tests/test_pilot_docs.py` runs without a host. It checks that the commands, options and links exist, and that the registration preview, the example
answers, the refusals and the usage-count lines are what the product prints. It does not check sizes, times, digests, anything of Claude Code or the
managed settings.

The guide was rendered to PDF. It fits one A4 or Letter page at 10 pt with 10 mm margins and compact spacing (line height 1.3). With the wider
spacing of a GitHub page, or at 12 pt, it takes two.
