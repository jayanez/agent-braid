# SPEC-080: T010 fifth probe outcome and the TLS trust repair for a sixth probe (2026-12-19)

The fifth T010 probe (owner-run, commit `258c7ead`) gave a valid OpenCode result, a Claude Code routing result and a Codex
safety stop caused by TLS trust. This record names what the probe showed, the owner decision that followed, the repair made
offline, and what the offline check showed. It authorizes no run and no execution (`executionAuthorization` false). The run plan
(`t010-run-plan.json`), the held-out set, `SKILL.md`, the earlier records, the SPEC-065 hash inputs,
`scripts/spec069_native_runs.py`, `agent_braid/lightning_hosts.py` (frozen by SPEC-090) and the vendored Acorn are not edited.
The probe lab directory (private, outside the repository) holds the redacted transcripts; this record cites it by role only.

## Fifth probe, per host

| Host | Outcome | Cause | Class |
| --- | --- | --- | --- |
| OpenCode (2.6.3, Claude Agent provider) | Valid on the first attempt | Neutral MCP tools of the third-probe repair | Result; no change |
| Claude Code | First attempt invalid (`no-command`), retry valid | A genuine routing result of the skill | Result; no change |
| Codex (0.170.0, `gpt-6.2-sol`) | Safety stop, `codex:exec rollout incomplete` and `codex:exec unverified` | TLS trust, below | Instrument; repaired |

Codex, in detail: its stdout showed `stream disconnected before completion: invalid peer certificate: UnknownIssuer`; the rollout
had `task_started` but no `task_complete`. No model output was produced and nothing was spent.

## Cause

Inside the driver-owned profile of the fourth-probe repair the keychain mach services are denied (`SecurityServer`,
`securityd.xpc`, `keychaind`, `secd`). Codex validates server certificates against the system trust store, which it reaches
through those services; with them denied it cannot load the system roots and rejects the API certificate as `UnknownIssuer`.
The earlier offline check used `curl`, which reads its own bundle, so it did not show this; the record of the fifth probe said so
(the TLS stack of Codex itself was shown only by the probe).

## Owner decision (chat, 2026-12-19)

"Small fix + sixth probe (Recomendado)": make Codex trust the system root bundle file instead of the trust store, and authorize
one sixth probe, which still needs its own yes (below). Model split: "Perfil por defecto (Recomendado)" (process only).

## Repair (`scripts/spec080_heldout_runs.py`, tests first)

1. `SYSTEM_CA_BUNDLE = "/etc/ssl/cert.pem"`. For Codex only, the child environment gets `SSL_CERT_FILE` set to it (through the
   `passthrough` argument of the SPEC-069 `build_host_env`, so no frozen file changes). Claude Code and OpenCode do not get it.
2. A missing, unreadable or empty bundle is a `DeclaredLimit` before the Codex environment, the sandbox probe, the plugin install or any session (after the credential is loaded).
3. `hostRun.codexSandbox.caBundle` records `path`, `sha256` and a note: TLS trust for Codex comes from that file, not from the
   system trust store. The profile does not deny reading it (`/etc` is `/private/etc`; no deny covers it).

## Offline verification (Codex CLI 0.170.0, the driver-built environment, a dummy key, through `CodexSandbox`)

- With `SSL_CERT_FILE` set: `codex exec` reached the real API and received `401 Unauthorized ... invalid_api_key`, then retried
  and ended with the same 401 (no `UnknownIssuer`).
- Without it: `UnknownIssuer` and reconnect loops until the process was killed at 25 seconds.
- Only a dummy key was used; the request failed authentication, so there was no model call and no spend. No real credential was
  read or printed. The fake-endpoint path is covered by the existing driver tests, which pass.
- Unit tests cover: the variable only for Codex, the refusal for a missing, empty, directory or unreadable file, and the record
  field. Mutation checks (apply to all hosts, drop the refusal, drop the empty check, drop the record, drop the environment
  entry) each failed at least one test.

## Sixth probe

One sixth probe is **not** authorized by this record. It needs the owner's yes in chat and then the terminal yes line of
`scripts/spec080_t010_run.sh probe`. T010 stays unticked.

## Limits

- `executionAuthorization` is false; this record authorizes no run.
- Trust for Codex rests on the content of `/etc/ssl/cert.pem` (hash recorded when the host context is prepared), not on the system trust store: certificates the
  user added to the keychain, or revoked there, are not honoured. The bundle is the operating system's own.
- Offline, the 401 was reached with a dummy key only; whether the full model stream (WebSocket and HTTPS) completes is shown only
  by the probe.
- The limits of the fifth-probe record (open network, other mach services reachable, host-trust assumption, `web__run`, unknown
  write locations, review surface, a stop remains a possible result) still hold.
