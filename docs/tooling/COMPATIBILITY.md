<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Compatibility statement (draft)

**This is a draft of 2026-12-29. It promises nothing until the owner approves this text, and it must not be cited as a promise before that.** An agent
wrote it. The owner fixed the notice period and left the choice of the surfaces to the agent; the owner has not read this page. When it is approved, the date
and the first version that it holds for go here.

It is for people who write scripts, host configurations or programs against Agent Braid. It lists the surfaces that keep working, and how long before a removal
you are told.

## The notice period

[Decision 5 of the owner](../development/plans/beta-owner-delegation-20261224.md), of 2026-12-24, word for word:

> 5. **Compatibilidad (AXM-10).** Preaviso de retirada de 180 días y al menos una versión publicada, lo que sea más
>    largo. Tú fijas las superficies cubiertas.

In English: a removal is announced 180 days ahead and at least one published version ahead, whichever is longer; the agent chooses the surfaces.

How this draft reads it:

- The notice is in the release notes of a published version and in the table of [migration notes](#migration-notes), with its date and what to use instead.
- The time starts when that version is published. That version still has the item.
- The item can go in a later version, when at least 180 days have passed.
- These count as a removal: a listed name goes or changes, a listed argument or option goes or gets another meaning, a new argument becomes required, or a listed
  request version is no longer read.

A version string that ends in `-alpha` or `-draft` can be covered. The string is the name of the format, and this page is the promise.

## What is covered

### MCP tools

The names, and the names of their required arguments. In the plugin each of the seven tools other than `plugin-status` and `workspaces` also takes `workspaceId`.

| Tool | Required arguments | Served |
|---|---|---|
| `plugin-status` | none | by the plugin |
| `workspaces` | none | by the plugin |
| `analyze-work` | `kind`, `request` | always |
| `analyze` | `request` | always |
| `prepare` | `request`, `runDirectory` | always |
| `status` | `plan` | when the operator enabled the runtime |
| `verify` | `plan` | when the operator enabled the runtime |
| `execute` | `plan`, `grantId` | when the operator enabled the runtime |
| `recover` | `plan`, `grantId`, `action` | when the operator enabled the runtime |

What `request` holds is covered for `analyze-work` only ([below](#requests-of-analyze-work)). What `plan` holds is not covered.

### Results

| Version | What has it | Covered |
|---|---|---|
| `agent-braid-plugin/v0.2` | the answer of every tool call in the plugin | the fields `schemaVersion`, `workspaceId`, `operation`, `status`, `summary`, `result`, `evidenceRefs`, `limits` and `provenance`; the four values of `status`: `ok`, `refused`, `unknown` and `error` |
| `agent-braid-tooling/v0.1` | the answer of every tool call in the portable server | the same without `workspaceId` |
| `agent-braid-tooling/v0.2` | the resource `agent-braid://capabilities` of the portable server | the fields `schemaVersion`, `envelopeSchemaVersion`, `tools`, `resources`, `prompts`, `deprecatedPrompts`, `mode` and `limits`. The numbers in the last one are [not promised](#what-is-not-promised), and the three deprecated prompt names are [open](#open-the-old-prompt-names) |
| `0.1.0-alpha` (`reportVersion`) | the analysis report, from `analyze-work` and from the commands `analyze` and `analyze-git` | the required fields of [its schema](../../schemas/0.1.0-alpha/analysis-report.schema.json) and the four classes: `independent-candidate`, `ordered`, `conflicting` and `unknown` |

`result` can hold a reference to an evidence artifact in place of a large value. A program must accept both.

**The portable server** is the one that `agent-braid tooling serve` starts. Its tools and the format of its answers are covered. That command and its options are not:
its own help calls them experimental, and they can change or go in any version. A host configuration that must keep working uses the plugin,
whose command `plugin serve` is [covered](#commands).

### Requests of `analyze-work`

| `kind` | Version that is read | Schema |
|---|---|---|
| `aim` | envelope `analysisInputVersion` `0.1.0-alpha`; records `aimVersion` `0.2.0-draft`, alone, in a list or in the envelope | [input](../../schemas/0.1.0-alpha/analysis-input.schema.json), [record](../../schemas/0.2.0-draft/agent-interaction-metadata.schema.json) |
| `git` | `gitAnalysisRequestVersion` `0.1.0-alpha` | [git](../../schemas/0.1.0-alpha/git-analysis-request.schema.json) |
| `units` | `unitsRequestVersion` `0.1.0-alpha` | [units](../../schemas/0.1.0-alpha/units-request.schema.json) |

The [request contract](../../specs/069-aim-request-authoring/contracts/analyze-work-request.md) has the details. The recorded `aim` requests that alpha.7 accepted stay accepted
([ADR 0038](../adr/0038-analyze-work-request-contract.md)). `units` came with alpha.8.

### Registry

| Format | Covered |
|---|---|
| `agent-braid-plugin-registry/v0.2` | read and written |
| `agent-braid-plugin-registry/v0.1` | read, and migrated by `plugin setup` after a preview. It is never written |

An **older** version of the plugin is not promised to read what a newer one wrote.

### Commands

This list is closed: the names, these options, and exit status 0 for a command that did what was asked and another status for one that was refused.
In the plugin the command is `launch`, in the Python package `agent-braid`. In the Python package `plugin serve` needs the optional extra `tooling`; without it the
command is refused.

| Command | Options and arguments |
|---|---|
| `plugin register` | `--home`, `--plugin-root`, `--repository`, `--dry-run`, `--yes` |
| `plugin setup` | `--home`, `--plugin-root`, `--source-root`, `--worktree-root`, `--remove`, `--apply`, `--preview-digest`, `--telemetry`, `--prune-stale`, `--enable-runtime`, `--disable-runtime`, `--grant-store` |
| `plugin workspaces` | `--home`, `--plugin-root`, `--source-root`, `--worktree-root`, `--remove`, `--apply`, `--preview-digest`, `--enable-runtime`, `--disable-runtime`, `--grant-store` |
| `plugin discover` | `--home`, `--plugin-root`, `--search-root`, `--current`, `--max-entries`, `--max-depth` |
| `plugin doctor` | `--home`, `--plugin-root`, `--host`, `--project` |
| `plugin delete-data` | `--home`, `--plugin-root`, `--dry-run`, `--yes` |
| `plugin serve` | `--home`, `--plugin-root` |
| `telemetry status` | `--format` |
| `telemetry report` | `--format` |
| `telemetry export` | `--format`, `file` |
| `telemetry merge` | `--format`, `file` |
| `telemetry purge` | `--format` |
| `analyze` | `--format`, `--telemetry`, `input` |
| `analyze-git` | `--format`, `--telemetry`, `--provenance-output`, `--allow-moved-base`, `--textual-merge`, `input` |

`plugin doctor` has status 0 also when something is left to do, and 1 when its `verdict` is `failed`. `plugin register` and `plugin delete-data` have 1 when you
answer no. Any option that is not in the table, such as `--system-one` and `--lightning` of `plugin setup`, is experimental.

**Experimental and not covered:** every other command. Today these are
`analyze-trace`, `audit-isolation`, `check-ownership`, `execute-git-run`, `execute-policy-run`, `expand-ownership`, `forecast`, `grant-policy-run`, `harness`,
`inspect-policy-run`, `lightning`, `plan-git`, `plugin hook-check`, `plugin legacy`, `plugin notices`, `prepare-git-run`, `prepare-policy-run`, `propose-exchange`, `prototype-git`,
`recover-git-run`, `recover-policy-run`, `report-recovery`, `system-one`, `telemetry audit-logs`, `tooling`, `trace`, `verify`, `verify-exchange`, `verify-git`,
`verify-git-run`, `verify-plan`, `verify-policy-plan` and `view`.
They can change or go in any version.

## What is not promised

- **The same answer.** An answer can become stricter: a pair that was `independent-candidate` can be `unknown`, `ordered` or `conflicting` in a later version, and no
  notice is given. `analysisId` is a digest of the whole report, so it changes with it.
- **That a request is always answered.** A refusal for safety is not a break. A later version can refuse a repository layout, a state of a working tree, a
  configuration of Git, an old version of Git, or a question that its kind cannot answer. The release notes say so, without a notice period.
- **No additions.** A new tool, field, option, reason, code or optional property can come in any version. A program must ignore what it does not know. The schema of the
  report allows no unknown property, so use the schema of the version that wrote the report.
- **Texts:** `summary`, reasons, messages, descriptions of tools, names of skills, and the text that a command prints. Also the JSON of the
  `plugin` and `telemetry` commands, the codes of a refusal, and the format of an exported telemetry file.
- **Files** that Agent Braid keeps, other than the registry, and the Python modules.
- **Time and limits:** how long a call takes, how many run at once, and how large an input or a result can be.
- **That a version stays available or safe.** Alpha.9 was withdrawn. Nothing here is a statement of scientific validity or a permission to merge.

## Open: the old prompt names

The portable server still serves `agent-braid-analyze`, `agent-braid-plan` and `agent-braid-evidence`, the old names of the prompts `analyze`, `plan` and `evidence`.
They are marked as deprecated, with removal in `agent-braid-tooling/v0.3`. Whether and when they go is the owner's decision, **due on 2027-04-25 and
not taken** ([SPEC-060](../../specs/060-portable-prompt-names/spec.md), OQ-1). Until then they stay. This draft announces no removal, and it does not decide how the notice
period applies to them. The plugin has no prompts since alpha.4.

## Migration notes

What a caller can notice, from alpha.7 on. The full lists are in the notes of [alpha.8](NATIVE_PLUGINS.md#release-notes-for-010-alpha8), [alpha.9](RELEASE_NOTES_ALPHA9.md) and
[alpha.10](RELEASE_NOTES_ALPHA10.md). None of these versions had a notice period. No version in the tables above changed its name in this time.

| From | Change | What to do |
|---|---|---|
| alpha.8 | `analyze-work` also takes `kind` `units` | Nothing. Alpha.7 refuses it |
| alpha.8 | An `independent-candidate` pair whose two records have only declared evidence has the new property `completenessBasis`, and the `analysisId` of that report changes with it | Take the new schema of the report. Do not compare an `analysisId` between versions |
| alpha.8 | A refusal goes on after the old text with the place and the accepted form. A path that does not exist is `refused`, no longer `unknown` | Read `status`, not the text |
| alpha.8 | `plugin setup --lightning` can write `lightning` to the registry | Before you go back to alpha.7: `plugin setup --lightning off` |
| alpha.8, alpha.10 | `telemetry export` writes batch version 3 from alpha.8 and 4 from alpha.10 | Merge a batch with the version that wrote it, or a later one. Older batches are still read |
| alpha.9 | `plugin setup --system-one advise` can write that value to the registry | Before you go back to alpha.8: `--system-one shadow` or `off` |
| alpha.10 | Stricter answers: the report has the rule set `path-overlap-footprints-v2` and the method `path-overlap-footprint`. A path inside another is a conflict, and a doubtful pair is `unknown` | Take the new schema. Ask again where you kept an old `independent-candidate` |
| alpha.10 | A `git` pair in `analyze-work` has the new property `textualMerge`, and the provenance has `textualMerge`, `mergeBase` and `baseTextualMerge` | Take the new schemas |
| alpha.10 | A base that has moved on is accepted in `analyze-work`. The command `analyze-git` still refuses it without `--allow-moved-base` | Add the option if you want it |
| alpha.10 | A `units` request whose tasks share no file is refused (`units-cannot-answer-independence`) | Send `kind` `aim`. The refusal carries `constructedRequest` |
| alpha.10 | In an `ok` answer to `units`, `constructedRequest` is a reference to the evidence artifact, and for a large report the whole `result` is | Read the artifact at `uri` |
| alpha.10 | A name that is both a tag and a branch is refused | Give `refs/heads/<name>` or `refs/tags/<name>` |
| alpha.10 | Uncommitted work is refused where the repository configures a `clean` or `process` filter or defines a hook in its configuration | Commit it and give the branch |
| alpha.10 | Repositories made with `--shared`, `--reference` or `--separate-git-dir`, some layouts with links inside `.git`, and a worktree that was moved by hand are refused | Follow the remedy that `plugin doctor` names |
| alpha.10 | Old evidence of `analyze-work`, `analyze`, `status` and `verify` can go while the connection is open (`Owned evidence expired`) | Read an artifact soon, or repeat the call |
| alpha.10 | A parallel call waits up to 30 seconds and can then be refused with `admission-busy` | Send the same call again |
| alpha.10 | `plugin doctor` has `verdict` and `problems`, and status 1 when the verdict is `failed`; it was 0 | Read `verdict` |
| alpha.10 | A relative `AGENT_BRAID_HOME` is refused, a relative or empty `XDG_DATA_HOME` is ignored, and `launch` drops the relative entries of `PATH` | Use absolute paths |
| alpha.10 | New commands: `plugin register` and `plugin delete-data` | Nothing. `plugin setup` stays |
| after alpha.10 | `telemetry purge` deletes only with `--yes`. Without it, it names the directory, the files and their sizes on standard error and exits with 2 | Add `--yes` to a script that means it. Alpha.10 and earlier do not have the option and delete at once |
| after alpha.10 | With `AGENT_BRAID_HOME` set, local telemetry and the harness spans are in `telemetry/` and `otel-spans/` of that directory. A value that is not an absolute path is refused | Nothing without the variable. With it, read the earlier counters with `env -u AGENT_BRAID_HOME agent-braid telemetry report` |
| after alpha.10 | `plugin delete-data` for a home that is not the default one keeps, and lists, what all homes share: telemetry and spans written without the variable, viewer tokens and leftovers in the temporary directory. It also lists what a killed analysis left | To delete those too, delete the default home |
| after alpha.10 | `plugin doctor --host` also reports a second source of the same server or skills, so the verdict can be `action-required` where it was `ok`. The exit status does not change | Follow the remedy that it names |
| after alpha.10 | `plugin-status` and the full `plugin doctor` report have the new field `store.location` in `telemetry`. `telemetry.activeMode` is `off` as soon as the consent is withdrawn | Take the new field |
| after alpha.10 | The plugin and the Python package no longer have eleven Python modules of the laboratory: `harness_containment_macos`, `harness_host_claude`, `harness_hosts`, `harness_hosts_native`, `harness_qualification_probes`, `harness_quota`, `harness_t014_native`, `harness_transport_claude`, `m4_real_workload`, `m4_real_workload_trials` and `tooling_measurements`. No command, tool or skill uses them. Alpha.10 has them | Nothing, unless you import them. Python modules are [not promised](#what-is-not-promised); a checkout still has them |
| after alpha.10 | `check-ownership`, `report-recovery`, `expand-ownership` and `audit-isolation` ([experimental](#commands)) read Git as an analysis does, without the user's Git configuration except the ignore file. `check-ownership` refuses, and `report-recovery` calls `unknown`, a working tree (also one with no change) where the repository configures a `clean` or `process` filter or defines a hook in its configuration. `report-recovery` also calls `unknown` a working tree with files in a submodule, and one with an index entry marked assume-unchanged or skip-worktree (what a sparse checkout left out does not count). `check-ownership` refuses a working tree with such a mark (Git sets it itself under `core.ignoreStat`) and lists a submodule with files as `unknown`, so the unit is `partial`. A Git older than 2.31 is refused (`audit-isolation` answers `unknown`), and so is a repository that Git accepts only through `safe.directory`. A file that a filter or a line-ending setting of the user would change can count as changed | Commit the work and give the commit (`--source <unit>=commit:<revision>`). For the submodule, look with `git status` |
| after alpha.10 | A repository that was answered can be refused: one where another user of the computer, other than root, can change the way to the checkout, the checkout's top directory or its Git data ([the whole list](../../SECURITY.md#what-the-git-analysis-still-trusts)). Examples are a directory above that everybody or a shared group can write (without the sticky bit), a checkout or a Git directory with mode 777 or with a group that has another member and may write (`core.sharedRepository`), one that belongs to another user, an access list that lets another user write, and on macOS a volume that ignores ownership, as an external disk does from the start, when another account of the Mac is in the group `staff`. This holds for registration, `analyze-work` with kind `git`, `analyze`, `prepare`, `execute` and `analyze-git`; a hook check is silent. `status`, `verify` and `recover` go on, with the reason in `limits` | `agent-braid plugin doctor` names the directory and prints the command that closes it, for example `chmod go-w <directory>`. Where others have to write there, work in a clone of your own. Finish a run that was started before you move its checkout |
| after alpha.10 | `analyze-git` accepts only what the tools accept as [a checkout whose Git data is its own](NATIVE_PLUGINS.md#where-the-git-data-of-a-root-is). A clone with `--shared` or `--reference`, or a directory made with `--separate-git-dir`, was answered and is refused, with the reason and the remedy. So is a directory that is a Git directory itself, without a `.git` entry | Follow the remedy that it prints, or use an ordinary clone |
| after alpha.10 | `plan-git`, `prototype-git`, `check-ownership`, `report-recovery`, `expand-ownership` and `audit-isolation` ([experimental](#commands)) refuse the same places as `analyze-git` in the two rows above: one that another user of the computer can change, and a checkout whose Git data is not its own, such as a clone with `--shared` or `--reference`. The four ownership commands do so also for each working tree that they are given. `audit-isolation` calls the repository `unknown`, and `report-recovery` a unit whose working tree is refused | `plan-git` and `prototype-git` print the remedy. The other four print only the reason, without a path (`audit-isolation` none): `analyze-git` with the same path prints the place and the remedy. An ordinary clone below your home is accepted |
| after alpha.10 | `plugin register`, and `plugin setup` and `plugin discover` with a relative path, refuse or leave out a repository that is reached through a link that another user of the computer, other than root, can change. They took the repository that the link led to. The `agent-braid tooling` commands ([not covered](#what-is-covered)) refuse such a directory too, and the tools refuse such a path in a request. A link of your own or of the system, such as `/tmp` on macOS, is accepted where it was | Give the path of the repository itself. A workspace that is registered already stays registered |
| after alpha.10 | The activity viewer (`agent-braid view`, not covered) takes hooks and open links on a [private socket](../../specs/061-activity-viewer/contracts/ui-security-privacy.md#the-private-socket) and no longer on its port. Hooks that alpha.10 or earlier printed get `410`, and their events are not shown. With the viewer stopped they still send the event and the ingest token to whatever has the port | Stop the viewer, start it with `agent-braid view serve --rotate-token`, print the hooks again with `agent-braid view env --host claude --port <port>`, and put them in the settings in place of the old ones |
| after alpha.10 | `prepare_attempt` of the Python module `tooling_capture` asks in another way whether the candidate checkout is clean. It now refuses a checkout with a filter, a hook in its configuration or a submodule, or whose `core.worktree` names another directory. A checkout whose only difference is CRLF under `core.autocrlf=true` is clean now; it was dirty | Give a plain checkout without these. No command uses the function, and Python modules are [not promised](#what-is-not-promised) |
| after alpha.10 | `lightning run` also stops with `paid-route-refused` when `CLAUDE_CODE_USE_FOUNDRY` is set. The check of the environment that a host gets refuses that name and `AWS_BEARER_TOKEN_BEDROCK`, which the command refused before | Run it without these variables |
| after alpha.10 | Braid Lightning takes more text for a credential: GitLab tokens, `ghr_`, a JWT of three parts, more Slack prefixes, a private key with its body and a PGP one, and each known form also after an escape or an underscore and percent-encoded. The scan of host output also takes a value of 16 or more characters with a digit after the word `token`, a path included. A trace or an export has a mark there or is refused with `redaction-incomplete`, and a `lightning run` whose host output has one is refused with `credential-leak`. Ordinary text of these forms goes too. `redactionVersion` of an export is another one | Nothing. Do not take a changed `redactionVersion` for changed content |
| after alpha.10 | An output file is refused in a directory where another user of the computer, other than root, can exchange it: `analyze-git --provenance-output` and, [not covered](#commands), the outputs of `plan-git`, `propose-exchange`, `prototype-git`, `analyze-trace` and `check-ownership`. Examples are a directory with mode 777, or a link of such a user on the way ([the whole list](../../SECURITY.md#what-the-git-analysis-still-trusts)). `analyze-git`, `plan-git` and `propose-exchange` also refuse a symbolic link at the name of the output in a directory with the sticky bit, such as `/tmp`, or one that leads to such a place of another user, and an output file that has a second name (a hard link); they make a new file with mode 600, where they used the mask of the user. `/tmp` itself, a directory of your own, your own link in it or on the way, `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/fd/N`, a pipe and an earlier output of your own are accepted where they were. With `/dev/stdout` and a file as the standard output, Linux now keeps what is in the file and writes the output before the report; the report replaced it | Give the path of a file in a directory of your own. Change the mode of the file yourself when others have to read it |
| after alpha.10 | The tools `prepare` and `execute` and, [not covered](#commands), the commands that prepare or start a private run and `tooling configure`, `install` and `update` refuse such a directory for the run, the grant store and the host configuration. `recover`, `verify` and `status`, and the commands for a started run, go on | Use a directory of your own |

A version after alpha.10 adds its rows here before it is published.

## Tests

[`tests/test_compatibility_statement.py`](../../tests/test_compatibility_statement.py) compares this page with the code, in both directions for the commands. It fails when a listed item is missing in the code
or on this page. For each surface it also takes one item away on purpose and checks that this is found. Most tests of the surfaces were there before:

| Surface | Tests |
|---|---|
| Tools and results | `tests/test_plugin_mcp.py`, `tests/test_tooling_mcp.py`, `tests/test_spec069_compatibility.py` |
| Requests | `tests/test_spec069_alpha7_replay.py` (317 recorded requests of alpha.7), `tests/test_spec069_differential.py`, `tests/test_spec069_units.py` |
| Registry | `tests/test_plugin_registry.py` |
| Commands | `tests/test_plugin_doctor.py`, `tests/test_plugin_register.py`, `tests/test_plugin_delete_data.py`, `tests/test_plugin_registry.py`, `tests/test_tooling_telemetry.py`, `tests/test_analysis.py` and `tests/test_git_adapter.py` have the exit statuses. The names, the options and the refusals that these do not have are in `tests/test_compatibility_statement.py` |
