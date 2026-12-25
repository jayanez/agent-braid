<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Full answers and details

The long half of the [guide](GUIDE.md). Every answer below is real, but it comes from a **pre-release commit** and is **pending a run on the
published build** ([what was run](README.md#what-was-run)). The answers are the engine's own, on a small example repository. How Claude words
them in a session was not tried.

## Before you install

- On Linux you need glibc 2.28 or later. WSL was not tried. On any other system the installer stops, installs nothing and says why.
- 1 GiB of disk is an estimate from the size of the local build. The download was not measured.
- `<tag>` is the release, and `<commit>` is the source commit that it was built from. The tag does not contain the installer, so the two differ.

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

Only repositories that you register can be analysed. Any answer but `y` or `yes` changes nothing.

## Three first uses

**1. Before you merge.** *"Use Agent Braid to compare the branches add-discount, add-tax and write-guide with main."*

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

`conflicting` is about paths. Git may still merge the two branches without a conflict. `independent-candidate` is not permission to merge: an API
and its caller can break each other from different files.

**2. While agents work in worktrees.** *"Use Agent Braid: does my work in ../shop-tax touch what write-guide changes?"* Here the worktree has
an uncommitted edit of the same guide.

<!-- example: worktree -->
```text
shop-tax / write-guide: conflicting
  - At least one overlapping resource path has a write-like effect.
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

`ordered` means that you said that one depends on the other. Keep that order. A plan alone cannot show independence, so it never answers
`independent-candidate`, and a plan whose tasks share no file is refused.

## When `main` has moved

Suppose that `main` changes `docs/guide.md` after the three branches started. With `main` as the base, the tool refuses:

<!-- example: moved -->
```text
base revision is not an ancestor of the commit source at /operations/0/source/revision; expected a source that descends from baseRevision, or moved-base analysis
```

**Rebase the branches first, then ask again.** In the example, the rebase of `write-guide` stops at a conflict in `docs/guide.md`. That is the
problem you want to see. If your team does not rebase shared branches, merge `main` into the branch: the tool accepts that too.

You can also ask with the merge base as the base. That answer compares the pieces of work **only with each other**. In the example it is:

<!-- example: mergebase -->
```text
add-discount / write-guide: independent-candidate
```

It says nothing about `docs/guide.md`, which `main` and `write-guide` both changed. Do not use it to decide about a merge into `main`. The
"moved-base analysis" of the message is not offered by the plugin's tool in the commit that was run.

## Notices

> **Conditional.** Keep this section and the one in the guide only if the pilot build has the companion. At the commit that was run it is **not
> built**, and nothing below was tried: it is what [its specification](../../specs/094-companion-notices/spec.md) requires. Check every line on the
> published build, and add the coverage table and the measured rate of false notices. If the build has no companion, delete both sections.

The companion `agent-braid-notify` is a separate, **experimental** plugin. Its state is `advisory`. Nobody gets it without asking: the installer adds
it only with one more option. It needs Claude Code 2.1.358 or later.

```sh
sh ~/braid.sh --host claude --ref <tag> --with-notices   # conditional; pending the published build
"$AB" plugin notices --status                            # conditional: the mode, and what was recorded
"$AB" plugin notices --mode off                          # conditional: turns the notices off
```

- **What it does.** The model gets one experimental notice, sent together with the result of `git merge <branch>` or `git rebase <branch>`; the
  end-of-turn report is recorded and not sent. The notice informs and does not prevent.
- **What it does not see.** Any other form of the command (an option, `git -C`, a compound command, a remote branch), a `git cherry-pick`, a merge
  through `gh`, a write through `Bash`, and any session outside a registered repository.
- **Silence is not an answer.** Its hooks fail open, and you or your administrator can disable them. It is also silent when Claude Code reports a
  directory that is not canonical, when the marketplace is a local path, and right after an update, while two versions are in the cache.
- **Files in common.** Branches that change the same files and merge cleanly give no notice. `plugin notices --status` prints: "Pairs that changed the
  same files and merged cleanly were seen in {n} check(s). A clean merge does not show that the work is independent."
- **Cost.** Every `git` command of the model waits for the check. The end-of-turn check runs in the background.
- **Turning it off.** Disabling the main plugin does not turn it off. The mode is a file of your user account, and an agent with shell access can
  change it. Only advisory text depends on it.
- **Not observed so far.** The notice in an interactive session, parallel hook calls and Linux. The effect on `/plan` was checked only in the
  text of the plugin. Runs with `claude -p` can lose recorded lines.
