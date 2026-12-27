<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Try Agent Braid: one page

Agent Braid is a plugin for Claude Code. Give it branches, worktrees or a plan, and it tells you which ones touch the same files, before
you run or merge them. It compares paths on your machine and uploads nothing; Claude Code sends its answers to your model. It does not
read what the code means, run tests, merge or change your files. **It answers when you ask. It sends no automatic notices,** so silence never
means that there is no conflict. It is alpha software, this version was not tried in a session of Claude Code, and the [pilot](PROTOCOL.md) is voluntary.

## Install and register

You need [Git 2.31 or later](ADMIN_GUIDE.md#git-versions), Claude Code 2.1.292 or later, 1 GiB of disk, and macOS on Apple silicon or Linux x86_64. Run this line by line, inside
your repository (**pending the published build**; [try it first without a change](EXAMPLES.md#before-you-install)):

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/<commit>/install.sh -o ~/braid.sh
sh ~/braid.sh --host claude --ref <tag>
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch
"$AB" plugin register
```

The last line does the "setup" that the installer names. It shows what it will register and asks once: answer `y`. It gives no permission
to run work. Then reconnect `agent-braid` in `/mcp`, or start a new session. After you add a worktree, register again. If something fails, run
`~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch plugin doctor --host claude` and tell the person who invited you.

## Ask for it by its name

Claude often does not call it unless you say "Agent Braid" ([53 calls in 300 test requests](../../specs/091-invocation-gate/spec.md)).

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
| `unknown` | Not enough information. Treat it as a possible conflict |
| `independent-candidate` | No shared path was found. Not a proof: different files can still break each other. Review and test |

**If `main` has moved** and changed a file of a branch, the answer is `unknown`: rebase it and ask again. Give `main` as the base, not an older commit.

## Turn it off, or leave

`claude plugin disable agent-braid@agent-braid --scope user` turns it off; `enable` turns it on. To leave, close
your sessions and delete the data **first**. This shows the list and asks once; it cannot be undone (**pending the published build**):

```sh
~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch plugin delete-data
```

**Go on only if `status` is `deleted` or `nothing-to-delete`.** Then remove the plugin and its files (**pending the published build**):

```sh
claude plugin uninstall agent-braid@agent-braid --scope user && claude plugin marketplace remove agent-braid
rm -r ~/.claude/plugins/cache/agent-braid ~/braid.sh
```

Your repositories and the logs of Claude Code stay ([more](EXAMPLES.md#after-you-leave)).
