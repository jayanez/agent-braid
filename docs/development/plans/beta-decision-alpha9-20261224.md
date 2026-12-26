<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Known defects of alpha.9: withdrawal rule and public disclosure

Decided by the tech lead agent under the owner's delegation of 2026-12-24. This is not an owner decision.

**Status: in effect since 2026-12-24.** The independent refutation of section 4 agreed, with corrections that are applied. The owner's
[decision rule](beta-owner-delegation-20261224.md#4-who-does-what-and-how-decisions-are-made) asks for it before an irreversible
decision is applied. The branch with this record was not pushed, and the release page was not changed, before that.

- **Prepared by:** Claude Opus 5.6, 2026-12-24.
- **Refutation attempted by:** a Claude Fable 5.2 that did not write or review this change. On a disagreement, the more conservative
  option of each part would have applied.

## 1. Evidence

Run on 2026-12-24 on macOS arm64 with Git 2.54.0, on the files of the tag `agent-braid--v0.1.0-alpha.9` (commit
`fb6db542f547db28df41ea34e7bbe997ed09c81a`), in an empty home directory, through the plugin's own MCP server and with no host
session. The repositories were made for the test.

| Check | Result |
|---|---|
| Two branches that `git merge-tree` reports as a conflict | the answer was `independent-candidate` |
| Repository A registered, and the server started with `GIT_DIR` set to repository B | the answer had the file names of B |
| Control: the same request without `GIT_DIR` | no classification and no file name of B |
| Uncommitted worktree of a repository whose configuration names a `clean` filter | the filter command ran during the analysis, as it does in a normal `git diff` |
| `core.fsmonitor`, a user-level filter that `.gitattributes` selects, and a nested repository at a submodule path | each one ran its command. The refuter ran plain `git` with the same commands and flags that the analyzer uses, and not the package. A second reviewer repeated it with the same result |
| A request whose base branch has moved | refusal with no reason. Found by reading the code, not observed |
| Is alpha.8 a good earlier version? | no. Its `git_adapter.py` and `analysis.py` are the same bytes as in alpha.9. It was compared and not run. Alpha.7 shows both defects when its package is run at library level (refuter's check, 2026-12-24) |

## 2. Is alpha.9 withdrawn?

The [instruction](beta-owner-delegation-20261224.md#7-confirmatory-measurement-stops-and-withdrawal-of-a-build) says that a
published build is withdrawn if a false "independent" answer is reproduced on it. It makes no exception for alpha.9.

- **Another reading was possible.** The owner knew these defects when he wrote the rule: step 3 of his order lists them. He also
  keeps `plugin-dist` on alpha.9 and asks for updates from alpha.9. So the rule could cover only the builds that this plan
  publishes.
- **Decision: the rule covers alpha.9.** This is the literal and more conservative reading, and it contradicts none of the
  owner's other lines.

| Part of the rule | How it is applied |
|---|---|
| Mark the pre-release as withdrawn, with the reason | The notice of section 5 goes at the top of the release page, and `README.md` and `docs/STATUS.md` point to it. Decision 9 allows a correction of that page |
| Move `plugin-dist` back, if it had moved | It has not moved. It stays on alpha.9, as the owner says. New default installations still get alpha.9, and the notice says so |
| Tell the owner | [For the owner](beta-progress.md#for-the-owner), and a direct message from the orchestrating agent |
| Publish the negative result | [Section 4 of the data note](../../tooling/DATA_AND_LICENSE_NOTE.md#4-known-defects-of-alpha9) and the notice |
| Fix it afterwards | T1 and T2 of the [plan](beta-plan-20261224.md), for `0.1.0-alpha.10` |

**The commands that `git` runs are not counted as a second reason to withdraw.** For uncommitted worktrees the analysis runs
`git diff` and `git ls-files` with the user's normal configuration. So `git` runs what that configuration names: `clean`
filters (from the repository's configuration, or user-level ones such as Git LFS that the repository's `.gitattributes`
selects), `core.fsmonitor`, and the configuration of a nested repository at a submodule path. A clone does not bring
repository configuration; it can bring `.gitattributes` and a submodule entry. In each case tested, a plain `git status` in the
same place runs the same command, so the analyzer gives an attacker nothing that normal use of `git` does not. It is a
hardening gap of the analyzer, which should not run them, and not a critical or high finding by itself. This is a judgement of
the author and the refuter, not a severity rating; the security review of pilot condition 13 rates it. The false answer alone is
enough to withdraw. The refusal without a reason is a usability defect.

**Correction of 2026-12-26.** The paragraph above is incomplete: it names only uncommitted work. The security review of the pilot build reproduced
the same class of defect on commits, and the tech lead agent then ran it on the package files of alpha.9, at library level, with the same result. A repository whose own configuration names a program, and which holds a specially made tree, could
make the analysis start that program; and a diff could start the external diff of a checked-out submodule. An independent Fable that did not write the
review rated it medium, and not critical or high: a plain clone carries no such configuration, ordinary use of `git` in such a directory runs
programs of the repository anyway, and [SECURITY.md](../../../SECURITY.md) takes the user's own file system and Git as trusted. So it is no new reason to withdraw, and alpha.9
was withdrawn already. The safe use is the same: register only repositories that you trust. Fixed in the source for `0.1.0-alpha.10`.

The tag and the files of the release are not deleted: the update and rollback tests need them. **To undo it:** remove the notice.

## 3. Are the unfixed defects described in public?

**This is irreversible.** Text that was pushed to a public repository cannot be taken back. [SECURITY.md](../../../SECURITY.md)
asks reporters not to disclose an exploitable vulnerability in a public issue, and private reporting is enabled in this
repository.

**Decision: yes, with the level of detail of the data note.**

- People who have alpha.9 can protect themselves today: start the host without `GIT_*` variables, and do not use
  `independent-candidate` as permission to merge.
- The owner's rule asks to publish the negative result, and a security reader needs it before an installation.
- To use the `GIT_DIR` defect, someone must already control the environment in which the host starts. The false answer needs no
  attacker at all. This is a judgement of the author and not a severity rating.
- The commands that `git` runs are described too. Its safe use is one line: register only repositories that you trust.
- **Against it:** no fixed version exists yet, and `plugin-dist` still installs alpha.9.

**The conservative option, if the refutation had disagreed (not used):**

1. The data note, this record and the notice keep the effect and the safe use, and lose the conditions that reproduce each
   defect.
2. The details go to a private security advisory until a fixed version is published.
3. The current branch is not pushed, because its earlier commits have the details. The reduced text goes in a new branch.
4. The reduction covers all the text of the pull request: the data note, this record, the notice, the quote of step 3 in
   section 8 of the delegation record, step 4 of the plan, the ledger and the new `ROADMAP.md` lines.

## 4. Independent refutation

| Field | Value |
|---|---|
| Model | Claude Fable 5.2 |
| Date | 2026-12-24 |
| Section 2, withdrawal and weight of the `clean` filter defect | agree with changes: the decisions stand, three texts were inaccurate and are corrected here |
| Section 3, disclosure | agree, at the level of detail of the data note: effect, trigger and precaution, with no ready-made steps |
| Section 5, notice | agree with changes: two sentences were inaccurate and are corrected here |

The refuter reproduced the false answer, the `GIT_DIR` defect and the filter defect on the package files of alpha.9, at library
level. It did not check the defects through the MCP server, on Linux or in a host session, nor the refusal without a reason.

## 5. Notice for the release page

Applied on 2026-12-24, at the top of the page. The page also still said "candidate, not published" and "Nothing is tagged or
published", which had been wrong since 2026-11-16. The same edit corrected them, and the lines that named alpha.8 as the
published version and as the rollback target.

> **Withdrawn on 2026-12-24: do not use this version for new installations.** Two defects were reproduced on this build:
>
> - It can answer `independent-candidate` for work that conflicts. Do not use that answer as permission to merge or to run work
>   in parallel.
> - If the host starts with `GIT_DIR` set, a Git analysis can read a repository that is not registered. Start the host without
>   `GIT_*` variables (for example, not from a Git hook, where `git` sets them).
>
> Register only repositories that you trust. When it analyses uncommitted work, `git` runs the commands that its configuration
> names for that repository, as a normal `git status` does: for example `clean` filters, including user-level ones such as Git
> LFS that the repository's `.gitattributes` selects, and `core.fsmonitor`.
>
> No fixed version is published yet. Alpha.8 has the same analyzer and Git adapter files, and alpha.7 shows both defects, so
> going back does not help. The default installation still gives this version. The tag and the files stay available for update
> and rollback tests.
