<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Finding "unsigned release" (medium): does the attestation of `plugin-build.yml` close it?

**Who and what.** This is a review by a model agent (Claude Opus 5.6) that did not write the change. It is not a human review, not an audit by an independent company, and not a proof. It was made on 2026-12-29, on commit `11fb15ef233e28ada7693bf606eb44eae7c50202` of `jayanez/agent-braid` and run 52569342597.

## Verdict

**Closed on conditions of the release. Not closed today: it stays open and medium until conditions C1 to C3 below are met.**

- **What works:** the attestation is real and correctly restricted, and the documented check binds the bytes of a tag to it. For a person who runs that check on an attested release, the missing evidence of origin is supplied.
- **Why that is not enough yet:**
  1. No published release has an attestation. The newest tag is alpha.10, and `plugin-dist` still serves alpha.9.
  2. The finding says that whoever controls the repository can change what the tag or branch gives. For a user who only installs, that is still true: no host and no installer checks the attestation.
  3. Tags, releases and `plugin-dist` have no protection on GitHub.
- **Severity:** I keep medium. On the scale of the review the effect is code execution on the user's machine, but it needs control of the repository or a stolen credential of it. After C1 to C3 the rest is low.

## What is attested

| Question | Answer |
|---|---|
| Bytes | Two files per variant: the release inventory `agent-braid-<version>-files.sha256` and the source archive. The build, its `treeSha256` and the uploaded `.tar.gz` are not subjects themselves; the build is covered through the inventory |
| Inventory | SHA-256 and path of every file of the tag, `README.md` included: 7,504 lines here. It does not cover executable bits, the package commit or the text of the tag. The attested `package-inventory.json` lists the bits, and `plugin doctor` compares them |
| Identity | Certificate for [`.github/workflows/plugin-build.yml@refs/heads/develop`](../../../.github/workflows/plugin-build.yml), GitHub's OIDC issuer, GitHub-hosted runner, source commit `11fb15ef…`, trigger `push`; in the public Rekor log. It is the workflow's identity, not the owner's |
| Permissions | The workflow has `contents: read`. Only the `attest` job has `id-token: write` and `attestations: write`. It checks out nothing and runs nothing from the repository or the package. Actions are pinned by commit |
| Platforms | Only the Linux artifacts, in three variants (`none`, `inbox`, `full`). Each carries both the macOS and the Linux runtime |

**macOS.** The published candidate is the Linux artifact, so macOS users are covered by the same attestation. The artifact built on macOS is not attested and not published. I compared the two `none` builds:

- The source archives are identical.
- The builds differ in two files. `provenance.json` records another build interpreter, and `package-inventory.json` lists the hash of that file.
- The runtime and code files are equal.

**Can something else get such an attestation?**

- **A pull request:** no. The job is skipped for it (seen in run 52557770418). A fork gets no write permission.
- **Another branch of the repository:** somebody with push access can change the workflow there and get an attestation, but it names that branch. `--source-ref refs/heads/develop` refuses it. The documented commands have that option; a bare `gh attestation verify --repo` does not protect against this.
- **Another workflow:** no other workflow at this commit asks for these permissions, and `--signer-workflow` refuses one that would.
- **`develop` itself:** every build of it is attested, also several commits with one version. Today's inventory is named `0.1.0-alpha.10` although it is not the published alpha.10. The check therefore depends on the right source commit.
- **Another job of the same run:** the macOS `none` job installs packages without hashes while artifacts of the run can still be replaced. I consider this theoretical and low; the runbook names it.

## Verified for real

I downloaded the two `none` artifacts, compared them, executed nothing of them and deleted them. The conditions were those of the runbook: repository, signer workflow, source ref, source commit, no self-hosted runner.

| Case | Result |
|---|---|
| Inventory `d9215d81504a9d8780e0f411d83dd8140568b09c23f9d7095462969789769e07` | accepted |
| Source archive `a2af780747024ae50330f8f377193767079beb26404db04e72b637ddba44f4c6` | accepted |
| Inventory with one byte added | refused, no attestation |
| Right file, signer workflow `validate.yml` | refused |
| Right file, source ref `refs/heads/main` | refused |
| Right file, another source commit | refused |
| The uploaded `.tar.gz` | refused, not a subject |
| `provenance.json` of the published alpha.10 tag | no attestation, as documented |

The files of the Linux build match its file list. The inventory is that list plus the SHA-256 of `integrations/plugin-dist/README.md` at the commit.

## From the attested bytes to what users install

- **Before the tag: yes.** [Runbook](../../tooling/RELEASE_RUNBOOK.md) step 4 compares the build and the README with the inventory, and stops unless `gh attestation verify` accepts both files. Step 5 compares the local tag with it.
- **After the push: yes.** Step 6 compares a clone of the public tag. Step 7 runs the check of a user.
- **By anybody later: yes, for a tag.** ["Check a release before you install it" in `docs/tooling/NATIVE_PLUGINS.md`](../../tooling/NATIVE_PLUGINS.md#check-a-release-before-you-install-it) is sound: attestation, then every file, then source commit and version. It needs the GitHub CLI with a login. It could not be tried end to end, because no attested release exists.
- **Moving `plugin-dist`: no.** Step 9 fetches the tag again from GitHub and pushes it to the branch without comparing it. A tag that was moved after step 7 would reach everybody.
- **The scripts do not fill that gap.** `check_public_tags.py` and `qualify_beta_candidate.py` do not look at the attestation. The first compares the installation with the tag, and the tag with its own inventory.
- **`install.sh` does not either.** For Codex and OpenCode it checks the package against the inventory inside that same package. That finds damage, not a forged package with a matching inventory. For Claude Code it checks only the version, and only with a release tag.
- **Users are hardly told.** Only `NATIVE_PLUGINS.md` has the check. `docs/tooling/INSTALL.md`, the pilot administrator guide and the README of `plugin-dist` do not link to it.

## What a stolen push token can still do

State of the repository read on 2026-12-29: `develop` is protected (pull request, `validate` check, administrators included, no force push), but with 0 required approvals. `plugin-dist` is not protected. There are no rulesets. Immutable releases are off.

1. **Push anything to `plugin-dist`.** Everybody who installs or updates without `--ref` gets it. Nothing in the project would notice.
2. **Move a published tag.** Only a user who runs the check would notice.
3. **Replace the release assets and the source commit on the release page.** Changed bytes still fail the check. To pass it, the attacker needs an attested build of `develop`.
4. **Bring a change into `develop`,** if the token may also open and merge pull requests. The result would be attested and pass the check with its own commit. It would be visible in the public history. I did not test whether the code-owner rule stops this with 0 approvals.

## Conditions that close it

**C1. An attested release, checked in public.**
- Runbook step 4 ends without error for both files, on the source commit of the release.
- After step 7, the commands of "Check a release before you install it" run in a new directory against the public tag and end with `the tag is what the workflow attested`.
- *Proof:* that output, the source commit, package commit and inventory SHA-256, in the acceptance record on `develop`. The guide should tell users to compare the commit with that record, because the release page can be edited by whoever holds the token.

**C2. Published tags cannot move.** The owner does this in the repository settings before the release is published:
- turn on immutable releases. GitHub documents that they lock the tag and the assets, and that a tag name cannot be used again;
- add a ruleset for tags `agent-braid--v*` that blocks updates and deletions, for the time between push and publication and for older tags.
- *Proof:* `gh api repos/jayanez/agent-braid/immutable-releases` says `"enabled": true`, the ruleset is listed, and `gh release view <tag> --json isImmutable` or the releases API says that the release is immutable.
- In `docs/tooling/RELEASE_RUNBOOK.md`, step 7: `gh release upload --clobber` cannot work any more. Create a draft with both assets, check them, then publish. A wrong asset after that means a new version.

**C3. The default channel is checked and watched.**
- *Runbook step 9, before the push:* verify the attestation of the inventory again, compare a fresh clone of the tag with it, and require that the commit is the one of the acceptance record. Push that commit by its number, not by the name of the tag.
- *Runbook step 9, after the push:* compare a clone of `plugin-dist` with the same inventory.
- *Ruleset for `plugin-dist`:* block force pushes and deletion. The procedure never needs either.
- *A small scheduled workflow on `develop`,* read-only: it fails when the tree of `plugin-dist` is not the tree of a published immutable release that passes the documented check. This makes a change of the branch noticeable; no setting prevents one by somebody who holds the owner's token.
- *Instead of the scheduled workflow:* `install.sh` and the installation pages can name an immutable release tag by default in place of `plugin-dist`. Existing installations that follow the branch would still need the watch.

**If the release does not move `plugin-dist`:** the default installation stays on alpha.9, which has no attestation. The finding can then be closed for the new tag only. It stays medium for the default channel, so "0 medium open" is not met for a release that offers that channel. Either move the branch under C3, or stop offering the default channel in the installation texts and `install.sh`.

**Texts to correct with it (low, not a condition):**
- link the check from `docs/tooling/INSTALL.md`, `docs/pilot/ADMIN_GUIDE.md` and `integrations/plugin-dist/README.md`. The last one is in the inventory, so change it before the source commit;
- the [note of 2026-12-29 in the security review](security-review-alpha10-20261227.md#note-of-2026-12-29-on-the-unsigned-release) says that no attestation has been made yet. Now one has;
- after the release, say "attested by the build workflow, not signed by the publisher" where the texts say only "not signed".

## What stays after that (low)

There is no signature of a person. The hosts verify nothing. A holder of the owner's full administrative access can change settings and `develop`. The attestation trusts GitHub and every job of the run. It says nothing about the quality of the code or which variant was chosen; `check_notices_release.py` checks the variant.

**[Decision 10](beta-owner-delegation-20261224.md).** With this verdict the finding counts as one open medium. It may be counted as closed only when the proofs of C1 to C3 exist.

## Not checked

- The user check from beginning to end on a real release, because none is attested.
- The attested `inbox` and `full` files: I read their digests in the log, but did not download or verify them.
- The second build run of this commit that the runbook asks for: only one run of it was found.
- An attestation made from another branch: the refusal was tested with another ref on a valid file, not with a hostile one.
- Whether a token without administrator rights can merge into `develop`, and which tokens exist.
- What each host does when a branch or a tag moves. No host was started.
- The code inside the pinned actions, and the content of the package.
- Whether immutable releases can be applied to releases that are already published. The GitHub page that I read does not say.
- The text of decision 10 itself: I used the wording given with the task.
