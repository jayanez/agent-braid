<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Try Agent Braid: one page

Agent Braid is a plugin for Claude Code. You give it several pieces of work: branches, worktrees or a plan. It tells you which
ones touch the same files, before you run or merge them side by side. It is alpha software, and the pilot is voluntary.

| It does | It does not |
|---|---|
| compare the paths that each piece of work changes | read what the code means, or run your tests |
| answer with a reason, or say `unknown` | promise that a merge will work |
| run on your machine, with no upload of its own | merge, commit or change your files |
| answer when you ask | warn you by itself: this build has no notices |

## Install

You need Git, Claude Code 2.1.292 or later, and macOS on Apple silicon or Linux x86_64 (glibc 2.28 or later). WSL was not tried.
**Pending the published build:**

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh -o agent-braid-install.sh
sh agent-braid-install.sh --host claude --ref <tag> --dry-run
sh agent-braid-install.sh --host claude --ref <tag>
```

Allow at least 1 GiB of disk (estimate from the local build; the download was not measured).

## Register your repository

In a terminal, inside the repository. Only repositories that you register can be analysed.

```sh
AB=~/.claude/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.10/launch   # path: pending the published build
"$AB" plugin register
```

```text
Repository: ~/work/shop
Worktrees to add: 1
  ~/work/shop-tax
Registry: ~/Library/Application Support/AgentBraid/registry.json
Analysis only: this gives no execution authority and changes no consent and no other repository.
Register this? [y/N]
```

Answer `y`, then reconnect `agent-braid` in `/mcp` or start a new session. After you add a worktree, register again.

## Three first uses

Say "Agent Braid" in your request. Claude often does not call it otherwise: 53 calls in 300 test requests that did not name it
([record](../../specs/091-invocation-gate/spec.md)). The answers below are the engine's own, on a small example repository. How Claude words them in a session was not tried.

**1. Before you merge.** *"Use Agent Braid to compare the branches add-discount, add-tax and write-guide against main."*

<!-- example: branches -->
```text
add-discount / add-tax: conflicting
  - At least one overlapping resource path has a write-like effect.
  constraints: serialize-or-isolate
add-discount / write-guide: independent-candidate
  - Complete path-aware footprints are disjoint.
  constraints: requires-execution-contract-before-parallelism
  completeness: declared by the producer, not observed
add-tax / write-guide: independent-candidate
  - Complete path-aware footprints are disjoint.
  constraints: requires-execution-contract-before-parallelism
  completeness: declared by the producer, not observed
```

**2. While agents work in worktrees.** *"Use Agent Braid: does my uncommitted work in ../shop-tax touch what the branch
write-guide changes?"* Here the worktree has an uncommitted edit of the same guide.

<!-- example: worktree -->
```text
shop-tax / write-guide: conflicting
  - At least one overlapping resource path has a write-like effect.
  constraints: serialize-or-isolate
```

**3. Before you hand out a plan.** *"Use Agent Braid on this plan: checkout and discounts both edit src/cart.py; release-notes
writes docs/notes.md after discounts."*

<!-- example: plan -->
```text
checkout / discounts: conflicting
  - At least one overlapping resource path has a write-like effect.
  constraints: serialize-or-isolate
checkout / release-notes: unknown
  - At least one effect footprint is partial or unknown.
  constraints: serialize-unless-stronger-evidence
discounts / release-notes: ordered
  - An explicit dependency path orders the operations.
  constraints: preserve-dependency-order
```

## What the words mean

| Word | Meaning | What to do |
|---|---|---|
| `conflicting` | both touch the same path, and at least one writes | do one after the other, or look at the two changes. Git may still merge them cleanly |
| `unknown` | there is not enough information | treat it as a possible conflict |
| `independent-candidate` | no shared path was found. It is a candidate, not a proof | still review and test. An API and its caller can break each other from different files |
| `ordered` | you said that one depends on the other | keep that order |

A refusal is not an answer. If `main` has moved since a branch started, the tool refuses and says so: ask it to use the merge base
as the base. A plan whose tasks share no file is refused too, because a plan alone cannot show independence.

## Turn it off, delete the data, remove it

Turn it off, and on again with `enable` (**pending the published build**):

```sh
claude plugin disable agent-braid@agent-braid --scope user
```

To leave, close your Claude Code sessions. Delete the data **first**, because the command is part of the plugin:

```sh
"$AB" plugin delete-data --dry-run   # only shows the list
"$AB" plugin delete-data             # shows the list and asks once; it cannot be undone
```

Then remove the plugin (**pending the published build**):

```sh
claude plugin uninstall agent-braid@agent-braid --scope user && claude plugin marketplace remove agent-braid
```

Your repositories are not touched. Claude Code keeps its own transcripts and logs, which can contain the answers. If something
fails, run `"$AB" plugin doctor --host claude` and tell the person who invited you. More: [what is stored](ADMIN_GUIDE.md#what-is-stored) and
[the protocol](PROTOCOL.md).
