# Agent Braid native plugin

Agent Braid inspects agent interactions, explains conflicts and carries bounded evidence forward. This local plugin includes its Python runtime, the existing tooling MCP implementation, five canonical product skills and a setup workflow. No Python, pip, uv or Node installation is required by the user. Git and a supported local Codex, Claude Code or OpenCode client remain prerequisites.

Install at user scope from the Agent Braid marketplace. Open setup (Claude Code: `/agent-braid:setup`; Codex: select the Agent Braid `setup` skill), select repositories, inspect the private configuration/results destinations, apply the exact preview and reconnect MCP. For one repository and its worktrees, `launch plugin register`, run inside it, shows the list and asks once. Selection is per repository; global plugin availability is not unrestricted filesystem access. Analysis is the default. Execution requires explicit operator configuration and existing exact grants; setup never creates grants or starts provider sessions.

No workflow ships in this package.

The host manages plugin updates and removal. Shared configuration and private results live outside its plugin cache and survive those operations. Use setup to unregister a workspace without deleting its source or evidence, and `launch plugin delete-data`, before uninstalling, to delete all of that data after one question. Legacy manual installations can be migrated only using their matching ownership receipts.

This is a research-alpha engineering package. See provenance.json and package-inventory.json for the exact software/runtime identities and license inventory. Byte verification is not native host acceptance or official directory approval. Official listing status must be checked independently.

The corresponding source of this package is not inside it. It is one archive, an asset of the release of the same version: {sourceArchiveUrl}. Its SHA-256 is in `provenance.json`, under `correspondingSource`. The same source is commit {sourceCommit} of the public repository https://github.com/jayanez/agent-braid.

`sbom.cdx.json` lists the components of this package in the CycloneDX format, and says what the list does not cover.

Support: https://github.com/jayanez/agent-braid/issues

Software and executable materials: AGPL-3.0-only. Documentation and skill instructions: CC-BY-SA-4.0. Bundled Python and third-party packages retain their own included licenses. See LICENSE, LICENSES and provenance.json. LICENSES/runtime/libraries.json lists the libraries inside the Python runtimes, such as OpenSSL and SQLite, each with its license text next to it, and what the lists do not cover. LICENSES/runtime/crates.json lists the Rust crates inside cryptography, pydantic_core and rpds-py, with their license texts in LICENSES/runtime/crates.

Invoke the product skills in Claude Code as `/agent-braid:analyze`, `/agent-braid:plan`, `/agent-braid:evidence`, `/agent-braid:execute`, `/agent-braid:recover` and `/agent-braid:setup`; in Codex select the plugin skill (expected qualified name `agent-braid:analyze`, not yet observed natively). Plugin skills are unprefixed because the host namespace already carries the plugin name. Skill text refers to tools by their bare MCP names (for example `analyze-work`); Claude Code keeps the hyphens in host tool ids and Codex rewrites them to underscores. Codex does not display MCP prompts and the plugin publishes none.

OpenCode (from `0.1.0-alpha.7`) installs this package as a plugin from its Git source with `opencode plugin add 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'`; it loads the packaged skills (`analyze`, `plan`, `evidence`, `execute`, `recover`, `setup`, `telemetry-audit` and, only in a build made with `--include-harness`, the read-only `harness` skill) and the commands `agent-braid-setup` and `agent-braid-reconnect`, with tools named `agent-braid_<tool>`.
