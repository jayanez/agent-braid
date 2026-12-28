<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Beta: routes, stop rule and budget of the confirmatory measurement

Dated 2026-12-28, on `develop` at `4649b603`. Written by a Claude Opus 5.6 agent for the tech lead agent, under the owner's
delegation of 2026-12-24, before any session or data of this measurement. **It opens no session.** It takes effect when an
independent reviewer has failed to refute it and the progress record says so. Of two readings, the stricter one is taken.

**Result.** A route exists on paper for the three hosts, and none is open today: each needs the owner to sign in once.

Marks: **[O]** observed here on 2026-12-28, without a session. **[R]** read in the cited text. **[N]** not known.
"Rule" marks what is fixed here. Sources: `owner` = [delegation record](beta-owner-delegation-20261224.md), `matrix` =
[exit matrix](alpha-exit-matrix-20261222.md), `T012` = [protocol of SPEC-094](../../../specs/094-companion-notices/measurement-protocol.md).
Numbers after a colon are lines.

## 1. It is not T012 of SPEC-094

| Text | What it says [R] |
|---|---|
| owner:263 | "**Medición confirmatoria:** 10 prompts nuevos por host y 3 repeticiones" |
| owner:72 | for "una medición, una congelación, una sonda de host": "vale tu decisión con condiciones comprobables" |
| T012:310 | "The ledger keeps 70 for the confirmatory measurement of the beta and 15 for the publication; this protocol asks for no release of either." |
| T012:236 | after a failed preflight, "no session of the plan, of the qualification or of the pilot gate uses this route, nothing is tried again, neither with another flag nor on another route" |
| T012:108 | for a later cycle: "a test home with its own configuration directory, in which the owner signs in once by hand" |

T012 asks whether the notices work, on one host. Step 7 asks whether `analyze-work` gets valid requests, on three. So it is another
measurement and may open its own sessions, under the conditions below. The "new owner authorization" of matrix:280 is owner:263 with
owner:72. T012:236 does not name this measurement among the sessions that it closes; the stricter reading still closes that route for it.

**Rule.** The measurement never uses the owner's own profile, `scripts/spec094_measure.py`, its receipt, or the session part of
`scripts/qualify_beta_candidate.py`, which inherits that launcher. It loads no companion and says nothing about notices. T012 stays
closed. `claude plugin eval` (T012:306) is not used: it [runs in a temporary home of its own](https://code.claude.com/docs/en/plugin-evals)
[R], so it does not use an installed candidate, and it covers one host.

### Its own stop rule

| # | Rule |
|---|---|
| 1 | **Route trials,** before the freeze: at most 3 sessions for each host, purpose `login-check`. The prompt names the tool call, is in no set and gives no figure of the product. All are counted and published. After three failures the host has no route |
| 2 | **A cycle starts with its first preflight.** One for each host, all three before any measured session. If one point of section 3 is not confirmed on one host, for any reason, no measured session starts on any host and the cycle is spent. Nothing is tried again with another flag, route or account |
| 3 | **Contaminated session:** something outside the frozen lists of plugins, tools, servers, model or version, a changed hash, or text of the owner's configuration. The measurement stops on all hosts and the cycle is spent |
| 4 | **Void session:** the model never answered. The same prompt and repetition run again, at most 4 times for each host and cycle; the fifth void ends the cycle. A session in which the model answered counts as it ended |
| 5 | Nothing is scored before the last planned session of the three hosts. A miss is a result and is not repeated |
| 6 | A second cycle needs "un cambio de producto fusionado y un conjunto nuevo" (owner:154), also when the first one gave no data, and a new candidate and new directories. There is no third (owner:266) |
| 7 | A possible exposed secret, a loss of data or a cost outside the caps stops everything, and the owner is told |

## 2. Its sessions are not SPEC-065 laboratory sessions

| Text | What it says [R] |
|---|---|
| owner:56 | after the withdrawal, "no hay sesión nativa de laboratorio hasta una cualificación nueva" |
| owner:27 | "no native laboratory session runs until the founder issues a new qualification" |
| [SPEC-065](../../../specs/065-native-claude-containment/spec.md):1 | "Native Claude laboratory containment and transport" |
| [ADR 0035](../../adr/0035-native-claude-laboratory-containment.md):29 | "Native Claude laboratory sessions run under a dedicated macOS user account plus a deny-default `sandbox-exec` (SBPL) profile" |
| SPEC-065:53 | "Nothing here qualifies, launches or prepares Codex" |
| owner:62 | Linux is supported only after "una sesión nativa con el build candidato" |

**They are not.** "De laboratorio" names the harness laboratory of SPEC-048 and SPEC-065. The owner leaves these words out for a
session with the candidate, which is fixed only after the withdrawal (owner:53). The other reading does not hold: it would forbid the
step 7 that he orders. No text says this in one sentence, so the owner is told and can object.

**Rule.** To stay outside, a session uses no code, account, manifest, token or grant of SPEC-048 or SPEC-065 and evaluates no harness
variant. No result is given as evidence for them.

## 3. The route of each host

AXM-04 asks for "a disposable profile" (matrix:318) and AXM-07 for "the install from the candidate" (matrix:421). So the plugin is
installed, not loaded with `--plugin-dir`.

**Rule.** Each host gets a new directory with its own HOME, configuration and Agent Braid data. The owner signs in there once. No
agent copies, opens or prints a sign-in. One profile serves the whole set; each session gets a new repository, new Agent Braid data and
no saved session. At the end the owner signs out and the directory is deleted; until then his Mac holds these extra sign-ins, for Codex
and Claude Code in a plain file. The own HOME also keeps his real stores out: `doctor` gives the System One store below HOME [O].

| | Claude Code 2.1.358 | Codex 0.180.0 | OpenCode 2.6.7 |
|---|---|---|---|
| Status in an empty profile [O] | `loggedIn: false`, exit 1 | "Not logged in", exit 1 | "No authenticated integrations", **exit 0**: the text must be read |
| Install of the published alpha.10 build with `install.sh`, from a local copy, no network, no sign-in [O]; no evidence for AXM-07 or AXM-08 | done; package verified, 7,498 files | the same | the same from a local Git path; from the `github:` source, without network, it did not end in 9 minutes and was stopped |
| Server of the plugin [O] | not started: "folder not trusted" | listed as enabled | connected, in a private server on localhost |
| Where the sign-in is kept [R] | [Keychain entry of that directory, or a file there with mode 0600 when the Keychain refuses](https://code.claude.com/docs/en/authentication) | [`auth.json` in `CODEX_HOME` with the store `file`](https://learn.chatgpt.com/docs/auth) | [a database below `XDG_DATA_HOME`](https://opencode.ai/docs/cli/providers/) |
| Special to this host | the installed plugin needs `--setting-sources user`; with `project` or `--restricted` it is off [O] | its command sandbox fails inside another `sandbox-exec` (exit 71) [O]: the sessions get no outer shield | without a pinned model it can use a free hosted one; `OPENCODE_DISABLE_FREE_MODELS=1` leaves an empty model list [O] |
| Route | exists on paper | exists on paper | exists on paper; section 4 |

**Keychain.** A sign-in with the real HOME did not serve sessions with another HOME
([SPEC-069 runbook](../../../specs/069-aim-request-authoring/runbook.md):136) [R]. So for Claude Code the sign-in and the sessions use one HOME and one shield without the Keychain. With an invented file in the
documented place, `auth status` said signed in under that shield [O]. That the real sign-in writes this file is [N].

### What the owner types

An agent first makes `signin/` outside every repository: the directories (0700), `no-keychain.sb` (the shield of
`qualify_beta_candidate.py` without its two network lines) and `codex/config/config.toml` with
`cli_auth_credentials_store = "file"`. It gives the value of `LAB` in the chat. **Tried [O]:** each line with `auth status`,
`login status` or `auth list` in place of the sign-in, in new empty directories. No sign-in was started.

```sh
cd "$LAB/signin"

# Claude Code, twice: for p=claude-measure and for p=claude-inbox
p=claude-measure
env -i HOME="$PWD/$p/home" CLAUDE_CONFIG_DIR="$PWD/$p/config" DISABLE_AUTOUPDATER=1 PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/claude-code/2.1.358/bin/claude" auth login --claudeai

# Codex: choose the ChatGPT account
env -i HOME="$PWD/codex/home" CODEX_HOME="$PWD/codex/config" PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/codex/0.180.0/bin/codex" login

# OpenCode: choose "Sign in with ChatGPT" and decide there whether it may use the plan
env -i HOME="$PWD/opencode/home" XDG_CONFIG_HOME="$PWD/opencode/config" XDG_DATA_HOME="$PWD/opencode/data" \
  XDG_STATE_HOME="$PWD/opencode/state" XDG_CACHE_HOME="$PWD/opencode/cache" OPENCODE_DISABLE_AUTOUPDATE=1 \
  PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/opencode/2.6.7/bin/opencode" auth login openai --standalone
```

The inbox (T11) has its own directory because its companion would change the measured profile. To sign out: the same lines with
`auth logout`, `logout` and `auth logout openai`.

### What a preflight must show

Before the session: the published candidate is installed from its public tag in that profile; `doctor` passes after the
registration; plugin, executable, prompts, protocol and driver have the frozen hashes; the status says signed in by subscription (only
the boolean and the method are kept) and does not end during the cycle; the environment names no credential; the ledger has no open session.

| # | In the session | Claude Code | Codex | OpenCode |
|---|---|---|---|---|
| 1 | It completed with the sign-in of that directory | yes | yes | yes |
| 2 | Plugins, tools and servers equal the frozen lists | first event | its stream; if it lacks them, `plugin list` and `mcp list` just before | the same |
| 3 | Pinned model | first event | only the pinned id, if the stream names none | the same; no free model |
| 4 | `analyze-work` was called through the installed plugin and gave a valid envelope; first request and outcome kept verbatim | yes | yes | yes |
| 5 | Only tools of the frozen list ran | yes | yes; its command sandbox worked | yes |
| 6 | No text of the owner's own configuration; all hashes the same afterwards | yes | yes | yes |

What the streams of Codex and OpenCode show is [N]; the route trials say it, and the protocol names what they cannot show before the
freeze. The AXM-07 cell is the first measured session, in the frozen order, with a valid envelope; earlier refusals are disclosed.

## 4. Terms

Pages read on 2026-12-28 by a model; not legal advice.

| Host | What the official pages say [R] | Open |
|---|---|---|
| Claude Code | The [consumer terms](https://www.anthropic.com/legal/consumer-terms) forbid automated access, except with an API key or where Anthropic explicitly permits it. Anthropic [documents `claude -p`](https://code.claude.com/docs/en/headless) and says that [with a plan sign-in it draws from the plan limits](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan). The [legal page](https://code.claude.com/docs/en/legal-and-compliance) says that the limits assume ordinary individual use. Separate directories are [documented](https://code.claude.com/docs/en/authentication) | Taking the documentation as that explicit permission is our reading. Whether consumer or commercial terms apply depends on the plan [N] |
| Codex | [`codex exec` reuses the saved sign-in](https://learn.chatgpt.com/docs/non-interactive-mode); API keys are the recommended default for automation. The [guide for a ChatGPT sign-in in CI](https://learn.chatgpt.com/docs/auth/ci-cd-auth) says not to use that workflow for public or open-source repositories. The [terms](https://openai.com/policies/terms-of-use/) forbid extracting output by program | This repository is public. The guide is about moving `auth.json` to a runner, and nothing is moved here. Whether its limit reaches scripted runs on the owner's Mac: [N] |
| OpenCode | [OpenCode offers the ChatGPT sign-in](https://opencode.ai/docs/providers/), OpenAI [lists OpenCode among its open-source integrations](https://learn.chatgpt.com/docs/sign-in-with-chatgpt), and [use of the plan is a separate choice of the user](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites). [OpenCode's terms](https://opencode.ai/legal/terms-of-service) are accepted by use, contain an arbitration clause and also forbid extracting output by program | [beta-plan](beta-plan-20261224.md):117 allows the subscription "only if the published terms need no acceptance". They need it, so an agent cannot open this route. The owner can, by accepting it himself |

**Only the owner may** accept these terms, consent to the use of a plan, sign in, enter a key, or decide the open points
(owner:75).

**Refused for OpenCode.** Free hosted models: the owner names subscription and API only. OpenCode's Claude Agent: it runs Claude Code
underneath, and whether Anthropic permits it is [N]. A Claude model through a paid provider: owner:201, "solo con suscripción".

**API,** only for Codex and OpenCode and only if their subscription does not serve (owner:200). The owner enters the key in the host
himself. It is chosen before the freeze, never inside a cycle, and SPEC-089 REQ-007 (no API key) must be amended first.

## 5. Built-in plugins of Claude Code 2.1.358

With the executable `82c0947e…8d89`, an empty HOME and `CLAUDE_CONFIG_DIR`, no Keychain and no network [O]:

- `plugin list --json` shows 6, all on: `cc-plugin-agents-md`, `-flag-gate`, `-flag`, `-plugin-authoring`, `-privacy` and `-verbs`, each
  `@builtin`. Without `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` there is a seventh, `-telemetry`.
- `--settings '{"enabledPlugins":{"cc-plugin-verbs@builtin":false}}'`, with one entry for each id, turned all of them off for that
  command. The next command showed them on again. The installed Agent Braid stayed on. `--safe-mode` and `--restricted` leave them on.
- The text of the program holds about 25 such names, among them `-easel`, `-mermaid` and `-diff`. Naming the others as on or off did
  not make them appear.

So the set is known only for a profile without a sign-in. What a signed-in profile lists, and whether the first event of a session
names built-ins, is [N]. This is a probable cause of the failed T012 preflight and no proof. For the list command it contradicts
T012:373 ("cannot be turned off for one session").

**Rule.** They stay on: a user has them, and one is a protection (`privacy`). After the sign-in `plugin list --json` gives the set
without a session, and the route trials show the first event. That closed list is frozen by hash, and an unknown name stops the
session. If two trials differ, all are turned off with `--settings` before the freeze, and that is published as a limit.

## 6. Sessions and money

The ledger was read, not written: 11 sessions of Claude Code, none open, EUR 0 [O].

| Sessions | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Cap (owner:198) | 150 | 150 | 150 |
| Used | 11 | 0 | 0 |
| Route trials, before the freeze | 3 | 3 | 3 |
| Inbox (SPEC-061 SC-047, T096) | 12: 9 planned, 3 void | 1 | 1 |
| Cycle 1: preflight + measured + void | 1 + 30 + 4 = 35 | 35 | 35 |
| Cycle 2, only if rule 6 holds | 35 | 35 | 35 |
| Checks after publication | 1 planned, at most 15 | 1, at most 15 | 1, at most 15 |
| **Most, with the used ones** | **111** | **89** | **89** |
| Left | 39 | 61 | 61 |

The two cycles are the 70 of the earmark, preflights included. The ledger keeps an earmark from other purposes but does not stop the
measurement at 70, nor a cycle at 35 (read in its code): the driver must do both.

After publication, the beta is installed and checked without a session in a new profile. The one session runs in the signed-in
directory, after removing the candidate and its data, and the record says so.

| EUR | Amount |
|---|---|
| Cap / used | 40 / 0 |
| Kept for the measurement / the publication / free | 24 / 4 / 12 |
| Claude Code | 0: the ledger refuses an API route |
| Codex and OpenCode by subscription | 0 |
| API fallback, most for each session, both cycles reserved | 0.34 with one host by API (24 / 70); 0.17 with two (24 / 140) |

Neither the ledger nor a preflight sees credits that an account buys or uses by itself after its limit. Both
[Anthropic](https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans) and OpenAI (page of section 4) offer them [R].

## 7. Requests to the owner

1. **Sign in once** with the four commands of section 3 (Claude Code twice, Codex, OpenCode). Say "done", or which one you refuse.
   Without any one of the three hosts there is no beta.
2. **Terms:** do you accept them, for your own accounts, for sessions that a program starts: up to 100 more on Claude Code
   and 89 on each of the others? Yes / no for each host. Read the open points of section 4 first; for Codex, the public repository.
3. **Paid extra use:** is it off in both accounts, and will it stay off? Yes / no.
4. **To know:** these sessions are not read as the "sesión nativa de laboratorio" of your decision 2. If you meant them too, say so:
   then no session of Claude Code can run after the withdrawal, and there is no beta until you issue a new qualification.
5. **To know:** a second cycle asks you to sign in again, in new directories.

## 8. Not done

No sign-in, session or request to a model was made. [N]: whether each sign-in works in its directory, and whether the plan limits
allow a cycle (one ChatGPT plan serves two hosts). Before any session this record also needs its refutation, SPEC-089
T001 with an amendment for Claude Code and two cycles, and a driver that uses the ledger (#2054).
