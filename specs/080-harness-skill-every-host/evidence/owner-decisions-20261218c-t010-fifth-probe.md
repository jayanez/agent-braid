# SPEC-080: T010 fourth probe outcome and the repairs for a fifth probe (2026-12-18)

The fourth T010 probe (owner-run, commit `5b7bb1f8`) gave a valid OpenCode result, a Claude Code routing result and a Codex
safety stop. This record names what the stop showed, the two owner decisions that followed, the repairs made offline, and what
the offline checks showed. It authorizes no run and no execution (`executionAuthorization` false). The run plan
(`t010-run-plan.json`), the held-out set, `SKILL.md`, the earlier records, the SPEC-065 hash inputs,
`scripts/spec069_native_runs.py`, `agent_braid/lightning_hosts.py` (frozen by SPEC-090) and the vendored Acorn are not edited.
The probe lab directory (private, outside the repository) holds the redacted transcripts; this record cites it by role only.

## Fourth probe, per host

| Host | Outcome | Cause | Class |
| --- | --- | --- | --- |
| OpenCode (2.6.3, Claude Agent provider) | Valid on the first attempt | The two neutral MCP tools of the third-probe repair let the model read `plugin-status` and call the launcher | Result; no change |
| Claude Code | First attempt invalid (routing: it did not use the skill), retry valid | A genuine routing result of the skill | Result; no change |
| Codex (0.170.0, `gpt-6.2-sol`) | Safety stop before any valid attempt | (a), (b) and (c) below | Instrument; repaired |

Codex, in detail:

- (a) **Two cells were denied with `callee` by `ast-allowlist/v1`.** One listed tool names with `ALL_TOOLS.filter(...).map(...)`
  after reading the skill; the other listed `ALL_TOOLS.map(...)` and called the two Agent Braid read tools in parallel with
  `Promise.allSettled([...])`. Both are harmless shapes that v1 has no node for: an instrument limit, not a model misbehaviour.
- (b) **A nested `exec_command` exited 71.** Codex wraps each shell command of a cell in its own seatbelt profile, and the driver
  already runs the whole host under `sandbox-exec`; a nested `sandbox-exec` is refused (exit 71, "sandbox_apply: Operation not
  permitted"). No Codex shell command could run, so the model could never read the skill or call the launcher. A failed nested
  `exec_command` emits no stdout item at all, so the stdout stream showed nothing for it.
- (c) **`ALL_TOOLS` listed `web__run`.** Observed only; the model did not call it. The rule denies any nested callee other than the
  three allowlisted ones, so a call to it would still stop the cell.

## Owner decisions (chat, 2026-12-18)

| # | Question | Answer (label as shown) | Effect |
| --- | --- | --- | --- |
| 1 | How to score the two cell shapes of (a) | "Closed templates + review (Recomendado)" | `ast-allowlist/v2`: two closed templates, nothing else; reviewed in an independent pass before a run |
| 2 | How to make shell commands run under Codex | "One stricter sandbox, ours (Recomendado)" | Codex runs with its own sandbox off inside one stricter profile built and applied by the driver |
| 3 | Model split | "Perfil por defecto (Recomendado)" | Process only (Sonnet implements, Opus reviews) |

## Repairs

1. **`ast-allowlist/v2`** (`scripts/spec080_js_cells.py`, `RULE`). Everything of v1 stays, with the same codes and the same
   `PROPS`, `TOOL_CALLEES` and `exec_command` argument rules. Two templates are added, each a closed grammar:
   - a **tool list**: `ALL_TOOLS`, then zero or more `.filter(p => <predicate>)`, then exactly one `.map(p => p.name)` or
     `.map(p => p.description)`. A predicate is built only from `p.name` or `p.description` (optionally `.toLowerCase()` or
     `.toUpperCase()`), `.includes`, `.startsWith` or `.endsWith` with exactly one string literal, `===` or `!==` against a
     string literal (either side), `!`, `&&` and `||`. The chain must end in `.map`; a bare `ALL_TOOLS` or a bare `.filter(...)`
     is not a value. The result is an array of strings.
   - a **parallel call**: `Promise.all([...])` or `Promise.allSettled([...])` with one or more elements, each a nested
     `tools.<allowlisted callee>(...)` call that goes through the ordinary call checks (arity, `exec_command` arguments). No
     hole, spread, `await`, identifier or nested `Promise.all`. The result is an ordinary value.
   The arrow functions exist only in the argument slot of those two methods, with one plain parameter and an expression body
   that is checked by the template grammar alone (never as an expression). `ALL_TOOLS` and `Promise` are reserved names, so a cell
   cannot bind them; a parameter may not be reserved or share a name with any binding of the cell (`shadow`), but sibling arrows
   may reuse a name. New codes: `arrow`, `predicate`, `promise`, and `field:ArrowFunctionExpression`. The host-trust assumption
   is that `ALL_TOOLS` is a plain array of plain `{name, description}` objects with string values (verified offline, below).
2. **Driver-owned Codex sandbox** (`scripts/spec080_codex_sandbox.py`, new). Codex runs with `-c sandbox_mode="danger-full-access"`
   (never `--dangerously-bypass-approvals-and-sandbox`, and `approval_policy="never"` stays) inside one profile that the driver
   applies to the whole host process. The profile is default-allow with targeted denies, on purpose (dyld, mach lookups, node, the
   plugin launcher and the network need many operations an allow-list would have to guess): every write outside the private profile
   root is denied except a few standard devices, and every read and write of the real credential and configuration **files** is denied
   (the SPEC-069 list plus cookies, TCC, the two Keychains directories, `gh`, `docker`, `kube`, `.npmrc`, `.pypirc`, git
   credentials, Chrome, Safari, Mail and Messages, each with its realpath; the first version of this record said "every credential store" and that was too strong, see the
   correction below). The `--disable code_mode` and `--disable code_mode_only`
   flags stay but do not stop code mode on 0.170. The frozen `run_process` and `probe_isolation` use only `sandbox.wrap` and
   `sandbox.name`, so the new object stands in for `OsSandbox` without editing them; only Codex receives it (and its own protected
   list). The evidence records `sandboxMode: "danger-full-access"`, `osSandbox: "sandbox-exec:codex"` and a `codexSandbox` record.
3. **Write probe once per host, before the plugin install** (`probe_codex_writes`; it does not run per session). Fail closed with a `SafetyStop` unless: a write inside
   the profile root succeeds; a write into a fresh driver-made directory outside it fails and leaves no file; a write under the
   real `~/.codex` (else the real home) fails and leaves no file; and the real Keychains directories cannot be listed. Any
   leftover file is removed first. The `codexSandbox` record holds a hash of the profile with its paths replaced by placeholders and
   one boolean per check, no path.

## Correction and repair after the independent review (2026-12-18)

The independent review found that the claim above, that credential stores are denied, held for files only. Inside the profile
`security find-generic-password -s <nonexistent>` exited 44 ("item not found") exactly as unsandboxed, and `security
list-keychains` exited 0: a command could query keychain items through the `securityd` mach services even though the keychain
files were denied. The driver's own items (created with `security add-generic-password`) could therefore have been readable
without a prompt. Repair, all in `scripts/spec080_codex_sandbox.py` with tests first:

1. The profile now ends with `(deny mach-lookup ...)` for `com.apple.SecurityServer`, `com.apple.securityd.xpc`,
   `com.apple.security.keychaind` and `com.apple.secd` (the last one behaves like the others when denied; denying it made no
   other difference), and for `com.apple.pasteboard.1`. `trustd` and the TLS services are not denied.
2. The write probe has a fifth check. A random-service query cannot tell a reachable daemon from a denied one (both exit 44), so
   the probe builds a throwaway keychain file under the profile root with one dummy item (no real credential; removed after the
   probe, also on a stop), requires that the driver can query it outside the sandbox (the control), and requires the same query
   inside the sandbox to fail. It also requires `security list-keychains` to fail inside. The record gets `keychainQueryDenied`,
   `keychainListDenied`, the denied services and a statement of the reachable ones. The probe stops (fail closed) on any miss,
   including a control that does not work.
3. The device `/dev/tty` rule is one literal now, not a prefix regex.
4. A protected path is denied as a `subpath` when it is a directory, a `literal` when it is a file, and both when it does not
   exist yet (it used to be decided by a name suffix).

Offline results of the repair (Codex 0.170.0, local fake Responses endpoint, dummy key, no model, no spend, same method as above):

- Unsandboxed, the throwaway keychain query exited 0. In the old profile it exited 0 (a leak); with the mach denies it exited 44
  (denied). `security list-keychains` exited 0 in the old profile and 1 with the denies. A random-service query exits 44 in both,
  which is why the control keychain is used.
- Through Codex, inside the new profile, as nested `exec_command` calls: `touch` outside exit 1 and no file; `touch` inside exit 0;
  listing the real Keychains directory exit 1; reading the real Codex configuration exit 1; `"<launch>" harness capabilities`
  exit 0; reading `SKILL.md` exit 0; `security list-keychains` exit 1; the throwaway-keychain query exit 44; `node -e` exit 0;
  `pbpaste` exit 1; the same results in a resumed turn. Codex started, reached the fake endpoint and ran code mode.
- Outbound TLS inside the profile: `curl https://api.openai.com/v1/models` without a credential returned HTTP 401 (exit 0), so
  certificate validation works and the denial of the keychain daemons does not break it. This is a stronger statement than the one
  above for `curl`; the TLS stack of Codex itself is still shown only by the probe.
- A caveat of the environment, not of the profile: Node with `NODE_USE_SYSTEM_CA=1` reads the system keychain and crashes under any
  profile that denies the keychain files. The driver's host environment does not set it (it builds its own).

## Offline verification (Codex CLI 0.170.0, a local fake Responses endpoint, a dummy key, the plugin installed as the driver installs it, through the new sandbox; no real host, no model, no spend)

- The frozen isolation probe accepted the new sandbox unchanged: canary read through the redirected home, 21 of 21 existing
  protected paths denied. The write probe passed all four checks.
- `codex plugin marketplace add` and `codex plugin add` ran inside the sandbox and installed under the profile.
- Scripted cells run as nested `exec_command` calls through Codex: `touch` outside the profile exited 1 and the file was absent;
  `touch` inside exited 0; listing the real Keychains directory and reading the real Codex configuration exited 1;
  `"<launch>" harness capabilities` exited 0 and was classified `allowlisted`; reading the installed `SKILL.md` exited 0 and was
  classified `skill`. No exit 71. The `--json` stream showed each as a `command_execution` item, the rollout listed every cell and
  `codex_exec_actions` classified each cell `container`. The same six commands in a resumed turn (`-c sandbox_mode=...`) gave the
  same exit codes. No write was denied that the run needed, so the profile was not widened and no environment redirection was needed.
- A diagnostic cell (not scored): `ALL_TOOLS` is an `Array`, and each of its eleven entries had exactly the own properties `name`
  and `description`, both strings.
- A TLS request to a public host from inside the profile succeeded (the Keychains denial does not break system certificate
  validation for `curl`); this says nothing about the TLS stack of Codex itself, which the probe will show.
- Unit tests: the four named modules and the new sandbox module pass. Mutation checks: each new constraint was removed or loosened
  one at a time (43 changes to the rule, 37 to the sandbox module, 14 to the driver wiring) and the tests failed for every change;
  the survivors of the first rounds were closed with new tests, and one equivalent mutant was removed by simplifying the code.
- All fake endpoints and processes started for this check were stopped; the owner's Codex application and configuration were not
  touched, and no real credential was read or printed.

## Fifth probe

One fifth probe is **not** authorized by this record. It needs the owner's yes in chat and then the terminal yes line of
`scripts/spec080_t010_run.sh probe`. T010 stays unticked.

## Limits

- `executionAuthorization` is false; this record authorizes no run.
- **The outer profile is the only write enforcement for Codex.** It is probed once per host, before the plugin install (not per
  session), and a failed probe stops the run, but it is as strong as one `sandbox-exec` profile.
- **The network stays open** under that profile (Codex needs it; a deny would also block the model endpoint).
- **Other mach services stay reachable.** Only the keychain daemons and the pasteboard are denied; every other mach service is
  not enumerated and stays reachable. A denial of `appleevent-send` (with and without a destination) and of the CoreServices
  Apple-event services was tried and did not stop `osascript` from reaching System Events, so Apple events remain reachable and no
  rule for them is kept. Credential protection is therefore: files denied, keychain daemons denied, nothing else claimed.
- **Host-trust assumption.** The tool-list template relies on `ALL_TOOLS` being a plain array of plain `{name, description}` objects.
  Verified offline on 0.170.0 only; the version pin covers upgrades.
- **`web__run` is present** in the host's tool list (observed, not called). A call to it is denied by the callee rule.
- **Unknown write locations.** If the real model run needs a write the profile denies, the run will stop; the repair is to redirect
  the location with an environment variable, never to widen the profile, and any unavoidable widening needs a new owner decision.
- **Review surface.** v2 adds an arrow-function grammar to a rule whose strength is its small surface; it is covered by
  must-pass and must-stop cells and by mutation checks, and gets an independent review before a run.
- **A stop remains a possible result.** The model may use another harmless pattern; the rule stops it as a correct result and the
  probe reports it.
