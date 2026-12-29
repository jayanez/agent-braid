<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Withdrawal of the SPEC-065 qualification of 2026-12-15

**Decided by the tech lead agent under the owner's delegation of 2026-12-24.**

- **Written:** 2026-12-29. **In effect:** from the moment when the pull request that adds this file is merged into `develop`. The time of
  that merge is the time of the withdrawal. Before it, nothing here has effect.
- **Pull request of this record:** `[PENDING: number, known when it is opened]`.
- **Model, as evidence and not as authorship:** Claude Opus 5.6 wrote this record. The plan that it follows was judged by Claude Fable 5.2
  in [another record](spec-065-judgement-20261229.md), sections 4.2 and 5. Both are model work. No person reviewed this text.

The owner decided the withdrawal. The agent only chooses its moment, and that is what this record does. It puts in effect decision 2 of the
[owner's delegation](beta-owner-delegation-20261224.md#2-the-18-decisions):

> 2. **SPEC-065.** Retiro, sin renovarla, la cualificación del 2026-12-15. La retirada surte efecto cuando la anotes
>    en un registro fechado que cite esta línea, justo antes de abrir los PR que corrigen pr-1049 y pr-1363 y no
>    antes; hasta entonces no se edita ningún archivo que SPEC-065 hashea o fija por bytes. Esos PR se fusionan antes
>    de fijar el commit candidato de la beta y actualizan el registro de límites de SPEC-092. Esta decisión sustituye
>    el límite de fecha `2027-01-14T14:51:03Z` de AXM-06 y AXM-P. El piloto sale con esos archivos intactos y nombra
>    los dos hallazgos como límites conocidos. Después de la retirada no hay sesión nativa de laboratorio hasta una
>    cualificación nueva, que solo emito yo. SPEC-048 T008-15 caduca con ella.

## What it does

1. The qualification of 2026-12-15 is withdrawn and not renewed. Its record is
   [issuance-2026-12-15.json](../../../specs/065-native-claude-containment/evidence/qualification/issuance-2026-12-15.json), SHA-256
   `7f2286e7264d725d35cf286e5aab833a58ef6d6088a53a083c6711cd27401f37`. Its two trusted hashes are not accepted any more, also where a script
   still names them: containment `1c5b514bd798ad50fd7b01d4a8e25c24c6381dcfd83cb533c30bbbb0a742809b` and host
   `aa0cc4695df1118b962167e3d0f460fe740944a65b4e933e93cac84fe855d98e`.
2. The older issuances were superseded before. None of them comes back.
3. **No native laboratory session runs until there is a new qualification, and only the owner issues it.** The sessions of a new
   qualification attempt (`scripts/har_t009_attempt.py` and its launcher) are part of that new qualification: they too wait for the owner.
4. The verdict T008-15 of SPEC-048 ends with the qualification.
5. The date `2027-01-14T14:51:03Z` in AXM-06 and AXM-P is replaced by this withdrawal. Nothing else in those rows changes.
6. From the merge on, the files that SPEC-065 pins can be edited for the corrections of the [triage](spec-065-residuals-20261229.md) and its
   [judgement](spec-065-judgement-20261229.md). The scripts of the laboratory are not edited.

## What it does not do

- It issues no qualification and authorizes no session. `executionAuthorization` stays false.
- It does not amend the constitution, and it does not change a requirement, a threshold or evidence. The issuance and its bundles stay as they
  are: they say what was true then.
- It does not say that the qualification was wrong. The triage names no session that left its limits.
- The approval of SPEC-065 covers `spec.md` as it was reviewed at `a768e6d3`. The status note of today changes the hash of that file and not the
  approved scope. This line is the separate dated note that decision 9 asks for. The review record is not edited.

## The condition of time

The owner's text gives one condition: just before the corrections of `pr-1049` and `pr-1363` are opened. The order "the rest of T4, T5 and T10
first" comes from the plan. The [judgement](spec-065-judgement-20261229.md#5-the-precondition-of-the-record-of-decision-2) reads it so: every
line that needs no session and no release is merged before this record. The [ledger](beta-progress.md) has that decision, dated 2026-12-29.

Merged, read in `develop` at `712c20ca` on 2026-12-29:

| Line | Merged by | Where it shows |
|---|---|---|
| T5-step-1c, 1d, 1g to 1j, T5-acc-1c: the release tools | #2121, 2026-12-29T16:57:53Z | `install.sh`, `tests/test_plugin_installer.py` |
| T5-step-3c: a dated line, the qualification has the OpenCode steps | #2123, 2026-12-29T19:28:48Z | `scripts/reproduce_native_plugin.py` |
| T5-step-6b: what Codex does with `plugin-dist`, read in its source and not observed | #2123 | `docs/tooling/NATIVE_PLUGINS.md`, "Update, pin, roll back, uninstall" |
| T5-step-8b: more time for one test | #2123 | `tests/test_system_one_verified_stdio.py` |
| T4-issue-447: the page and its test | #2123 | `docs/tooling/ONBOARDING.md`, `tests/test_onboarding_docs.py` |
| T10-6: names and hooks, from the public source | #2123 | `docs/tooling/NATIVE_PLUGINS.md`, "Together with ECC" |
| Baseline of the qualification workflow: alpha.9 and alpha.10. The changed workflow was not run | #2123 | `.github/workflows/plugin-qualification.yml` |

The eight laboratory modules also left the package before this record: #2122, 2026-12-29T18:11:29Z.

Open. These lines are not done, and this record does not call them done:

| Line | What it needs |
|---|---|
| T3-corr-step1-b; the receipt of T4-issue-447; the rest of T10-6; SPEC-046 T022 and T023 | a session of a host and the owner's sign-in |
| SPEC-046 T024 | the candidate. Its check 5 needs the published tag |
| The texts of the lighter package | the version change, in the last pull request before the freeze |
| T10-2a, one package for each platform | not met. The owner is told in the ledger |

Those that need a session still have to end before the candidate, by the owner's own sentence. Check 5 of T024 cannot, because it needs the tag
of that candidate.

## The drivers, and the line that must not be typed

The code does not read this record. By reading, and without a run, this is what the three drivers do between this record and the first correction:

| Driver | What it does |
|---|---|
| `scripts/har_t008_unit.py` | refuses: its window ended on 2026-12-22T23:59Z |
| `scripts/har_t014_cohort.py` | refuses: its admission names the issuance of 2026-11-17 |
| `scripts/har_otel_h1_run.py` | **still accepts the issuance.** It starts only after the owner types one line at the terminal |

The line that must not be typed:

```text
yes har-otel-h1 run <attempts> <commit> <issuance> subscription
```

- **At the head of `develop`** this gap closes with the next pull request. It changes `harness_containment_macos.py` and
  `harness_host_claude.py`, which the environment hash covers, so the drivers then refuse with `environment-drift`.
- **In an older commit nothing closes it before the date.** A checkout or an installed copy of a commit from before the corrections accepts the
  issuance until it ends by its own date, `2027-01-14T14:51:03Z`. No edit of `develop` reaches it. Rule 3 above holds there too, as a rule only.
- The drivers are not edited. An edit would not reach the older commits either
  ([reasons](spec-065-judgement-20261229.md#42-the-gap-between-steps-1-and-2)).

**For the owner.** The laboratory machine can have launchers that root installed under `/usr/local/libexec/braid/` (`t008-launch.sh`,
`t009-launch.sh`, `t014-launch.sh`, `h1-launch.sh`), each with its copy of the code (`repo-<commit>`) and its rule in `/etc/sudoers.d/`. They can
be removed now, and only the owner can do it. The head of each `scripts/har_*_install.sh` has the undo line; for `t009-launch.sh` it is in the
[quickstart](../../../specs/065-native-claude-containment/quickstart.md) of SPEC-065. No agent looked at that machine for this record, so what is
installed there is not known here.

## What follows

1. The corrections of `pr-1049` and `pr-1363`, alone, right after this record, with the limits record of SPEC-092.
2. Then the other corrections of [section 3.4](spec-065-judgement-20261229.md#34-order-of-the-pull-requests), before the candidate commit is fixed.

Each one adds a dated file under `specs/065-native-claude-containment/evidence/post-withdrawal/` with the old and the new SHA-256 of each pinned
file that it changes, and says that no qualification covers the new bytes. That directory, and not this file, has the numbers of those pull requests.

The first of them also ends condition (f) of the delegated freeze of [SPEC-082 T016](../../../specs/082-harness-task-qa-infra-controls/tasks.md), "no
SPEC-065-hashed file changes before 2027-01-14T14:51:03Z". Decision 2 replaces that date in AXM-06 and AXM-P and not there. So from that change on
the open box of T016 cannot be ticked by the delegated route and waits for the owner. No condition is relaxed.

Texts and code that speak of the time before this record and stay as they are: the heading "Decision 2 is not in effect yet" of the
[owner's delegation](beta-owner-delegation-20261224.md), which says what was true on its day, and `scripts/spec080_cycle2.py`, which keeps the twelve files
as they were until 2027-01-14 for the second cycle of SPEC-080. That cycle ended without a session, and no batch of it is authorized.

**How to undo it:** the withdrawal is not undone by a revert. A new qualification by the owner is the only way back to native sessions.
