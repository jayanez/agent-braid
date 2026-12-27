# Contract: agent-braid-s1-episode/v0.2

Owner decision 2026-11-01 (SPEC-066 REQ-003 enrichment). v0.2 supersedes
[v0.1](episode-v0.1.md) as the schema the observer writes. v0.1 lines already in
a store stay valid and readable: the validator accepts both schemas, and
`system-one report` aggregates both (per-schema counts under `schemas`).

One episode is a single JSON object on one line (UTF-8, canonical: sorted keys,
no insignificant whitespace, no NaN or infinity, no duplicate members). The S1.5a
shadow observer writes it after a successful, report-bearing `analyze-work` (AIM
or Git) or `analyze` result (SPEC-066 REQ-003). The current runtime `analyze`
result carries no interaction report, so today it yields no episode; a
report-bearing `analyze` result is recorded with `analysisKind` `aim`. An episode
never reaches an MCP envelope.

## Inputs

The MCP adapter (`tooling_mcp._shadow`) hands three things to the off-request
worker. It passes them by reference and does no other work on the request path:

1. the final System 2 report (or the encoded evidence artifact that holds it)
2. the request object the adapter already validated
3. the configured `source_root` resolved path string, used only for the salt
   below

The worker reads the request and never changes it. It never re-runs Git or the
analyzer.

## Top level

Unchanged from v0.1 apart from `schemaVersion`. v0.2 adds no identifying
top-level field.

| Field | Type | Rule |
|---|---|---|
| `schemaVersion` | string | Exactly `agent-braid-s1-episode/v0.2` (`.../v0.1` accepted for legacy lines with v0.1 pairs) |
| `episodeId` | string | Random UUID4, lowercase. Not derived from any input |
| `day` | string | UTC date, `YYYY-MM-DD` |
| `surface` | string | `mcp` |
| `operation` | string | `analyze` or `analyze-work` |
| `analysisKind` | string | `aim`, `git` or `units` (SPEC-069 T014: a `units` episode is derived from the constructed AIM records and the report; it holds no declaration text) |
| `analyzer` | object | `{version, ruleSet}`, each matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` |
| `operationCount` | integer | 1–64 |
| `pairCount` | integer | 0–2016 |
| `classificationCounts` | object | The four System 2 classes, summing to `pairCount` |
| `pairsRecorded` | integer | 0–64; pairs beyond 64 are dropped deterministically in report order |
| `pairs` | array | `pairsRecorded` v0.2 pair objects |
| `systemOne` | object | As in v0.1 (status, reason, backendId, manifestDigest, decisionPoint `DP-1`, answers, elapsedMicros) |
| `executionAuthorization` | boolean | Exactly `false` |

Caps, the 50 ms budget (now also covering feature derivation and salting),
worker semantics, retention and refusal reasons are unchanged from v0.1.

## Pair object

The v0.1 fields keep their v0.1 meaning, except that `effectKinds` is now filled.

| Field | Type | Rule |
|---|---|---|
| `system2` | string | `independent-candidate`, `ordered`, `conflicting` or `unknown` |
| `system2Determinate` | boolean | `false` only for `unknown` |
| `reasonCodes` | array | Closed set: the seven v0.1 codes and the codes added on 2026-12-24 (see Reason codes) |
| `constraints` | array | Closed constraint vocabulary from v0.1 |
| `coverage` | array | Sorted subset of `complete`, `partial`, `unknown` |
| `sharedResourceCount` | integer | 0–4096 |
| `effectKinds` | null or object | `{left, right}`: sorted per-side sets over `read`, `write`, `call`, `transform`, `emit`, `delete`, `deploy`, `unknown`. Null when unavailable (see sources) |
| `dependency` | boolean | Whether an explicit dependency path orders the pair |
| `observedOutcome` | null | Always `null` (S1.5b joins outcomes separately) |
| `resourceClasses` | object | `{left, right}`: each an object with exactly the seven class keys, giving the count of that side's resources in each class, each 0–4096 |
| `sharedResourceClasses` | object | The seven class keys, counting the pair's shared resources; the sum equals `sharedResourceCount` (at least 4096 when capped) |
| `maxDepth` | integer | 0–16: the highest path segment count over the pair's path resources, capped at 16; 0 when no resource is a path |
| `sameParentDirCount` | integer | 0–4096: the number of (left resource, right resource) path pairs with the same immediate parent directory (the root counts as a parent), capped |
| `topDirOverlap` | boolean | True when some left and right path resource with at least two segments share the first segment |
| `resourceHashes` | null or object | `{left, right, shared}`: each a sorted, deduplicated list of at most 32 pseudonyms (the 32 lowest), each exactly 16 lowercase hex characters. Null when no salt is available |

### Sources of per-side values

- **Side resources.** The report's `operations[].resources` for the pair's
  `left` and `right` instance. **Shared resources.** The interaction's
  `sharedResources`. Both kinds of analysis provide these.
- **AIM `effectKinds`.** For each validated AIM record in the request, the union
  of `kind` over its `declared`, `inferred` and `observed` effects. These are
  the actual record kinds.
- **Git `effectKinds`.** The Git request carries no effects, and the adapter
  records only its effect map. The report's resources fix the kinds exactly:
  `git_adapter._record` writes `git://…` resources only with kind `write`, and
  `git-unsupported://…` resources (deleted, unsupported-status or uncertain
  paths) only with kind `unknown`. A resource with any other scheme makes that
  side unavailable, and the pair records `null`.
- `effectKinds` is `null` when no request was handed off (AIM), or when either
  side is unavailable.

## Reason codes

Amended 2026-12-24. The first seven codes are the v0.1 set and keep their
sentences. The others were added for the analyzer rule set
`path-overlap-footprints-v2` and for the Git adapter. A v0.2 line may hold any
code below; a v0.1 line may hold only the first seven. A version that predates
this amendment refuses a line with a later code, counts it as an invalid line
and reads the rest of the store.

The set was widened in place on purpose: `schemaVersion` stays `0.2`, so the
version does not tell a line written before the amendment from one written
after it. The consequence is for a store that two builds share. The earlier
build does not read the lines that hold a later code, does not rewrite them,
and shows the loss only in its count of invalid lines. Use one build per store,
or read a shared store with the later build.

The table is exact: each sentence is compared byte for byte and never stored.
Every sentence is a constant of
`agent_braid/analysis_reasons.py`, copied literally into
`system_one_shadow.REASON_TABLE`; a test holds the two tables equal. Several sentences may
share a code. `analyzer.ruleSet` tells which rule set produced a line, so
`disjoint` and `shared-read-only` are read together with it.

| Code | Sentence |
|---|---|
| `dependency-order` | An explicit dependency path orders the operations. |
| `shared-write` | At least one exact shared resource has a write-like effect. |
| `partial-coverage` | At least one effect footprint is partial or unknown. |
| `external-effect` | External, transforming, destructive, or unknown effects require adapter semantics. |
| `disjoint` | Complete exact-resource footprints are disjoint. |
| `shared-read-only` | Complete exact-resource footprints have no write conflict. |
| `read-version` | Read-version preconditions remain point-of-use obligations. |
| `overlap-write` | At least one overlapping resource path has a write-like effect. |
| `disjoint` | Complete path-aware footprints are disjoint. |
| `shared-read-only` | Complete path-aware footprints have no write conflict. |
| `no-effects` | At least one operation has no declared, inferred, or observed effect. |
| `path-collision` | At least one pair of resource paths differs only in ways that some file systems ignore, such as letter case. |
| `ambiguous-path` | At least one pair of resource paths mixes path schemes that cannot be compared. |
| `ambiguous-path` | At least one pair of resource paths names two different repository scopes. |
| `ambiguous-path` | At least one pair of resource paths mixes an absolute path with a relative one. |
| `ambiguous-path` | At least one resource path has a parent-directory segment. |
| `ambiguous-path` | At least one resource path has glob characters. |
| `ambiguous-path` | At least one resource path has a percent escape. |
| `ambiguous-path` | At least one resource path has a backslash. |
| `ambiguous-path` | At least one resource path has a number sign that may start a fragment. |
| `base-drift` | The base changed paths that a source changes; rebase first. |
| `base-drift` | A source adds a file to a directory that the base has removed since that source started, so merging one source can change how Git merges the other; bring that source up to date with the base, then ask again. |
| `base-textual-conflict` | Git reports a textual merge conflict between a source and the base tip. |
| `textual-conflict` | Git reports a textual merge conflict between the two sources. |
| `textual-clean` | Git reports a clean textual merge; that does not show the operations are independent. |
| `textual-unavailable` | The textual merge check was not available. |
| `textual-unavailable` | The two sources started at different commits of the base, between which it deleted or renamed a path or changed one and put it back, or which are not in line, and the two were not merged as text, so a conflict is not ruled out; bring both up to date with the base or ask with fewer sources, then ask again. |
| `source-merged` | A source is already merged into the base and shows no change of its own. |
| `merge-base-ambiguous` | A source has more than one merge base with the base revision. |
| `history-incomplete` | The Git history needed to compare a source with the base is incomplete. |
| `source-ancestry` | One source commit is an ancestor of the other. |
| `source-ancestry` | The two sources share commits that the base revision does not hold, so their changes from the base do not show what each did after those commits; order them, or ask with a base revision that holds those commits. |
| `external-effect` | One working-tree source marks a path as assume-unchanged or skip-worktree, so Git does not compare its file there, and the other source changes that path, marks it too or can meet it through a renamed directory; clear the mark with git update-index --no-assume-unchanged or with git update-index --no-skip-worktree, then ask again. |
| `external-effect` | One working-tree source holds a change of a path in its index that its files do not show, and the other source changes that path, hides it in its own index or can meet it through a renamed directory; make the files and the index agree on it (commit the files as they are, or take a staged change back with git restore --staged), then ask again. |
| `external-effect` | One working-tree source holds an ignored file, which Git does not read, on a path that the other source changes or holds in its index only; remove it, move it or stop ignoring it, then ask again. |
| `external-effect` | One working-tree source holds another repository or working tree, which Git does not read, on a path that the other source changes, holds in its index only or holds one on too; ask about that working tree as a source of its own, or move it, then ask again. |
| `no-effects` | A working-tree source shows no change yet, so there is nothing to compare; ask again when it holds the work. |
| `history-incomplete` | A working-tree source is in the middle of a merge, a rebase, a patch series, a cherry-pick, a revert or a bisect, so its HEAD and its files do not show the whole of its work; finish that command or abort it, then ask again. |
| `external-effect` | One working-tree source is on a commit that changes a path which its files and its index put back, and the other source changes that path, hides it in its own index or can meet it through a renamed directory; commit the files as they are, or ask about that commit as a source, then ask again. |
| `external-effect` | One working-tree source holds files in the directory of a submodule, where Git is not asked for uncommitted work, and the other source changes that submodule or holds files there too; commit the work of the submodule and of the working tree, then ask with the commits as sources. |
| `external-effect` | One working-tree source holds a directory that Git could not open, on a path that the other source changes, holds in its index only or cannot show either; give your user access to it or move it, then ask again. |
| `external-effect` | One working-tree source holds something that no listing of Git names, such as an empty directory, a named pipe or a name in another letter case, on a path that the other source changes; move it or remove it, then ask again. |
| `external-effect` | Git reported a problem while it read a working-tree source, so its changes may not all show; run git status there, correct what it names, then ask again. |

`dependency` is true only for `dependency-order`. A pair ordered by
`source-ancestry` has `system2` `ordered` and `dependency` false. The DP-1 rule
still answers `likely-independent` only when every code of the pair is
`partial-coverage` or `read-version`, so no added code makes a pair eligible.

The sentences about what a working-tree source hides or does not hold yet, about
one that a command left unfinished, and about two sources that share commits which
the base revision does not hold were added on 2026-12-26 and 2026-12-27; the
`textual-unavailable` sentence about a renamed path and the `base-drift` one about a
removed directory, on 2026-12-27. They add no
code: a line that holds them is one that every
build of this contract reads. Their codes, `external-effect`, `no-effects`,
`history-incomplete`, `source-ancestry`, `textual-unavailable` and `base-drift`, are outside the two that the DP-1
rule accepts, so a pair with such a sentence is never advised
`likely-independent`. A pair with the second `source-ancestry` sentence has
`system2` `unknown`.

## Path rules

These rules are deterministic and depend only on the resource string. They are
evaluated in memory, and the resource string itself is never stored.

**Path view.**
1. Remove a leading `scheme://authority/` prefix, where the scheme matches
   `^[A-Za-z][A-Za-z0-9+.-]*://` and the authority runs to the next `/`. So
   `git://<repo-id>/src/a.py` becomes `src/a.py`.
2. Cut the text at the first `?` or `#`.
3. If the remaining text contains neither `/` nor `.`, the resource is not a
   path. For example, `db:users`, `users` and `git://repo/` are not paths.
4. Otherwise, split on `/` and drop empty and `.` segments. The last segment is
   the basename and the others are directories. Comparisons are lowercase.

A non-path resource is class `other`. It contributes 0 to `maxDepth` and does
not count towards `sameParentDirCount` or `topDirOverlap`.

**Classification.** The first matching rule wins, in this order:

| Order | Class | Rule |
|---|---|---|
| 1 | `lockfile` | Basename exactly one of `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`, `uv.lock`, `Pipfile.lock`, `Cargo.lock`, `go.sum`, `Gemfile.lock`, `composer.lock` (case-insensitive) |
| 2 | `generated` | A directory segment in `dist`, `build`, `out`, `target`, `node_modules`, `__pycache__`, `generated`; or the basename contains `.min.`, or its stem has `generated` as a whole word delimited by start, end, `.`, `_` or `-` (`foo.generated.ts`, not `regenerate.py`) |
| 3 | `test` | A directory segment in `test`, `tests`, `__tests__`, `spec`; or the basename matches `test_*`, `*_test.*` (the stem ends in `_test`), `*.test.*` or `*.spec.*` |
| 4 | `docs` | Extension `.md`, `.rst`, `.txt`, `.adoc`; or a directory segment `docs`. Exception checked first: `requirements*.txt|.in` and `constraints*.txt|.in` dependency manifests are `config` |
| 5 | `config` | Extension `.json`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.conf`, `.env`; or a dotfile basename (starts with `.`) |
| 6 | `src` | Extension `.py`, `.js`, `.ts`, `.tsx`, `.jsx`, `.go`, `.rs`, `.java`, `.kt`, `.c`, `.h`, `.cpp`, `.cs`, `.rb`, `.php`, `.swift`, `.m`, `.scala`, `.sh` |
| 7 | `other` | Anything else, including every non-path resource |

Examples:
- `node_modules/yarn.lock` is `lockfile`
- `tests/build/helper.py` is `generated`
- `tests/fixtures/data.json` is `test`
- `docs/conf.py` is `docs`
- `.github/workflows/ci.yml` is `config`
- `assets/logo.png` is `other`

The extension is the suffix after the basename's last `.`, as returned by
`os.path.splitext`. A basename that is only a dotfile name (such as `.env`) has
no extension and matches rule 5 as a dotfile.

## Pseudonym construction

1. **Secret.** The store directory holds `salt.key`, a file of 32 random bytes
   (`os.urandom`) with mode `0600`. The observer creates it on first use, under
   the store lock: it writes and fsyncs `salt.key.tmp` (`O_CREAT | O_EXCL |
   O_NOFOLLOW`) and links it into place, so a crash never publishes a partial
   secret. A torn `salt.key` that is otherwise the store's own (regular, private,
   owned, single link, wrong size) is replaced under the lock. Every read applies the
   same checks as the other store files: no symlink, a regular file with a
   single link, owned by the user, no group or other permission bits, and
   exactly 32 bytes. The store's filename rule recognizes it as the store's own,
   alongside `store.lock`, so it is neither a day file nor an unrelated
   leftover. If it is otherwise unusable, busy, or the store refuses, no salt is
   available, hashes are `null`, and the process counts `salt-unavailable`.
2. **Repo salt.** `repo_salt = HMAC-SHA256(secret, b"agent-braid-s1-repo\0" +
   fsencode(source_root))`. `source_root` is the resolved path string of the
   configured source root, handed off from `ToolingConfig`.
3. **Pseudonym.** The first 16 hex characters of `HMAC-SHA256(repo_salt,
   resource_string)`, where `resource_string` is the exact report resource string,
   UTF-8 encoded. System 2 resource identity is exact-string equality, so the
   pseudonym is per exact string. A Git `git-unsupported://` resource includes its
   operation's query, so it differs per operation.

When no salt is available, or no source root was handed off, `resourceHashes`
is `null`. All other features are still recorded.

## Never present

The following never appear:
- resource names and paths
- instance or attempt identifiers
- analysis identifiers and input digests
- repository names and the source-root path
- prompts and reason sentences
- host names and user names
- the secret and the repo salt

The secret and the source root never appear in episodes, reports, logs, status
output or error text.

The validator refuses any string outside the closed vocabularies, except
`episodeId`, `day`, `backendId`, `manifestDigest`, and the 16-hex pseudonyms in
`resourceHashes`. `system-one report` prints counts only and never prints
pseudonyms.

## Privacy statement

The pseudonyms are pseudonymous **within the local machine**:
- The same resource string in the same configured repository always maps to the
  same pseudonym.
- The same string under a different source root maps to a different pseudonym.
- Without `salt.key`, pseudonyms cannot be linked to a resource by guessing
  common paths.

The salt never leaves the machine and the store is never uploaded.
`system-one purge` deletes `salt.key` with the day files and lock. Pseudonyms in
any day file that was copied elsewhere then become unlinkable to new episodes.

This is not anonymity. Anyone holding both the store and `salt.key` can test
candidate paths. Whether the pseudonyms are retained beyond S1.5 is decided by
their ablation in S1.5d. If they carry no measured value, they are removed.
