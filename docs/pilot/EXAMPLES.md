<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Full answers and details

The long half of the [guide](GUIDE.md). Every answer below is real: it was run on 2026-12-27 on the published `0.1.0-alpha.10`, on macOS arm64
and without a session ([what was run](README.md#what-was-run)). The answers are the engine's own, on a small example repository. How Claude words
them in a session was not tried. Agent Braid answers only when you ask; it sends no automatic notices.

## Before you install

- On Linux you need glibc 2.28 or later. WSL was not tried. On any other system the installer stops, installs nothing and says why.
- On the [pilot build](README.md#the-checks-of-the-pilot-build), the download was about 109 MiB, and Claude Code kept
  about 920 MiB on disk.
- In the commands, `agent-braid--v0.1.0-alpha.10` is the release, and `10c36e9f…` is the source commit that it was built from. The tag does not contain the installer, so the two differ.
- To see what the installer would do, without a change, run this after the `curl` line of the guide and before the next one:

```sh
sh ~/braid.sh --host claude --ref agent-braid--v0.1.0-alpha.10 --dry-run
```

- The installer ends with "Next: open Agent Braid setup in your selected local host". `plugin register` in the guide does that setup, so you do not
  have to open anything.

## What registration shows

<!-- example: register -->
```text
Repository: ~/work/shop
Worktrees to add: 1
  ~/work/shop-tax
Registry: ~/Library/Application Support/AgentBraid/registry.json
Analysis only: this gives no execution authority and changes no consent and no other repository.
Register this? [y/N]
```

The tools that Claude gets analyse only the repositories that you register. Any answer but `y` or `yes` changes nothing.

**If it refuses the directory** because its Git data belongs to, or borrows from, another place, the message gives a remedy only for a directory that
you made yourself, for example with `git clone --shared`. Never follow it in a directory that you received: it can change or copy another
repository of yours ([each case](../tooling/NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is)).

## Three first uses

**1. Before you merge.** *"Use Agent Braid to compare the branches add-discount, add-tax and write-guide with main."*

<!-- example: branches -->
```text
add-discount / add-tax: conflicting
  - At least one overlapping resource path has a write-like effect.
  - Git reports a textual merge conflict between the two sources.
  constraints: serialize-or-isolate
add-discount / write-guide: independent-candidate
  - Complete path-aware footprints are disjoint.
  - Git reports a clean textual merge; that does not show the operations are independent.
  constraints: requires-execution-contract-before-parallelism
add-tax / write-guide: independent-candidate
  - Complete path-aware footprints are disjoint.
  - Git reports a clean textual merge; that does not show the operations are independent.
  constraints: requires-execution-contract-before-parallelism
```

`conflicting` is about paths, and the line about the textual merge is what Git would do with the two branches. Two branches that change different
lines of one file merge cleanly and are still `conflicting`. `independent-candidate` is not permission to merge: an API
and its caller can break each other from different files.

**2. While agents work in worktrees.** *"Use Agent Braid: does my work in ../shop-tax touch what write-guide changes?"* Here the worktree has
an uncommitted edit of the same guide. The check of the merge needs commits, so it was not available.

<!-- example: worktree -->
```text
shop-tax / write-guide: conflicting
  - At least one overlapping resource path has a write-like effect.
  - The textual merge check was not available.
  constraints: serialize-or-isolate
```

**3. Before you hand out a plan.** *"Use Agent Braid on this plan: checkout and discounts both edit src/cart.py; release-notes writes
docs/notes.md after discounts."*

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

`ordered` means that one builds on the other: here because you said so, and between branches because one was made on top of the other. Keep that
order. A plan alone cannot show independence, so it never answers
`independent-candidate`, and a plan whose tasks share no file is refused.

## When `main` has moved

Suppose that `main` changes `docs/guide.md` after the three branches started. The first request then gives this answer for one of its pairs:

<!-- example: moved -->
```text
add-discount / write-guide: unknown
  - The base changed paths that a source changes; rebase first.
  - Git reports a textual merge conflict between a source and the base tip.
  - Git reports a clean textual merge; that does not show the operations are independent.
  - Complete path-aware footprints are disjoint.
  constraints: serialize-unless-stronger-evidence
```

Each branch is compared from the point where it left `main`. Here the two branches do not touch each other, but `main` and `write-guide` both
changed `docs/guide.md`, so the pair is `unknown`. **Rebase the branch, or merge `main` into it, and ask again.** In the example, the rebase of
`write-guide` stops at a conflict in `docs/guide.md`. That is the problem you want to see.

Uncommitted work in a worktree that is behind `main` is never `independent-candidate`, because Git can only try a merge of commits: it is `unknown`, or `conflicting` or `ordered` where the paths or the history already show it. `unknown` too is a branch that adds a file
to a directory that `main` has removed. Two branches that were cut from different commits of `main` can be `unknown` too, when `main` changed a file
in between and put it back. Commit the work, bring both up to date with `main`, and ask again.

If a tag and a branch have the same name, the name alone is refused: give `refs/heads/<name>` for the branch.

Always give the branch itself, such as `main`, as the base. If you give an older commit, the tool does not see what `main` changed after it, and
the same pair comes back as `independent-candidate`.

## What Git hides in a worktree

A worktree can hold things that Git does not compare: a file that an ignore rule hides, a file marked with `git update-index --assume-unchanged`
or `--skip-worktree` (also when it was deleted or renamed after that), a change that is staged and no longer in the files, and another
repository or worktree inside it. Agent Braid asks Git for these paths. When another branch or worktree changes one of them, the pair is
`unknown`, and the answer says what to do. Here `docs/notes.md` is ignored in `shop-tax`, and the branch `write-notes` adds a file with that
name:

<!-- example: hidden -->
```text
shop-tax / write-notes: unknown
  - One working-tree source holds an ignored file, which Git does not read, on a path that the other source changes or holds in its index only; remove it, move it or stop ignoring it, then ask again.
  - The textual merge check was not available.
  - Complete path-aware footprints are disjoint.
  constraints: serialize-unless-stronger-evidence
```

**Remove the file, move it or stop ignoring it, and ask again.** For a marked file, clear the mark; for a staged change, make the file and the index agree: `git restore <file>` puts the staged
change back into the file, and `git restore --staged <file>` drops it (a commit of the staged change alone does not help; for a staged deletion only the second command works); for a worktree inside the worktree, ask about it as a source of its own. Each answer says which. A directory that Git cannot open counts as hidden too. Two worktrees that
have the same submodule checked out are never `independent-candidate`, because Git does not compare the work inside it: they are `unknown`, or `conflicting` when both change one path. A hidden file on a path that nothing
else changes, such as a build directory, changes no answer and is not looked at. Inside a directory that is ignored as a whole, such as
`node_modules/` or `.claude/`, only a file that is really there at the path counts, in any letter case. A worktree where nothing is
written yet is `unknown` too, because there is nothing to compare: ask again when it holds the work. A branch with no commit of its own is
answered in the same way. A worktree in the middle of a merge, a rebase or a cherry-pick is `unknown`, or `conflicting` or `ordered` where the paths or the history already show it: finish or abort
that command, and ask again.

A branch made on top of another branch of the same request is `ordered` after it, whatever files the two changed: the later one already
holds the earlier one. The answer does not say which is the later one; `git merge-base --is-ancestor <one> <other>` does. Two branches that share a commit which the base does not have are `conflicting`, because the files of that commit count for both, or `unknown` when that leaves no path
that both changed. Ask again with the last commit that they share as the base (`git merge-base <one> <other>` prints it). This is the one exception to the rule about the base
above, and that answer does not see what `main` changed after it. So keep the first answer too: if it says "rebase first" or names a conflict with the base tip, solve that before you rely on the second one. Once `main` is merged
into both branches, or each is rebased by itself, the pair is `conflicting` with every base: then merge one after the other.

## Turn it off for now

This keeps the plugin and its data. The same line with `enable` turns it on again:

```sh
claude plugin disable agent-braid@agent-braid --scope user
```

## After you leave

After the steps of the guide, no data of Agent Braid is left in its usual places ([the exceptions](ADMIN_GUIDE.md#what-is-stored)). About the rest:

- **Why the guide deletes a directory by hand.** `claude plugin uninstall` leaves the files of the plugin in `~/.claude/plugins/cache/agent-braid`:
  381 MiB on the [pilot build](README.md#the-checks-of-the-pilot-build). Claude Code deletes such files after 14 days, but not after you removed your last
  plugin ([documented](https://code.claude.com/docs/en/plugins/loading#cleanup-of-previous-versions)). `~/braid.sh` is the installer.
- **A warning about saved secrets.** `claude plugin uninstall` can say that saved secrets of the plugin may not have been deleted. Agent Braid
  saves no secret in Claude Code. The warning was seen in a test without access to the keychain; it is not known if you will see it.
- **What Claude Code keeps:** its transcripts, its logs about this plugin ([where](ADMIN_GUIDE.md#files)) and its own state file, which can still name
  the plugin.
