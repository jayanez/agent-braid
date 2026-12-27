# Security Policy

## Current status

Agent Braid contains a read-only analyzer and a bounded experimental private Git runtime. The accepted execution domain, authorization and trust assumptions are recorded in [SPEC-020](specs/020-m4-local-git-runtime/spec.md) and [SPEC-021](specs/021-m4-alpha-runtime/spec.md). Production readiness and whole-M4 acceptance are not established. Source-ref promotion, arbitrary repository-code execution and external write adapters remain excluded; owned POSIX filesystem and Git are trusted, and hostile same-UID interference is outside the stated boundary.

## Reporting a vulnerability

Do not disclose an exploitable vulnerability in a public issue. Use GitHub's private vulnerability reporting for this repository when enabled. If that channel is unavailable, contact the repository owner through a private channel listed on the owner's GitHub profile.

Do not include credentials, private repositories, proprietary code, personal data, or live exploit targets in a report.

## Security principles

- Unknown effects are not assumed safe.
- Destructive and externally visible operations require explicit policy.
- Declared tool metadata is evidence, not a trust boundary.
- Replay artifacts must avoid secrets and minimize sensitive state.
- Isolation strength is reported, not implied.
- Model output never grants authorization.
- Certificates must bind to versions and hashes to prevent evidence substitution.
- Adapters follow least privilege and restrict effect domains where possible.

## What the Git analysis still trusts

A Git analysis starts the user's own Git in a repository that the user registered. It reads no user or system configuration except the place of the user's ignore file, and it starts no program that the repository names (Git 2.31 or later; for `analyze` and `prepare`, Git 2.45 or later). It still trusts these. A report with a working-tree source names the first two in its `limits`:

- the repository's own configuration, for what neither starts a program nor hides a submodule, such as line endings and `core.fileMode`: with `core.fileMode` false, a change of the executable bit alone is not seen;
- ignored files: they are looked at only on the paths that the other source changes;
- the Git program that the absolute entries of the `PATH` of the session name.

The details, and what leaves the machine, are in [the privacy document of the plugin](docs/tooling/PLUGIN_PRIVACY.md).

## Anticipated threat model

The project expects to address:

- prompt or tool-description injection into effect analysis;
- false or incomplete effect declarations;
- time-of-check/time-of-use races;
- stale reads and lost updates;
- duplicated non-idempotent calls;
- unsafe replay of external effects;
- malicious or compromised agents;
- trace tampering and certificate confusion;
- secret leakage through logs, diffs, fixtures, or model context;
- sandbox and worktree escape;
- denial of service through schedule explosion.

Security claims will be versioned with the implementation and tested boundaries.
