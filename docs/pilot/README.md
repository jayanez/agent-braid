<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot kit

Everything that a small, voluntary team pilot of Agent Braid needs. It is a draft: no pilot has started, nobody has been
invited, and the build that it names is not published yet.

| Part | For |
|---|---|
| [Guide](GUIDE.md) | a colleague who tries it |
| [Administrator guide](ADMIN_GUIDE.md) | IT and security |
| [Protocol](PROTOCOL.md) | everybody: what is asked, what is never collected, when it stops |
| [Invitation](INVITATION_DRAFT.md) | the owner, to adapt and send |
| [Owner tasks](OWNER_TASKS.md) | the owner: what nobody else can do |

**What was run.** Every Agent Braid command in the kit was run on 2026-12-25 on macOS arm64, in an isolated home directory,
against a local build of `0.1.0-alpha.10` from commit `dd1b7a8f`. The outputs are real; only the home directory is
shortened to `~`. No Claude Code session was started. Anything that needs the published tag or Claude Code itself carries the mark
**pending the published build**: replace `<tag>`, run those steps on that build and remove the marks before you use the kit.

`tests/test_pilot_docs.py` checks that the commands exist and that the example answers are still what the product prints.
