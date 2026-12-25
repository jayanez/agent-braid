<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Try Agent Braid: one page

Agent Braid is a plugin for Claude Code. Give it branches, worktrees or a plan, and it tells you which ones touch the same files, before
you run or merge them side by side. It compares paths on your machine and uploads nothing; Claude Code sends its answers to your model. It does
not read what the code means, run tests, merge or change your files. It is alpha software, and the [pilot](PROTOCOL.md) is voluntary.

## Install and register

You need Git, Claude Code 2.1.292 or later, 1 GiB of disk, and macOS on Apple silicon or Linux x86_64. In a terminal, inside your
repository (**pending the published build**):

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/<commit>/install.sh -o ~/braid.sh
sh ~/braid.sh --host claude --ref <tag>   # add --dry-run to see first what it would do
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch
"$AB" plugin register   # shows what it will register and asks once; it gives no permission to run work
```

Then reconnect `agent-braid` in `/mcp`, or start a new session. After you add a worktree, register again.

## Ask for it by its name

Claude often does not call it if you do not say "Agent Braid" ([53 calls in 300 test requests](../../specs/091-invocation-gate/spec.md)).

- **Before you merge:** *"Use Agent Braid to compare the branches add-discount, add-tax and write-guide with main."*
- **While agents work:** *"Use Agent Braid: does my work in ../shop-tax touch what write-guide changes?"*
- **Before you hand out a plan:** *"Use Agent Braid on this plan: checkout and discounts both edit src/cart.py."*

It answers for each pair, with a reason ([full answers](EXAMPLES.md)). On a pre-release build, the first request gave:

<!-- pairs: branches -->
```text
add-discount / add-tax: conflicting
add-discount / write-guide: independent-candidate
add-tax / write-guide: independent-candidate
```

| Word | What it means, and what to do |
|---|---|
| `conflicting` | Both touch one path, and at least one writes. Do one after the other, or look at both |
| `unknown` | There is not enough information. Treat it as a possible conflict |
| `independent-candidate` | No shared path was found. Not a proof: different files can still break each other. Review and test |

**If `main` has moved** and changed a file that a branch also changes, the answer is `unknown`, with the reason. Rebase the branch and ask
again. Give `main` itself as the base: with an older commit, the tool does not see what `main` changed since.

## Notices

**Conditional: only if the pilot build has them; no session has run it.** `--with-notices` adds a separate, **experimental** plugin. The model gets
one experimental notice, sent together with the result of `git merge <branch>` or `git rebase <branch>`. It prevents nothing, and silence
never means that there is no conflict. [Limits, and how to turn it off](EXAMPLES.md#notices).

## Turn it off, or leave

To leave, close your sessions and delete the data **before** you remove the plugin. **Pending the published build:**

```sh
claude plugin disable agent-braid@agent-braid --scope user   # off; "enable" turns it on again
"$AB" plugin delete-data   # shows the list and asks once; it cannot be undone
claude plugin uninstall agent-braid@agent-braid --scope user
claude plugin marketplace remove agent-braid
```

Your repositories stay as they are. Claude Code keeps its own transcripts ([what is stored](ADMIN_GUIDE.md#what-is-stored)). If something
fails, run `"$AB" plugin doctor --host claude` and tell the person who invited you.
