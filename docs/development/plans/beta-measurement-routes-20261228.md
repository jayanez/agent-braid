<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Beta: routes, stop rule and budget of the confirmatory measurement

Dated 2026-12-28, corrected 2026-12-29, on `develop` at `4649b603`. Written by a Claude Opus 5.6 agent for the tech lead agent,
under the owner's delegation of 2026-12-24, before any session or data of this measurement. **It opens no session.** Of two readings,
the stricter one is taken, or the owner is told.

**It takes effect only when it is not refuted:** an independent checker writes "refuted" or "not refuted" for each of (a) it is not T012,
(b) its sessions are not SPEC-065 laboratory sessions, (c) stop rule and budget, (d) the sign-in commands and (e) the requests to the
owner; all five say "not refuted"; and the progress record says so. The first review refuted (c) in one point, the freeze.

**Result.** A route exists on paper for the three hosts, and none is open today: each needs the owner to sign in once.

Marks: **[O]** observed here on 2026-12-28 or 29, without a session. **[R]** read in the cited text. **[N]** not known.
"Rule" marks what is fixed here. Sources: `owner` = [delegation record](beta-owner-delegation-20261224.md), `matrix` =
[exit matrix](alpha-exit-matrix-20261222.md), `T012` = [protocol of SPEC-094](../../../specs/094-companion-notices/measurement-protocol.md).
`:n` is a line.

## 1. It is not T012 of SPEC-094

| Text | What it says [R] |
|---|---|
| owner:263-265 | "**Medición confirmatoria:** 10 prompts nuevos por host y 3 repeticiones"; "Protocolo, puntuación y regla fijados por hash antes de la primera sesión" |
| owner:72 | for "una medición, una congelación, una sonda de host": "vale tu decisión con condiciones comprobables" |
| T012:310 | "The ledger keeps 70 for the confirmatory measurement of the beta and 15 for the publication; this protocol asks for no release of either." |
| T012:236 | after a failed preflight, "no session of the plan, of the qualification or of the pilot gate uses this route, nothing is tried again, neither with another flag nor on another route" |
| owner:208-209 | "Si un host no autentica la suscripción en un perfil aislado, carga el plugin solo para esa sesión, sin instalarlo" |
| T012:306 | on `claude plugin eval`: "It is the first thing to try for the beta measurement, with sessions of that budget." |

T012 asks whether the notices work, on one host; step 7, whether `analyze-work` gets valid requests, on three. So it is another
measurement and may open its own sessions. The "new owner authorization" of matrix:280 is owner:263 with owner:72.
T012:236 does not name this measurement; the stricter reading still closes that route for it.

**Rule.** The measurement never uses the owner's own profile, `scripts/spec094_measure.py`, its receipt, or the session part of
`scripts/qualify_beta_candidate.py`, which inherits that launcher. It loads no companion and says nothing about notices. T012 stays
closed.

| Not followed | Why |
|---|---|
| The owner's fallback (owner:208) | It installs nothing, so it gives neither "the install from the candidate" (matrix:421) nor "a disposable profile" (matrix:318), and T012:236 closed that route |
| `claude plugin eval` first (T012:306) | One host only; without a grant it [does not start the real MCP server](https://code.claude.com/docs/en/plugin-evals) [R]; each of its runs, baseline included, must be reserved in the ledger. An installed plugin is a valid target of it [O], so that is no reason |

### Its own stop rule

**Freeze.** The route trials call `analyze-work`, so the first of them is the "primera sesión" of owner:265.

- **First hash,** before the first route trial of any host: prompts, protocol, scoring, thresholds, decision rule, driver, launch
  forms and the settings of each profile, for AXM-03 and AXM-04.
- **Second hash,** dated, after the trials and before the first preflight. It only adds the closed lists of the host surface: plugins,
  tools, servers and stream fields. If a trial shows that anything else must change, that host has no route.

| # | Rule |
|---|---|
| 1 | **Route trials,** between the two hashes: at most 3 sessions for each host, purpose `login-check`. The prompt names the tool call, is in no set and gives no figure of the product. All are counted and published. After three failures the host has no route |
| 2 | **A cycle starts with its first preflight.** One for each host, all three before any measured session. If one point of section 3 is not confirmed on one host, for any reason, no measured session starts on any host and the cycle is spent. Nothing is tried again with another flag, route or account |
| 3 | **Contaminated session:** something outside the frozen lists of plugins, tools, servers, model or version, a changed hash, or text of the owner's configuration. The measurement stops on all hosts and the cycle is spent |
| 4 | **Void session:** every line of the stream could be read and none is a message of the model. The same prompt and repetition run again, at most 4 times for each host and cycle; the fifth void ends the cycle. A session in which the model answered counts as it ended. **One without a recorded outcome** (launcher killed, loss of power), or with an unreadable line and no message of the model, has no data, counts as a miss and is not repeated, as in T012:249-251 |
| 5 | Nothing is scored before the last planned session of the three hosts. A miss is a result and is not repeated |
| 6 | A second cycle needs "un cambio de producto fusionado y un conjunto nuevo" (owner:154), also when the first one gave no data, and a new candidate and new directories. All its hashes, lists included, come before its first session; it has no route trials. There is no third (owner:266) |
| 7 | A possible exposed secret, a loss of data or a cost outside the caps stops everything, and the owner is told |

**Dated notes of 2026-12-29,** added after this record took effect, to agree with the
[T001 record of SPEC-089](../../../specs/089-analyze-work-validity-codex-opencode/evidence/t001-owner-decisions.md). The table keeps its text. Each
note only makes a rule stricter, except the ones marked as a reading, and where the two differ the note holds. The independent check of the T001 record covers these notes too.

- **Rule 1.** The route trials start only after a dated authorization of their own, written before the first of them. It covers those trials and
  nothing else. Each cycle has another one (T001 record, section 5).
- **Rule 3, two more causes.** A session is also contaminated if the check before it finds something of an earlier session, in the profile or in the place
  of the sessions; if its stream has a path that leads into something of an earlier session or into what the driver keeps; or if it shows a
  setting that is not the frozen one, such as `execute` of OpenCode when it is turned off. The first two make a route
  trial a failed trial, also when the check stopped it before its start. Section 8 of the T001 record has the exact words.
- **Rule 3, a reading.** "Something outside the frozen lists" is what the host offers or runs, as points 2 and 5 of the preflight say ("equal the frozen lists", "ran"). A tool that the
  model only asked for in a direct request, and that the host answers that it does not have, is not contamination. It is a call against the host: before the end of the first `analyze-work` call it leaves no valid first attempt
  and no retry. So a mistake of the model is a miss with its figure and does not end the cycle without one. After the calls that count it changes nothing, and there the other reading would
  have ended the cycle. A request whose answer is in no source, when nothing shows that something ran, is the same miss. The T001 record, section 4, check 5, has the exact words.
- **Second hash.** The closed list of tools also gives the kind of each tool with its source, and the second record names the hosts whose own record must be compared with the stream. As a reading of "only adds", it also says which of the two forms of Codex holds,
  the default or the one that lists tools directly. Both, and the only condition to change, are in the first hash, as for the second launch form of section 5. A valid or invalid answer is never that condition.
- **Rule 1, the prompt.** It is in the first hash. It asks also for a shell command and for a tool that does not exist. If a trial has such a request and the record of the host does not show it, the host has no route. If no trial of a host has one,
  the source of the host or, for Claude Code, recorded sessions are the evidence; the second hash names the host, and it is published as a limit (T001 record, section 4).
- **Rule 4, unreadable line.** A session with an unreadable line is a miss and is not repeated, also when the model answered: the line can hide a failed
  first attempt.
- **Rule 4, void session.** Any output of the model, of any kind, keeps a session from being void: text, reasoning, or a tool call that was started
  or asked for. A token count above zero for the output or for the reasoning shows output. So does any doubt about it. Section 2 of the T001 record has the exact words. A count that is absent is not known, and never zero.
- **Section 3, the preflight, a reading.** For Claude Code "first event" is the `init` event, found by its type and not by its place. For Codex and OpenCode the model may be observed in the record of the host.
- **Section 3, commands of OpenCode.** Every one has `--standalone`.

**Dated notes of 2026-12-29 for the [amendment of the T001 record](../../../specs/089-analyze-work-validity-codex-opencode/evidence/t001-amendment-20261229.md).** They are in effect with it since
2026-12-29, when an independent agent did not refute it, and give its points in short. It has the exact words.

- **Rule 1.** A trial that ended with an error code or at its time limit does not pass. A trial of Claude Code also compares its stream with its session file.
- **Rule 2.** If a host has no route, no cycle starts and the set stays unspent.
- **Rule 4.** A session that ended and that the frozen driver cannot judge, also after a repair of the environment, is closed by the operator with the error code. It is a miss, is published as not judged, and is not repeated.
- **Rule 6.** The closed lists of a second cycle are those of the first one, for the same versions and launch forms. If one has to change, there is no second cycle.
- **Section 3, commands of OpenCode, a reading.** "The same server is asked until the skills of the plugin appear" and "every one has `--standalone`" cannot both be kept to the letter. For these lists the driver starts one private server, which is not
  the shared service, asks it with `--server` and stops it. Every other command keeps `--standalone`.
- **Section 3, hashes and lists.** The settings are frozen without the one entry that the install of the plugin writes, which is frozen with the candidate. The lists are compared with marks for the installed build and for what a host writes anew, and every host is asked again, at most 15 times.
- **Section 5.** The second hash names the launch form of Claude Code that holds. The first two trials use the first form. If their built-in plugins differ, the third uses the second form and must pass.

## 2. Its sessions are not SPEC-065 laboratory sessions

| Text | What it says [R] |
|---|---|
| owner:56 | after the withdrawal, "no hay sesión nativa de laboratorio hasta una cualificación nueva" |
| [ADR 0035](../../adr/0035-native-claude-laboratory-containment.md):29 | "Native Claude laboratory sessions run under a dedicated macOS user account plus a deny-default `sandbox-exec` (SBPL) profile" |
| ADR 0035:18-22 | "A native Claude Code session (`claude -p`) is an effectful child process"; "no native session may run until a qualified OS-level mechanism exists" |
| ADR 0035:67-69, in the Decision | "A native session needs this ADR accepted, a T009 evidence bundle reviewed by the founder and an issued and unexpired qualification (T010)" |
| [Founder's decision 8 of 2026-11-30](../FOUNDER_DECISIONS_20261130.md):50 | "without a valid issuance, no native Claude session can run between the lapse and that run" |
| [har-owner-packet](har-owner-packet-20261213.md):230-232 | "no native Claude session runs until a new issuance is merged", with that decision as its source |
| [requalification sheet](har-065-requal-sheet-20261214.md):59 | "From the merge on, no native Claude session runs until the new issuance" |
| [requalification packet](har-065-requal-packet-20261222.md):51, 105-107 | "No native Claude lab session between the lapse and the next issuance"; on "The hashed files": "No native session runs on them before a new issuance" |
| [SPEC-065](../../../specs/065-native-claude-containment/spec.md):54 | "Nothing here qualifies, launches or prepares Codex" |
| owner:62 | Linux is supported only if "una sesión nativa con el build candidato" was observed; "si no, «fallback install, not observed»" |

**They are not, by the narrow reading, and the owner is told that a wide one exists.** Against it: by their words alone, item 7 of the
ADR's Decision, the founder's decision 8, the owner packet and the sheet cover every native Claude session, and these are `claude -p` too.
For it: the owner's latest text, the withdrawal itself, says "de laboratorio" (owner:56), the harness laboratory of SPEC-048 and SPEC-065.
The older texts all speak of the qualification of that laboratory: the ADR of "The Braid Harness laboratory" (16) and its "laboratory
sessions" (29), decision 8 of the "SPEC-065 re-qualification timing", and the later packet of a "lab session". The same delegation provides
for a session with the candidate (owner:62), fixed only after the withdrawal (owner:53), and allows sessions on the three hosts
(owner:204-207). The wide reading would forbid the Claude Code part of both and of step 7. The ten probe sessions of
[SPEC-094](../../../specs/094-companion-notices/evidence/probe-20261224.md) ran outside SPEC-065, but while its qualification was valid,
so they do not decide it. No text says this in one sentence: request 5.

**Rule.** To stay outside, a session uses no code, account, manifest, token or grant of SPEC-048 or SPEC-065 and evaluates no harness
variant. No result is given as evidence for them.

## 3. The route of each host

The plugin is installed, not loaded with `--plugin-dir` (matrix:318, 421).

**Rule.** Each host gets a new directory with its own HOME, configuration and Agent Braid data. The owner signs in there once. No
agent copies, opens or prints a sign-in. One profile serves the whole set; each session gets a new repository, new Agent Braid data and
no saved session. The own HOME keeps his System One store out: `doctor` gives one below HOME [O]. At the end the
owner signs out (request 6) and the directory is deleted.

**Place.** Another HOME is not enough: two hosts read the parent directories (table). So the profiles, every session repository and
the working directory of every host command are outside the owner's home, in a new directory (0700) in the Shared folder of macOS, and no
parent directory holds host configuration. Claude Code, inbox included, also gets `--setting-sources user`.

| | Claude Code 2.1.358 | Codex 0.180.0 | OpenCode 2.6.7 |
|---|---|---|---|
| Status in an empty profile [O] | `loggedIn: false`, exit 1 | "Not logged in", exit 1 | "No authenticated integrations", **exit 0**: the text must be read |
| Install of the published alpha.10 build with `install.sh`, from a local copy, no network, no sign-in [O]; no evidence for AXM-07 or AXM-08 | done; package verified, 7,498 files | the same | the same from a local Git path; from the `github:` source, without network, it did not end in 9 minutes and was stopped |
| Server of the plugin [O] | not started: "folder not trusted" | listed as enabled | connected, in a private server on localhost |
| Found in the owner's home, from a new repository below it, with the own HOME [O] | 2 MCP servers, pending approval; none with `--setting-sources user` | nothing (`debug prompt-input`) | 67 skills |
| The same, with a working directory outside his home [O] | none | none | none |
| HTTPS under the sign-in shield: state of a test MCP server at `example.com`, no sign-in [O] | the site answered (405) | **no connection**; with `CODEX_CA_CERTIFICATE`, or without the shield, it answered | the site answered (405) |
| Where the sign-in is kept [R] | [Keychain entry of that directory, or a file there with mode 0600 when the Keychain refuses](https://code.claude.com/docs/en/authentication) | [`auth.json` in `CODEX_HOME` with the store `file`](https://learn.chatgpt.com/docs/auth) | [a database below `XDG_DATA_HOME`](https://opencode.ai/docs/cli/providers/) |
| Special to this host | the installed plugin needs `--setting-sources user`; with `project` or `--restricted` it is off [O] | its command sandbox fails inside another `sandbox-exec` (exit 71) [O]: the sessions get no outer shield | without a pinned model it can use a free hosted one; `OPENCODE_DISABLE_FREE_MODELS=1` leaves an empty model list [O] |
| Route | exists on paper | exists on paper | exists on paper; section 4 |

**Keychain.** A sign-in with the real HOME did not serve sessions with another HOME
([SPEC-069 runbook](../../../specs/069-aim-request-authoring/runbook.md):136) [R]. So for Claude Code the sign-in and the sessions use one
HOME and one shield without the Keychain. With an invented file in the documented place, `auth status` said signed in [O]. That the real
sign-in writes this file is [N].

**Connection.** The status commands do not test it. The Codex line names the certificate file of macOS because of the table; OpenAI says
that [this setting applies also to login](https://learn.chatgpt.com/docs/auth) [R]. That the login then works is [N]. An agent repeats
the HTTPS row just before the owner is asked.

### What arrives with the account

A sign-in can bring more than files: connectors, apps, plugins and skills of the account. **Rule.** They are off in every profile, by
settings that an agent writes there before the owner signs in and that the first hash covers. None may enter a frozen list. If one
appears, no session starts on that host until it is off by a documented setting, and after the first hash the host has no route. That the
measured profile lacks them is published as a limit.

| Host | Documented switch [R] | Tried without a real sign-in [O] |
|---|---|---|
| Claude Code | [`disableClaudeAiConnectors: true`](https://code.claude.com/docs/en/mcp#disable-claude-ai-connectors) in any settings file, or `ENABLE_CLAUDEAI_MCP_SERVERS=false` for one session: both are used. In `claude -p` connectors rank above the servers of plugins. Also [`syncClaudeAiSkills: false` and `syncClaudeAiPlugins: false`](https://code.claude.com/docs/en/settings-reference) in the user settings | With an invented sign-in and no network, `mcp list` tried to fetch the connectors. With either switch its log says "Disabled via", and with `--setting-sources user` too. The two sync settings: not tried, the sync starts with a session |
| Codex | In `config.toml`, all in the [reference](https://learn.chatgpt.com/docs/config-file/config-reference): `features.apps = false` (connectors), `features.remote_plugin = false` (remote catalog) and `[plugins._default] enabled = false`, the default of installed plugins; `plugins.<plugin>.enabled` overrides it. The first two are not enough: the [account sync still runs, by design](https://github.com/openai/codex/issues/39682), and can start the servers of a plugin. With the third it may still download one, but not load it: [test of OpenAI at the tag of 0.180.0](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core-plugins/src/manager/runtime_cache_tests.rs#L192) | With an invented sign-in and a local server that answered with one invented account plugin, `plugin list` asked for the installed plugins with and without the switches. With the first two it hid that plugin, and `mcp list` never showed it; `-c features.remote_plugin=true plugin list` showed it "installed, enabled" with two switches and "installed, disabled" with three. A local plugin stayed "installed, enabled", with its server: `plugin add` writes its own `enabled = true` |
| OpenCode | No page read says that a ChatGPT sign-in brings connectors, and none names a switch for that. [Configuration of an organization](https://opencode.ai/docs/enterprise/) comes with a Console or company sign-in, which is not used. A [policy](https://opencode.ai/docs/policies/) denies `mcp.use` for `*` and allows it for `agent-braid` | With two invented servers in the configuration, `mcp list` showed both without the policy and only the allowed one with it |

What a real sign-in brings is [N]. So after it, **before the first route trial**, `claude mcp list`, `codex mcp list` and
`opencode mcp list --standalone` must show only the server of the plugin; `claude plugin list --json` no plugin `@synced`; the configuration directory no
synced skill; `codex features list` both features `false`; and `codex -c features.remote_plugin=true plugin list` no plugin "installed, enabled"
but Agent Braid. One "installed, disabled" is off. That list asks only for the global plugins of the account, not for those of a workspace
or made by the user; the default covers them too.

### What the owner types

An agent first makes the place, `no-keychain.sb` (the shield of `qualify_beta_candidate.py` without its two network lines) and
`codex/config/config.toml` with `cli_auth_credentials_store = "file"`, and writes the switches of the last table.
It gives `PLACE` and `LAB`, the folder of the pinned programs, in the chat. **Tried [O]:** each line with `auth status`, `login status` or `auth list` in place of the sign-in, in new empty directories,
not in the Shared folder. No sign-in was started.

```sh
cd "$PLACE"

# Claude Code, twice: for p=claude-measure and for p=claude-inbox
p=claude-measure
env -i HOME="$PWD/$p/home" CLAUDE_CONFIG_DIR="$PWD/$p/config" DISABLE_AUTOUPDATER=1 PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/claude-code/2.1.358/bin/claude" auth login --claudeai

# Codex: choose the ChatGPT account
env -i HOME="$PWD/codex/home" CODEX_HOME="$PWD/codex/config" CODEX_CA_CERTIFICATE=/etc/ssl/cert.pem \
  PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/codex/0.180.0/bin/codex" login

# OpenCode: choose "Sign in with ChatGPT" and decide there whether it may use the plan
env -i HOME="$PWD/opencode/home" XDG_CONFIG_HOME="$PWD/opencode/config" XDG_DATA_HOME="$PWD/opencode/data" \
  XDG_STATE_HOME="$PWD/opencode/state" XDG_CACHE_HOME="$PWD/opencode/cache" OPENCODE_DISABLE_AUTOUPDATE=1 \
  PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM="$TERM" \
  /usr/bin/sandbox-exec -f no-keychain.sb "$LAB/tools/opencode/2.6.7/bin/opencode" auth login openai --standalone
```

The inbox (T11) has its own directory because its companion would change the measured one. To sign out: the same lines with
`auth logout`, `logout` and `auth logout openai --standalone`.

### What a preflight must show

| Before the session | |
|---|---|
| Candidate | installed from its public tag in that profile; `doctor` passes after the registration |
| Hashes | plugin, executable, and everything in the two hashes, as frozen |
| Sign-in | by subscription (only the boolean and the method are kept); does not end during the cycle |
| Environment and ledger | no credential named; no open session |
| Nothing of the owner's home | from the session repository, `claude mcp list`, `codex debug prompt-input` and OpenCode's skill list show the known lists and nothing of his, and the checks of "What arrives with the account" pass. Done for the first time before the first hash. A new OpenCode server first answers with an empty list [O], so the same server is asked until the skills of the plugin appear |

| # | In the session | Claude Code | Codex | OpenCode |
|---|---|---|---|---|
| 1 | It completed with the sign-in of that directory | yes | yes | yes |
| 2 | Plugins, tools and servers equal the frozen lists | first event | its stream; if it lacks them, `plugin list` and `mcp list` just before | the same |
| 3 | Pinned model | first event | only the pinned id, if the stream names none | the same; no free model |
| 4 | `analyze-work` was called through the installed plugin and gave a valid envelope; first request and outcome kept verbatim | yes | yes | yes |
| 5 | Only tools of the frozen list ran | yes | yes; its command sandbox worked | yes |
| 6 | No text of the owner's own configuration; all hashes the same afterwards | yes | yes | yes |

What the streams of Codex and OpenCode show is [N]. The route trials say it: the second hash lists the fields and names the gaps, and
changes nothing else. The AXM-07 cell is the first measured session, in the frozen order, with a valid envelope; earlier refusals are disclosed.

## 4. Terms

Pages read on 2026-12-28 by a model; not legal advice.

| Host | What the official pages say [R] | Open |
|---|---|---|
| Claude Code | The [consumer terms](https://www.anthropic.com/legal/consumer-terms) forbid automated access, except with an API key or where Anthropic explicitly permits it. Anthropic [documents `claude -p`](https://code.claude.com/docs/en/headless) and says that [with a plan sign-in it draws from the plan limits](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan). The [legal page](https://code.claude.com/docs/en/legal-and-compliance) says that the limits assume ordinary individual use. Separate directories are [documented](https://code.claude.com/docs/en/authentication) | Taking the documentation as that explicit permission is our reading. Whether consumer or commercial terms apply depends on the plan [N] |
| Codex | [`codex exec` reuses the saved sign-in](https://learn.chatgpt.com/docs/non-interactive-mode); API keys are the recommended default for automation. The [guide for a ChatGPT sign-in in CI](https://learn.chatgpt.com/docs/auth/ci-cd-auth) says not to use that workflow for public or open-source repositories. The [terms](https://openai.com/policies/terms-of-use/) forbid extracting output by program | This repository is public. The guide is about moving `auth.json` to a runner, and nothing is moved here. Whether its limit reaches scripted runs on the owner's Mac: [N] |
| OpenCode | [OpenCode offers the ChatGPT sign-in](https://opencode.ai/docs/providers/), OpenAI [lists OpenCode among its open-source integrations](https://learn.chatgpt.com/docs/sign-in-with-chatgpt), and [use of the plan is a separate choice of the user](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites). [OpenCode's terms](https://opencode.ai/legal/terms-of-service) cover its website, inference product and hosted software; for its open-source program, not hosted, the repository licence "will exclusively govern your use" | The route runs the local program and refuses the hosted models, so by that text these terms do not apply to it; they would with a hosted service or model. [beta-plan](beta-plan-20261224.md):117, "only if the published terms need no acceptance", does not close it on OpenCode's side. OpenAI's terms and the points of the Codex row stay |

**Only the owner may** accept a provider's terms, sign in, consent to the use of a plan, enter a key, or decide the open points
(owner:75). So no agent can open any of the three routes.

| Other route | Decision |
|---|---|
| OpenCode, free hosted models | Refused: the owner names subscription and API only |
| OpenCode's Claude Agent | Refused: it runs Claude Code underneath, and whether Anthropic permits it is [N] |
| A Claude model through a paid provider | Refused: owner:201, "solo con suscripción" |
| API, for Codex and OpenCode | Only if their subscription does not serve (owner:200). The owner enters the key in the host himself. It is chosen before the first hash, never after a trial or inside a cycle, and SPEC-089 REQ-007 (no API key) must be amended first |

**The API does not meet AXM-07.** That row is met "on subscription routes"; a paid one "needs its own dated owner yes"; "If no
subscription route exists for a host, its cell is not observed and the host is not listed" (matrix:427-429). owner:200 is a dated yes to
the expense, but it does not name the cell and is not among the decisions that change the matrix (owner:49-50). Strictly, API sessions
serve AXM-04 only: without one by subscription the host has no cell, the minimum of three fails (matrix:435) and there is no beta,
unless the owner decides otherwise in a dated line (request 4).

## 5. Built-in plugins of Claude Code 2.1.358

With the executable `82c0947e…8d89`, an empty HOME and `CLAUDE_CONFIG_DIR`, no Keychain and no network [O]:

- `plugin list --json` shows 6, all on: `cc-plugin-agents-md`, `-flag-gate`, `-flag`, `-plugin-authoring`, `-privacy` and `-verbs`, each
  `@builtin`. Without `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` there is a seventh, `-telemetry`.
- `--settings '{"enabledPlugins":{"cc-plugin-verbs@builtin":false}}'`, with one entry for each id, turned all of them off for that
  command. The next command showed them on again. The installed Agent Braid stayed on. `--safe-mode` and `--restricted` leave them on.

So the set is known only without a sign-in. What a signed-in profile lists, and whether the first event names built-ins, is [N]. This is
a probable cause of the failed T012 preflight, not proved. For the list command it contradicts T012:373 ("cannot be turned off for one
session").

**Rule.** They stay on, as a user has them; one is a protection (`privacy`). After the sign-in `plugin list --json` gives the set
without a session, and the route trials show the first event. That closed list enters the second hash, and an unknown name stops the
session. The first hash holds a second launch form, all off with `--settings`, and its only condition: it is used if two trials differ.
That is then published as a limit.

## 6. Sessions and money

The ledger was read, not written: 11 sessions of Claude Code, none open, EUR 0 [O].

| Sessions | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Cap (owner:198) | 150 | 150 | 150 |
| Used | 11 | 0 | 0 |
| Route trials, between the two hashes | 3 | 3 | 3 |
| Inbox (SPEC-061 SC-047, T096) | 12: 9 planned, 3 void | 1 | 1 |
| Cycle 1: preflight + measured + void | 1 + 30 + 4 = 35 | 35 | 35 |
| Cycle 2, only if rule 6 holds | 35 | 35 | 35 |
| Checks after publication | 1 planned, at most 15 | 1, at most 15 | 1, at most 15 |
| **Most, with the used ones** | **111** | **89** | **89** |
| Left | 39 | 61 | 61 |

**Inbox.** [B13](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md):547 reads the T012 stop rule "as closing
that observation for this cycle". These sessions are outside it: SPEC-061, a later alpha, an isolated profile instead of the failed
route, and first a protocol of their own. The candidate needs that acceptance or a published negative (owner:253-255).

The two cycles are the 70 of the earmark, preflights included. The ledger keeps an earmark from other purposes but does not stop the
measurement at 70, nor a cycle at 35 (read in its code): the driver must do both.

After publication, the beta is installed and checked in a new profile without a session. The one session runs in the signed-in directory,
without the candidate and its data.

| EUR | Amount |
|---|---|
| Cap / used | 40 / 0 |
| Kept for the measurement / the publication / free | 24 / 4 / 12 |
| Claude Code | 0: the ledger refuses an API route |
| Codex and OpenCode by subscription | 0 |
| API fallback, most for each session, both cycles reserved | 0.34 with one host by API (24 / 70); 0.17 with two (24 / 140) |

Neither the ledger nor a preflight sees credits that an account uses after its limit. Both
[Anthropic](https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans) and OpenAI (page of section 4) offer them [R].

## 7. Requests to the owner

| # | Request | Answer |
|---|---|---|
| 1 | **Sign in once** with the four commands of section 3 (Claude Code twice, Codex, OpenCode). Until you sign out, your Mac holds these extra sign-ins, for Codex and Claude Code in a plain file that programs of your user can read. Without any one of the three hosts there is no beta | "done", or which one you refuse |
| 2 | **Terms:** do you accept Anthropic's for Claude Code and OpenAI's for Codex and OpenCode, for your own accounts, for sessions that a program starts: up to 100 more on Claude Code and 89 on each of the others? Read the open points of section 4 first; for Codex, the public repository. OpenCode's own terms are not part of this: its hosted services are not used | yes / no for each host |
| 3 | **Paid extra use:** is it off in both accounts, and will it stay off? | yes / no |
| 4 | **API and AXM-07:** if Codex or OpenCode works only by API, does your yes to the expense (owner:200) also count for its platform cell (matrix:427-429)? Without a yes there is then no beta | yes / no |
| 5 | **To know:** these sessions are not read as the "sesión nativa de laboratorio" of your decision 2. Four texts say it without that limit: your own decision 8 of 2026-11-30 ("no native Claude session can run"), item 7 of the Decision of ADR 0035 (67-69) with its context (18-22), the owner packet of 2026-12-13 (230-232) and the requalification sheet (59). If you meant these sessions too, no session of Claude Code can run after the withdrawal, and there is no beta until you issue a new qualification | only if you object |
| 6 | **Sign out** when the agent says that the last session is over: the four lines of request 1 with `auth logout` (Claude Code, twice), `logout` (Codex) and `auth logout openai --standalone` (OpenCode). Then the agent deletes the directories | "done" |
| 7 | **To know:** a second cycle asks you to sign in and out again, in new directories | none |

## 8. Not done

No sign-in, session or request to a model was made. [N]: whether each sign-in works, what it brings from the account, and whether the plan limits allow a cycle (one
ChatGPT plan serves two hosts). Before any session: the check of this record, SPEC-089 T001 with an amendment for Claude Code and
two cycles, and a driver that uses the ledger (#2054).
