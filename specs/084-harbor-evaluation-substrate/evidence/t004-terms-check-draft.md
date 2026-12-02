# SPEC-084 T004 provider-terms check (draft)

Status: `owner-decided-blocked`

Owner decision of 2026-12-02: "C: cerrar T004 bloqueado" (`evidence/owner-decisions-20261202c.md`).
T004 is closed as blocked (`evidence/t004-outcome.json`). The draft below is kept as written.

Q6 of 2026-12-02 (`evidence/owner-decisions-20261202b.md`) asked the orchestrator to draft the
provider-terms check that tasks.md T004 requires before any authentication attempt. This is
that draft. It is research, not legal advice, and it records no decision. The owner confirms
it with a yes, rejects it, or asks for changes. Until the owner says yes, no terms check is
recorded and T004 stays blocked.

## The route being checked

OD-3 (a) as chosen in Q7: a Claude Code process inside a Harbor container (Docker Desktop on
the owner's own Mac) sends its model requests to a host-side proxy on `127.0.0.1:18406`. The
proxy adds the owner's own Claude subscription credential (a Pro, Max or Ultra plan, not an
API key) and forwards each request to `api.anthropic.com`. The credential never enters the
container. Only the owner uses it, for the owner's own evaluation jobs, at EUR 0 cash spend,
within the SPEC-049 D2 quota caps. No other person gets access, and nothing is resold.

## Sources

All pages were retrieved on 2026-12-02. Quotes are short excerpts; read the full page before
deciding.

| # | Source | Version shown |
| --- | --- | --- |
| S1 | Consumer Terms of Service, <https://www.anthropic.com/legal/consumer-terms> | effective Oct 8, 2025 |
| S2 | Usage Policy, <https://www.anthropic.com/legal/aup> | effective Nov 12, 2026 |
| S3 | Claude Code docs, Legal and compliance, <https://code.claude.com/docs/en/legal-and-compliance> | undated page |
| S4 | Claude Code docs, Authentication, <https://code.claude.com/docs/en/authentication> | undated page |
| S5 | Claude Code docs, Development containers, <https://code.claude.com/docs/en/devcontainer> | undated page |
| S6 | Claude Code docs, Other LLM gateways, <https://code.claude.com/docs/en/llm-gateway> | undated page |
| S7 | Claude Code docs, Gateway compatibility guide, <https://code.claude.com/docs/en/llm-gateway-protocol> | undated page |

## What each source says

**S1, Consumer Terms.** S3 says these terms govern Claude Code for Free, Pro, Max and Ultra
users. Section 3 forbids access "through automated or non-human means", with an exception for
an API key or where Anthropic "otherwise explicitly permit[s] it". Section 2 forbids sharing
account login information and making the account "available to anyone else".

**S2, Usage Policy.** Under "Do Not Abuse Our Platform" it forbids anyone to "Resell, proxy, or
otherwise provide access to Claude through unauthorized means". It also forbids circumventing
the "account sign-up or log-in process".

**S3, Claude Code legal and compliance.** It says OAuth is "intended exclusively for purchasers"
of subscription plans and supports "ordinary use of Claude Code". Third-party developers may not
"route requests through Free, Pro, Max, or Ultra plan credentials" on behalf of their users.
Developers may not "collect, store, or intermediate Claude.ai credentials or session tokens", and
sign-in "must complete through Anthropic's own flow". The restriction does not prevent an end
user "from signing in to the unmodified Claude Code binary" with their own subscription. Plan
limits "assume ordinary, individual usage of Claude Code". Anthropic may enforce these
restrictions "without prior notice".

**S4, Authentication.** `claude setup-token` makes a one-year OAuth token for "CI pipelines,
scripts, or other environments" without a browser. Claude Code reads it from
`CLAUDE_CODE_OAUTH_TOKEN`. The token "authenticates with your Claude subscription".

**S5, Development containers.** It documents Claude Code inside a container, signed in with a
Claude account, and passing a `setup-token` token into a container as a secret. It warns that a
bypassed session can exfiltrate "the Claude Code credentials stored in" the container.

**S6 and S7, gateways and proxies.** Claude Code supports a gateway or proxy through
`ANTHROPIC_BASE_URL`. With a subscription login and no gateway credential, the login "remains
the active credential" (S6). The gateway must forward `Authorization` and the OAuth capability in
`anthropic-beta` (S6, with the header details in S7); stripping that capability fails the request
with 401 (S7). In that documented pattern the login stays in the client, and the gateway only
passes it through.

## What is clear

1. Anthropic documents a `setup-token` token for Claude Code in scripts and CI (S4), and Claude
   Code inside a container (S5).
2. Use must stay with the plan's owner: no sharing, no access for anyone else, no resale (S1, S2,
   S3).
3. A paid API key (OD-3 (c)) is the route the terms prefer for products and services built for
   others (S3), and it breaks EUR 0. It is already rejected.
4. Plan limits assume ordinary, individual use (S3). D2 caps keep the use small, but heavy
   automated evaluation is outside what the limits were priced for.

## What is unclear

0. **Whether S4 and S5 are the "explicit permission" of S1.** S1 section 3 allows automated
   access where Anthropic explicitly permits it. S4 and S5 describe automated use, which suggests
   permission for Claude Code itself, but no source says that they are that permission.
1. **A proxy that injects the token.** The documented subscription-through-proxy pattern keeps
   the login in the client (S6, S7). The Q7 proxy instead holds the token on the host and adds
   it to the request. S3 forbids developers to "intermediate" session tokens and requires sign-in
   to complete through Anthropic's own flow, and S2 names "proxy" among the forbidden ways to
   provide access. The S3 sentence on routing requests "on behalf of their users" suggests these
   clauses target giving access to others; this route gives none. Whether a one-user, own-machine proxy counts as
   "intermediating" is not answered by any source found.
2. **The source of the token.** Reading Claude Code's own keychain login from a separate program
   is not described anywhere. A `setup-token` token is documented for scripts (S4), but only as
   a variable that Claude Code itself reads.
3. **Evaluation jobs as "ordinary use".** Harness evaluation runs many short automated trials.
   No source says whether that is ordinary, individual use (S3).
4. **The client inside the container.** With no credential in the container, the Claude Code
   client may not start without a placeholder credential. A placeholder in
   `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_API_KEY` is refused by the T005 route check today. How
   the client is configured is a design question for the T004 run, not a terms question, but
   it changes what the proxy does. A client with no login of its own would not send the OAuth
   capability that S7 says the upstream requires, so the proxy would have to add both
   `Authorization` and that capability. It would then stand in for the client's sign-in instead
   of passing it through, which bears on point 1.

## Options for the owner

- **A. Accept the route as own use.** Record that the terms allow it, because the use is one
  owner's own, on the owner's machine, with no access for others, and the token is a
  `setup-token` token from Anthropic's own flow. Risk: the "intermediate" and "proxy" clauses
  are read in the owner's favour without confirmation, and S3 says Anthropic may enforce its
  restrictions without prior notice, so the risk falls on the owner's account.
- **B. Ask Anthropic first.** For questions about permitted authentication methods, S3 links to
  a contact-sales page. Record the question and keep T004 blocked until an answer arrives. Cost:
  delay, possibly long, and the answer may not come in writing or from a legal source.
- **C. Close T004 as blocked.** Record that the terms do not clearly allow the route. Under Q6
  this is an outcome, not a failure: T004 is not recorded as failed, T004 and T007 stay open,
  and work continues on the current laboratory path meanwhile. Neither spec.md nor tasks.md
  defines a "blocked" outcome for T007 yet; that needs its own owner question.

## Recommendation (not a decision)

B, with C as the result if no clear answer arrives. Unclear points 0 to 2 turn on wording
(S1, S2, S3) that a short answer from Anthropic would settle, and S3's enforcement clause puts
the cost of a wrong reading on the owner's account. Option A rests on an
interpretation the sources do not confirm. If the owner prefers A, the draft suggests a
`setup-token` token passed to the proxy by environment variable, not a token read from Claude
Code's own keychain login. That keeps the token inside Anthropic's documented sign-in flow
(S3, S4).

## Limits

- Retrieved once on 2026-12-02. The terms and docs change; S3 to S7 carry no date. Re-read them
  before the owner's yes and before T004 runs.
- Only public pages were read. The owner's own plan agreement, any region-specific terms and
  any private correspondence were not checked.
- The orchestrator is not a lawyer, and this is not legal advice.
