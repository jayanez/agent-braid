<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Release runbook of the native plugin

For the maintainer who cuts a candidate of the native plugin and publishes it as a tag with a GitHub pre-release. This page decides
nothing: who may publish and what a release needs are in [GOVERNANCE.md](../../GOVERNANCE.md) and in the plan of that release. Background on the build
and its checks is in [NATIVE_PLUGINS.md](NATIVE_PLUGINS.md#build-a-local-distribution-maintainers).

**A candidate that is published by tag and pre-release does not move `plugin-dist`.** That branch is what everybody gets who installs
without `--ref`, or updates such an installation. Moving it is a separate decision and a separate step ([step 9](#9-move-plugin-dist-only-when-that-is-decided)).

| Term | Meaning |
|---|---|
| source commit | the commit of `develop` that the build is made from |
| build | the directory that `scripts/build_native_plugin.py` writes: `plugins/`, the catalogs and `.gitattributes` |
| source archive | the corresponding source, in the directory `build-source` beside the build. The package does not have it: `provenance.json` has its SHA-256 and its address in the release |
| digest | the `treeSha256` of the build: one hash over every path, content and executable bit |
| candidate | the Linux artifact of the run of `plugin-build.yml` on the source commit. One artifact carries both runtimes, and exactly its bytes are qualified and published |
| variant | whether the build has the notices companion: `none`, `inbox` or `full`. Only `none` is an ordinary release |

You need: write access to the repository, `gh` with a login, Git 2.31 or later, `bash`, `shasum`, Python 3.12 or later, 5 GB of disk,
and for the qualification on macOS an official copy of the host. Keep one private directory for the release, outside every repository.

## 1. Set the version

In one pull request to `develop`:

1. `VERSION` in `scripts/build_native_plugin.py`; the same text in `integrations/agent-braid-notify/.claude-plugin/plugin.json`, in the
   example of `--ref` in `install.sh`, in `tests/test_plugin_package.py` and, with the name of the new notes, in `tests/test_pilot_docs.py`, and in every installed path, example and
   statement about the current version that `git grep -n '<old version>' -- docs/pilot docs/tooling install.sh integrations scripts` shows.
   A record of what was measured or observed on the old version keeps its number, and so do the notes of that version.
2. The Python package has a version of its own (`pyproject.toml`, `agent_braid/__init__.py`). Change it only for a release of that package.
3. New release notes, `docs/tooling/RELEASE_NOTES_ALPHA<N>.md`, marked as a draft: what changed, how to install, update and go back, the known
   limits, what was checked on which system, and what [GOVERNANCE.md](../../GOVERNANCE.md) asks of every release, with its `independent_validation` state. Link them from
   `NATIVE_PLUGINS.md`.
4. If the published version to update from is another one now: `BASELINE_VERSION` and `BASELINE_SHA256` in
   `.github/workflows/plugin-qualification.yml`, and the default of `--baseline-version` in `scripts/qualify_beta_candidate.py`.
   `BASELINE_SHA256` is the digest of all the files of the tag, with its `README.md` (0.1.0-alpha.10 has none). So it is not the `treeSha256` of the build, which has no such file. In a clone
   of the repository that has the tag, this prints it:

   ```sh
   BASELINE=$(mktemp -d)
   git archive "agent-braid--v<published version>" | tar -x -C "$BASELINE"
   python3 -B -c 'import sys
   from pathlib import Path
   from scripts.build_native_plugin import tree_digest
   print(tree_digest(Path(sys.argv[1])))' "$BASELINE"
   ```

Merge it when the CI is green. No product file may change between this commit, the source commit, and the publication: each change needs a new build and
every later step again.

## 2. Build twice

The merge starts `plugin-build.yml` on `develop` (or start it by hand: `gh workflow run plugin-build.yml --ref develop`). It builds each variant
twice on both systems, compares the files, runs `plugin doctor`, the false-safe corpus and `scripts/reproduce_native_plugin.py` on the build, and uploads
it for 14 days. The digest is in the summary of the run.

Start the workflow a second time by hand before `develop` moves, because it takes the tip, so that you have two artifacts of two runs of one commit.
Then, in the private directory, put this in a file and run it with `bash`:

```sh
set -eu
VARIANT=none
RUN_ID=<first run>
SECOND_RUN_ID=<second run>
for run in "$RUN_ID" "$SECOND_RUN_ID"; do
  mkdir "$run"
  gh run download "$run" --name "agent-braid-plugin-ubuntu-24.04-$VARIANT" --dir "$run"
  tar -xzf "$run/agent-braid-plugin.tar.gz" -C "$run"
done
diff -r "$RUN_ID/build" "$SECOND_RUN_ID/build" && diff -r "$RUN_ID/build-source" "$SECOND_RUN_ID/build-source" && echo identical
"$RUN_ID/build/plugins/agent-braid/launch" plugin doctor
```

`gh` must run inside a clone of the repository, or with `--repo OWNER/NAME`. Any difference stops the release. `plugin doctor` must say that
`package.status` is `verified` and show the new `pluginVersion`.

To check the package by hand as the workflow does, without a host (`macos-arm64` or `linux-x86_64`; `CHECKOUT` is a clone at the source commit):

```sh
RUN_ID=<first run> CHECKOUT=<absolute path of the clone>
"$RUN_ID/build/plugins/agent-braid/runtime/macos-arm64/bin/python3.12" -I -B "$CHECKOUT/scripts/reproduce_native_plugin.py" \
  --marketplace "$PWD/$RUN_ID/build" --state-root "$PWD/reproduction" --output "$PWD/reproduction.json" --context "maintainer, no host"
```

## 3. Qualify that build

1. Run `plugin-qualification.yml` from `develop` with the version, the number of the first run, the variant and its digest; once more with `host`
   set to `claude-code` if the first had none. It installs, updates from the published version, goes back to it and uninstalls.
2. On macOS run `scripts/qualify_beta_candidate.py` by hand with `--host claude-code`; its first lines and `--help` give the parameters. `--baseline` is a clone of the published
   tag without its `.git` but with its `README.md`, `--baseline-sha256` the `BASELINE_SHA256` of step 1, `--source-archive` the file in `build-source` of the first artifact, and `--second-build` the build of the other.
3. Exit status 0 is complete, 3 means that a check was not run, 1 that one failed. Say in the release notes which were not run. The checks that need a
   model session spend sessions of an account: start them only when that is decided.
4. `python3 scripts/check_notices_release.py BUILD --variant none` must print `"status": "passed"` and the same digest.
5. Follow the installation page that the release names, line by line, in a new home directory, against a local copy of the build.
6. Have the difference since the last published version reviewed for security by somebody who did not write it.

Whoever decides about the release now judges the records of steps 2 and 3. Without that decision, stop here.

## 4. Prepare the publication

- Put the figures of this build into the release notes: source commit, run numbers, digest and results. Merge them. Only files that are not in the build may differ from the source commit:
  texts, tests, and workflows or scripts that do not make the build.
- `NOTES` is a file with the text of the release page: the release notes with the real tag and commit, without draft marks, and with every
  relative link turned into a full address at a fixed commit, the one that merged the final texts, because a release page does not resolve relative links. It has no local path.
  `<commit>` is the **source** commit: the tag has no `install.sh`. The page also gives the **package** commit, which step 5 makes and prints:
  write it in then, and run the check below again before step 7. A reader compares an installed package with it.
- The tag must not exist yet, and an existing tag is never moved. If something is wrong after step 6, use the next version.

This must print nothing but `ok`:

```sh
if [ ! -s "$NOTES" ] || grep -nEi 'draft: not published|pending the published build|<tag>|<[a-z ]*commit>|/Users/|/home/|/private/' "$NOTES" ||
  grep -noE '\]\([^)]*\)|^ *\[[^]]*\]: .*' "$NOTES" | grep -vE '\]\(https://|\]: https://'; then echo 'NOT READY'; else echo ok; fi
```

Put the next block and the ones of step 5 in one file and run it with `bash`. Put the next block and the ones of step 6 in a **second** file, which you
run only after you have read what the first one printed. Do not paste them: `set -e` closes an interactive shell at the first failed check. Replace the values in angle brackets.

<!-- step: values -->
```sh
set -eu
CHECKOUT=<absolute path of a clean checkout of develop with the final texts>
BUILD=<absolute path of the directory build of the first run, with build-source and files.sha256 beside it>
PUB=<absolute path of a new directory outside every repository>
VARIANT=none
VERSION=<version, such as 0.1.0-alpha.11>
SOURCE=<source commit, 40 characters>
DIGEST=<treeSha256 of the build>
RUN_ID=<first run>
SECOND_RUN_ID=<second run>
PUBLISHER_NAME='<name in the commit and the tag>'
PUBLISHER_EMAIL=<public address of the publisher, for example the noreply address of GitHub>
REMOTE=$(git -C "$CHECKOUT" remote get-url origin)
TAG=agent-braid--v$VERSION
digest() { PYTHONPATH="$CHECKOUT" python3 -B -c 'import sys
from pathlib import Path
from scripts.build_native_plugin import tree_digest
print(tree_digest(Path(sys.argv[1])))' "$1"; }
[ "$(digest "$BUILD")" = "$DIGEST" ]
grep -q "\"sourceCommit\": \"$SOURCE\"" "$BUILD/plugins/agent-braid/provenance.json"
grep -q "\"sourceDirty\": false" "$BUILD/plugins/agent-braid/provenance.json"
ARCHIVE_SHA256=$(shasum -a 256 "$BUILD-source/agent-braid-$VERSION-source.tar.gz" | cut -d ' ' -f 1)
grep -q "\"sha256\": \"$ARCHIVE_SHA256\"" "$BUILD/plugins/agent-braid/provenance.json"
grep -q "/releases/download/$TAG/agent-braid-$VERSION-source.tar.gz\"" "$BUILD/plugins/agent-braid/provenance.json"
(cd "$BUILD" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256) | diff "${BUILD%/*}/files.sha256" -
python3 -B "$CHECKOUT/scripts/check_notices_release.py" "$BUILD" --variant "$VARIANT"
```

## 5. Make the commit and the tag locally

A first try that stopped leaves `$PUB`: delete it before the next. The commit has one file besides the build: `README.md`, a copy of
[`integrations/plugin-dist/README.md`](../../integrations/plugin-dist/README.md), which people see on the page of the branch. Every release takes it, because a published tag
cannot get it later. It names no version. It is not part of the digest, so the comparisons check it against its source and leave it out, and nothing else.

**If the package commit was already made, and pushed or measured as a candidate, do not run this block again:** the time is part of a commit, so it would make
another one, and the records would name a commit that the tag does not. Use the `$PUB` of that time. Check that `git --git-dir="$PUB/publish.git" rev-parse "$TAG^{commit}"`
is the commit of the record, write `git --git-dir="$PUB/publish.git" rev-parse "$TAG^{commit}^"` into `$PUB/parent`, and go on with step 6.

A new bare repository, so that no identity and no object of another checkout is used. The commit has the build and that file as its tree, and the tip of
`plugin-dist` as its parent, so that the branch can move to it later as a fast-forward. It is on no branch.

<!-- step: commit -->
```sh
mkdir -m 700 "$PUB"
export GIT_DIR="$PUB/publish.git"
git init -q --bare "$GIT_DIR"
git config user.name "$PUBLISHER_NAME"
git config user.email "$PUBLISHER_EMAIL"
git fetch -q "$REMOTE" refs/heads/plugin-dist:refs/heads/plugin-dist
PARENT=$(git rev-parse refs/heads/plugin-dist)
[ -z "$(git ls-remote "$REMOTE" "refs/tags/$TAG")" ]          # the tag does not exist yet
GIT_INDEX_FILE="$PUB/index" git --work-tree="$BUILD" add -A -f .
README=$(git hash-object -w --no-filters "$CHECKOUT/integrations/plugin-dist/README.md")
GIT_INDEX_FILE="$PUB/index" git update-index --add --cacheinfo "100644,$README,README.md"
TREE=$(GIT_INDEX_FILE="$PUB/index" git write-tree)
COMMIT=$(git commit-tree "$TREE" -p "$PARENT" \
  -m "dist: Agent Braid $VERSION (source $(printf %.7s "$SOURCE"))" \
  -m "Built from $SOURCE (clean) on develop by run $RUN_ID; byte-identical rebuild in run $SECOND_RUN_ID.
treeSha256 $DIGEST")
git -c tag.gpgSign=false tag -a "$TAG" -m "Agent Braid $VERSION" "$COMMIT"
git log -1 --format='%H%n%an <%ae>%n%cn <%ce>%n%P%n%n%B' "$COMMIT"
unset GIT_DIR
git -c advice.detachedHead=false clone -q --no-local --branch "$TAG" --depth 1 "file://$PUB/publish.git" "$PUB/before"
mv "$PUB/before/.git" "$PUB/before.git"
cmp "$CHECKOUT/integrations/plugin-dist/README.md" "$PUB/before/README.md"
rm "$PUB/before/README.md"
[ "$(digest "$PUB/before")" = "$DIGEST" ]
diff -r "$BUILD" "$PUB/before" && echo "the local tag is the qualified build"
printf '%s\n' "$PARENT" > "$PUB/parent"
```

**Read the output before you go on:** one parent, the public address twice, and no attribution line. A warning of Git that the tag "is not a commit" is harmless: an annotated tag is an object of its own. `.git` is moved out because the digest would count it, and `README.md` is
deleted from the clone for the same reason.

## 6. Push the tag, and only the tag

**This is public and cannot be taken back.** The refspec names no branch, so `plugin-dist` cannot move. Never use `--force`. If the push is cut, run
the values and the second part first: they say whether the tag arrived.

<!-- step: push -->
```sh
git --git-dir="$PUB/publish.git" -c http.postBuffer=524288000 push "$REMOTE" "refs/tags/${TAG}:refs/tags/${TAG}"
```

Then compare what everybody gets with the qualified build (before a second run, delete `$PUB/after` and `$PUB/after.git`):

<!-- step: public-check -->
```sh
PARENT=$(cat "$PUB/parent")
[ "$(git ls-remote "$REMOTE" "refs/tags/$TAG^{}" | cut -f1)" = "$(git --git-dir="$PUB/publish.git" rev-parse "$TAG^{commit}")" ]
[ "$(git ls-remote "$REMOTE" refs/heads/plugin-dist | cut -f1)" = "$PARENT" ]
git -c advice.detachedHead=false clone -q --branch "$TAG" --depth 1 "$REMOTE" "$PUB/after"
mv "$PUB/after/.git" "$PUB/after.git"
cmp "$CHECKOUT/integrations/plugin-dist/README.md" "$PUB/after/README.md"
rm "$PUB/after/README.md"
[ "$(digest "$PUB/after")" = "$DIGEST" ]
diff -r "$BUILD" "$PUB/after" && echo "the public tag is the qualified build"
```

## 7. Publish the pre-release

Directly after step 6, in a clone of the repository, and not "latest". Until this step the address in the package does not answer; its README names the source
commit as the other way to the source. The release has two assets: the source archive, and the SHA-256 of every file of the build. The values of the files above are not set in your shell:

```sh
VERSION=<version> NOTES=<absolute path of the text of the release page> BUILD=<the same as in step 4>
TAG=agent-braid--v$VERSION
SUMS="${BUILD%/*}/agent-braid-$VERSION-files.sha256"
cp "${BUILD%/*}/files.sha256" "$SUMS"
gh release create "$TAG" "$BUILD-source/agent-braid-$VERSION-source.tar.gz" "$SUMS" --verify-tag --prerelease --latest=false --title "Agent Braid $VERSION" --notes-file "$NOTES"
gh release view "$TAG" --json tagName,isPrerelease,isDraft,assets,publishedAt,url
```

Then download the archive as anybody would, without a login, from the address in the public package, and compare it with the SHA-256 there. `PUB` is the one of step 4:

<!-- step: archive-check -->
```sh
PROVENANCE=<PUB>/after/plugins/agent-braid/provenance.json
URL=$(sed -n 's/.*"url": "\(.*-source\.tar\.gz\)".*/\1/p' "$PROVENANCE")
FOUND=$(curl -qfsSL "$URL" | shasum -a 256 | cut -d ' ' -f 1)
if grep -q "\"sha256\": \"$FOUND\"" "$PROVENANCE"; then echo "the public archive is the one of the package"; else echo 'STOP: no archive or another one'; fi
```

If it says STOP, upload the right file with `gh release upload "$TAG" FILE --clobber` and check again. **The archive stays as long as a tag or a branch serves the package,** also
after a withdrawal: the licence asks for the source of what is offered. If it is lost, a build of the source commit makes it again.

Anybody can check a clone of the tag with the second asset: `shasum -a 256 -c agent-braid-<version>-files.sha256`, inside the clone. It covers every file but `README.md`. It
shows a changed file; it does not prove who made the package, because the release is not signed.

## 8. Check it as a user

In a new home directory (`HOME=<new directory>` before each command), from the network and without a session. On macOS, Claude Code asks for the Keychain also with
a new home; `scripts/qualify_beta_candidate.py` shows how to close it (`SHIELD`).

1. Install: `sh install.sh --host claude --ref agent-braid--v<version>`, with the `install.sh` of the source commit (`git show <source commit>:install.sh`). It ends with 2 if the host reports another version.
2. `plugin doctor` with the installed root verifies the package; `plugin workspaces` is empty; `plugin register --dry-run` works.
3. Update: install the previous version by its tag, register a repository (alpha.9 has no `plugin register`: use the preview of `plugin setup`), then
   [change to the new tag](NATIVE_PLUGINS.md#update-pin-roll-back-uninstall). The registration and the results stay.
4. Go back with the same steps and the previous tag. If the previous version has known defects, say so in the release notes.
5. The default installation, without `--ref`, still gives the version of `plugin-dist`.
6. The links of the release page open.
7. Measure the time to a first answer with the tag, on Linux, and with `scripts/measure_first_answer.py` by hand on macOS. The package commit is the line with
   `^{}` of `git ls-remote`, not the tag object:
   `gh workflow run pilot-first-answer.yml --ref develop -f ref=agent-braid--v<version> -f ref_commit=<package commit> -f source=<source commit>`.
   Publish every run, also a failed one.

Then write the acceptance record of the release in the repository: tag object, commit, tree, digest, run numbers, what was observed and what was not.
The [record of alpha.9](../../specs/066-system-one-shadow/release-acceptance-alpha9.md) is an example. Update `README.md`, `docs/STATUS.md`, `NATIVE_PLUGINS.md`, the pages of
`docs/pilot` and `DATA_AND_LICENSE_NOTE.md`: replace `<tag>`, `<commit>` and every "pending the published build". Delete `$PUB`.

## 9. Move `plugin-dist`, only when that is decided

A candidate stops before this step. When a release is to be the default, move the branch to the commit of its tag, as a fast-forward:

```sh
REMOTE=<address of the repository> TAG=agent-braid--v<version>
MOVE=$(mktemp -d)/move.git
git init -q --bare "$MOVE"
git --git-dir="$MOVE" fetch -q "$REMOTE" "refs/tags/${TAG}:refs/tags/${TAG}" refs/heads/plugin-dist:refs/heads/plugin-dist
git ls-remote "$REMOTE" refs/heads/plugin-dist "refs/tags/$TAG^{}"
git --git-dir="$MOVE" push "$REMOTE" "refs/tags/$TAG^{commit}:refs/heads/plugin-dist"
```

The commit of step 5 has the `README.md` of the branch. A tag that was made before that file was tracked (0.1.0-alpha.10) has none: do not move the branch to it. Delete `$MOVE` afterwards.

GitHub refuses it when it is not a fast-forward; then stop. Repeat step 8 without `--ref`. The branch never goes back by a
force push: a bad release is withdrawn as in step 10 and corrected by a new version.

## 10. Withdraw a release

Withdraw it **before** anything else when a false `independent-candidate`, a critical or high security finding, or a loss of data in an update is
reproduced on the published build. The tag and its files stay: people may need them to update and to go back. In a new directory outside the repository, with
`gh` told the repository by `--repo OWNER/NAME` or `GH_REPO`. `withdrawn.md` is a warning with the date, the reason, and what to do now:

```sh
VERSION=<version>
TAG=agent-braid--v$VERSION
gh release view "$TAG" --json body --jq .body > body.md
[ -s withdrawn.md ] && [ -s body.md ] && cat withdrawn.md body.md > new-body.md &&
  gh release edit "$TAG" --title "Agent Braid $VERSION (withdrawn)" --notes-file new-body.md --prerelease
```

Keep the source archive and the other asset of the release ([why](#7-publish-the-pre-release)).

If `plugin-dist` was moved to the withdrawn package, return it to the last good one with a new commit, which has the files of that tag and the tip of the branch as
its parent. Whether the hosts then replace a higher version by a lower one was not tried: check it as in step 8, and say in the warning what a user has to do.

<!-- step: return -->
```sh
set -eu
REMOTE=<address of the repository> GOOD=agent-braid--v<last good version>
PUBLISHER_NAME='<name in the commit>' PUBLISHER_EMAIL=<public address of the publisher>
BACK=$(mktemp -d)/back.git
git init -q --bare "$BACK"
git --git-dir="$BACK" fetch -q "$REMOTE" "refs/tags/${GOOD}:refs/tags/${GOOD}" refs/heads/plugin-dist:refs/heads/plugin-dist
COMMIT=$(git --git-dir="$BACK" -c user.name="$PUBLISHER_NAME" -c user.email="$PUBLISHER_EMAIL" \
  commit-tree "$GOOD^{tree}" -p refs/heads/plugin-dist -m "dist: return to the files of $GOOD")
git --git-dir="$BACK" push "$REMOTE" "$COMMIT:refs/heads/plugin-dist"
```

Run it as a file with `bash`, as in step 4, and delete `$BACK` afterwards.

Then change every page that names the tag, publish the negative result, and correct it in a new version. A user can turn the plugin off with
`claude plugin disable agent-braid@agent-braid --scope user`. Delete a tag only when it holds something that must not be public, such as a secret or
personal data; that does not take it from anybody who has it, and it breaks the update of their marketplace.
