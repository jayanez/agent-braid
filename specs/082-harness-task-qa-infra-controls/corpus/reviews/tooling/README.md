# Codex review tooling for SPEC-082 T012 (reconstructed)

These files were reconstructed on 2026-12-15. The original Codex driver, prompt, output
schema, rules file and critique script lived in a scratch directory outside the
repository and were lost when it was wiped by a reboot; none of them survives. The owner
decided on 2026-12-15 (D-B2, "Sí, en specs/082 tooling (Recomendado)") to keep the
reconstruction here.

They were rebuilt from the committed records, not from the originals:

- `driver.py`, `schema.json` and `rules.md` from the 24 blind Codex reviews in
  `../codex/*.json` and `../codex/index.json`, and the three superseded ones in
  `../codex/superseded-20261215/` (their `blindness`, `method`, `rubric`,
  `commonObservations`, `verdict` and `reasons` fields; the rubric keys, the
  `pass`/`concern`/`fail` judgements and the `accept`/`reject` verdicts are the ones
  those records use).
- `critique.py` and `critique_schema.json` from the cross-critiques in
  `../cross-critiques/codex-on-claude/*.json` (claim classifications, `codexReviewMissed`,
  `recommendedDisposition`, `ownerQuestion`, `recommendation`, `readFiles`).
  `critique.py` was not run.

They are not byte-identical to the originals, and the blind prompt and `rules.md` are new
text. `rules.md` keeps what the records say the earlier rules file held (REQ-002 and
REQ-008 verbatim plus a neutral construction summary, without the owner-decision texts
that cite earlier review findings); its construction summary also states the OD-15
fixture rule and the OD-18 addendum rule in neutral terms, because the rebuilt tasks
follow them. One documented difference from the earlier runs: `repo/` is the OD-12b tree
(initial commit plus `tests.patch`, real history up to the initial commit, leak check
fail-closed) instead of a `git archive` of the initial commit.

`driver.py` builds one disposable work directory per task outside the repository and
runs `npx -y @openai/codex@0.177.4 exec -s read-only --ephemeral` in it (model
`gpt-6.1-terra`, reasoning effort high, approvals off, user config ignored, plugins,
apps, browser, computer use and hooks disabled, web search disabled). It keeps the raw
final message, the event log and `run.json` (input and output hashes, leak check,
command audit) outside the repository; the committed review records cite those hashes.
Nothing here grants authority (`executionAuthorization` false).

`policy.md` binds the cross-critiques run with `critique.py` on 2026-12-16. The critics read the
bytes now kept in `policy-20261216.txt` (SHA-256 `5141d151d1d42b5c37a5e17575426ce29800b9303c82d14729a9c2c287dbf579`,
the `policy.sha256` every critique record cites). `policy.md` itself was edited afterwards only
to rewrite one quoted relative link so that it resolves from this folder; verify a critique's
policy hash against `policy-20261216.txt`.

Since 2026-12-28 these scripts are started through `scripts/beta_host_launch.py`, which counts one Codex session for each task
(#2054): name `driver.py`, `driver_supplementary.py` or `critique.py` by its path from the root of the repository. Their bytes do not change, so a direct
start is not refused and is not counted: do not use it. `resume_amended.py` has no counted form, because its pass is closed.
