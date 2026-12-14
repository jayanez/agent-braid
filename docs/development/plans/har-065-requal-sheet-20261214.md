# SPEC-065 re-qualification: owner execution sheet (2026-12-14)

Deadline: the 2026-11-17 issuance expires **2026-12-17T22:19:29Z**. After that the backend refuses
with `qualification-expired`. This sheet narrows [runbook A](har-owner-packet-20261213.md#runbook-a-spec-065-re-qualification-before-2026-12-17t221929z)
to the current state. Runbook A stays the reference for expected outputs and stop conditions.

Not an authorization: every native step is the owner's. The agent only prepares and verifies.

## What changed since the packet

| Packet item | State on 2026-12-14 |
|---|---|
| P1 / gap G-A1 (T012-01/02/03 code) | Ready in draft PR #1981, branch `claude/har-065-requal-t012`, head `03332c81`. Four reviews (correctness, simplification, quality, security), then two fix rounds. The security re-check is **GO** ([recheck-t012-requal-20261214.md](../../../specs/065-native-claude-containment/evidence/recheck-t012-requal-20261214.md)). CI green. **Not merged**: merging voids the 2026-11-17 issuance. |
| P4 / gap G-A3 (`config_dir` cleanup) | **Closed by code.** Every run now purges the session state under the lock before the child starts, keeping `oauth-token`, `.claude.json` and `policy-limits*`. The bound check runs after that purge. Delete nothing by hand. |
| G-A5 (scope) | Owner decision 2026-12-13: T012-01/02/03 only. |
| G-A6 (founder question) | Needed. The probe catalog hash moves (`c8952ac3…` → `2d0273b8…`), so the standing rule FD-20261114-STANDING sends issuance back to you as a guided question at step A10. |

## Step 0. On the Mac, before anything else (about 10 minutes, nothing native)

In your own Terminal and checkout, not as root:

```sh
cd "$HOME/Repos/Personal/agent-braid"
git fetch origin claude/har-065-requal-t012
git switch --detach FETCH_HEAD
git log -1 --format=%H        # must print 03332c81... or a later head the agent names
python3 -m unittest tests.test_harness_containment_macos.SupervisedRunTests
python3 -m unittest tests.test_harness_containment_macos tests.test_harness_qualification_probes tests.test_harness_hosts_native
git switch -                  # back to your branch
```

Expected: `OK`, with some tests possibly skipped. These are the macOS-only checks of:
- the purge, the pre-run purge and the lock;
- a killed leaver no longer blocking the purge;
- BSD flags, `O_SYMLINK` and APFS devices, which no Linux runner can exercise.

Any failure: STOP and send the output to the agent. Do not merge, and do not start step 2.

Then run the checks of runbook A.2 (macOS version, `braidlab` account, hashes, `sudo -l`). One change to A.2: a
`config_dir` count above 65 or above 4 MiB is **no longer a stop**, because the run purges the session state first.
Send the listing to the agent only if the run later refuses with `config-dir-over-bound`. That would mean a
non-session directory is large.

Quota precondition (NC-6), checked on claude.ai → Usage:
- 5-hour window below 90 %;
- weekly window at most 80 %;
- extra usage off.

## Step 1. Tell the agent "go" when you can do steps 2 to 8 in one sitting (about 1 to 2 hours)

The agent then does the following:
1. Marks #1981 ready.
2. Merges `develop` into it if needed and waits for green CI.
3. Merges it. This needs your explicit permission for the merge command, as for #1962.
4. Gives you:
   - `COMMIT`: the 40-character merge commit on `develop`;
   - `ATTEMPT`: the attempt label, `t009-<date of the attempt>a`.

From the merge on, no native Claude session runs until the new issuance (steps 9 to 11).

## Steps 2 to 8. Runbook A, steps A2 to A8, unchanged

| Step | Who | What |
|---|---|---|
| A2 | you | Root-owned code copy at `COMMIT` (block A2 of runbook A). |
| A3 | you | Install the launcher with the pins (quickstart step H1) and send the printed SHA-256 to the agent. |
| A4 | agent | Render the launcher from `COMMIT` and compare. Any difference: STOP. |
| A5 | you | `sudo -n /usr/local/libexec/braid/t009-launch.sh check $ATTEMPT` |
| A6 | agent | Read `dry-run.json` and `self-check.json`, then confirm in writing before A7. |
| A7 | you | `sudo /usr/local/libexec/braid/t009-launch.sh run $ATTEMPT`. Type the usage card (`now`) before and after each of at most 3 sessions. Keep the console text. |
| A8 | you | Copy the bundle into the checkout and write `SHA256SUMS` (block A8 of runbook A). |

What is new in the run record, so a refusal is not a surprise:
- `config-dir-busy`: another lab step holds the lock. Wait, then retry with the same label.
- `config-purge-failed`: the purge could not empty a session directory. STOP and send the output.
- `config-dir-over-bound`: more than 64 entries or 4 MiB remain after the purge, or a link or special file was found. STOP and send the listing.
- `configPrePurgedNames` and `configPurgedNames` list which session directories had entries. They confirm residual R-PURGE-4 on the first bundle.

Stops and the rule "do not run `run` again" are as in runbook A.7. A not-qualified or inconclusive bundle is a valid result and is kept.

## Steps 9 to 11. Verification and issuance

| Step | Who | What |
|---|---|---|
| A9 | agent | `verify_bundle` on the copied bundle (must print the run's `bundleSha256`); result record. |
| A10 | you, as founder | Guided question (draft below). Your answer is recorded verbatim. |
| A11 | agent | Issuance record, verification record, repin (`scripts/har_t008_unit.py`, `tests/test_harness_hosts_native.py`: the negative test of 2026-11-17 stays, and a positive test for the new environment is added). Evidence PR. |
| A12 | you | Merge the evidence PR. Then close #865 and the HAR.1 milestone (packet section 5). |

### Draft of the A10 question (the agent fills in the bundle facts)

> Re-qualification `<ATTEMPT>` of SPEC-065 at `<COMMIT>` produced bundle `<bundleSha256>`:
> - `<n>/32` probes, with effects credential / filesystem / network / process `<state each>`;
> - quota delta `<Δ>`;
> - HOST-01 `<hostFunctional>`;
> - differences from `t009-20261117c`: `<list or none>`.
>
> What changed since the last issuance:
> - the probe catalog (`c8952ac3…` → `2d0273b8…`, T012-01/02);
> - the backend module (T012-03 purge, bound and lock), so the environment hash moves;
> - the security re-check is GO with residuals R-PURGE-3/4/6/7.
>
> The standing rule of 2026-11-14 requires an unchanged catalog, so this comes to you. Issue for 30 days on these terms (NC-9 triggers including the session kind), or not?

Options offered:
- issue for 30 days;
- do not issue (the bundle is kept and the 2026-11-17 issuance expires);
- ask for changes first.

## If something goes wrong

- **Before the merge (step 0 or step 1):** nothing is lost. The 2026-11-17 issuance remains valid until its expiry.
- **After the merge, before a GO bundle:** no native session runs until a new issuance. If the attempt cannot finish before 2026-12-17T22:19:29Z, the old issuance expires anyway. A later attempt needs the same steps with a new label.
- **Every attempt needs a new label.** An old label's session counter is never reset (NC-10).
