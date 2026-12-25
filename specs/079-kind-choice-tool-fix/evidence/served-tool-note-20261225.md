# SPEC-079: what the served tool says and does after the v4 measurement (2026-12-25)

This note stands beside the [freeze-check record](owner-decision-20261224-freeze-check.md). That record says where
the v4 freeze is checked. This one says how the tool that `develop` serves differs from the tool v4 measured. Nothing
here is the owner's decision. It was decided by a model agent (Claude Fable 5.2) under the owner's delegation of
2026-12-24, and the review of the change belongs to its pull request.

## What v4 measured

A v4 run measures the plugin built from the pinned commit `331a384e` (OD-D). At that commit:

- The plugin and the portable server serve the same `analyze-work` description. It ends with
  `Example: skill agent-braid-analyze.` (sha256 of the whole description
  `91413d63041a4be315fac1433fa252be3163cff8b632a8df2bddcfaa6c51f600`, 330 characters).
- The redirect of REQ-001 names the skill the same way, and it fires for every declaration whose resources are
  different strings with no dependency, whatever the effect kinds.

No measured result, prompt set or freeze record is changed by what follows, and v4 is not reused.

## What `develop` serves now

| Difference | Served now | Why | Undo |
|---|---|---|---|
| Skill name in the plugin's `analyze-work` description | `Example: skill analyze.` (sha256 `b43d41f3cfbdcbbb05b73e502670d3aa1349cc1def086dadbb2df6b017182310`, 318 characters). The portable server keeps the measured text | The plugin packages the skill as `analyze` (SPEC-054); a host that looks for `agent-braid-analyze` in a plugin finds no skill of that name | Remove `analyze_skill` from `plugin_mcp.WorkspaceService` |
| Skill name in the plugin's redirect message | `(copyable example in the analyze skill)`; the portable server keeps the measured text | The same | The same |
| Which declarations are redirected: paths | Only those whose paths the analyzer's path rule decides disjoint. A path inside another is `ok` with `conflicting`; a pair the rule leaves undecided is `ok` with `unknown` | The measured rule compared strings, so `src` against `src/a.py` was sent to `aim` as disjoint work | Restore the string comparison in `tooling_mcp._units_disjoint` |
| Which declarations are redirected: effect kinds | Only those with at least two units free of the kinds `call`, `transform`, `emit`, `delete` and `deploy`. With fewer, the answer is `ok` and every pair `unknown` | Under `aim` with complete coverage the analyzer answers `unknown` for every pair with such a kind, so the redirect sent the caller there for nothing | Remove the `decidable` lines of `tooling_mcp._units_disjoint` |
| `constructedRequest` in an `ok` units result | A reference to the evidence artifact; the redirect still carries it inline | A 32-unit reply was about 510 KB as delivered | Restore the inline branch in `tooling_mcp.ToolingService._envelope` |

## What this means for REQ-001 to REQ-003

- REQ-003 and SC-006 describe the description of the portable server, which is unchanged. The plugin's differs by
  the skill name only. `tests/test_tooling_mcp_descriptions.py` pins both texts.
- REQ-001 says that a declaration with no shared write-like resource and no dependency is refused, and that sharing
  through `read`, `call` or `emit` only is not overlap. That is narrower now, as the table says: a dated addition
  under REQ-001 in `spec.md` records it. SC-001 (two units writing different files) and SC-002, SC-003 hold as written.
- None of these differences was measured in a host session. The confirmatory measurement of the beta measures the
  tool as served then, not v4.

`executionAuthorization` stays false. This note authorizes no run, activates nothing and marks no human evidence as
obtained.
