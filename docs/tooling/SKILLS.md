# Portable product skills

The canonical bundle contains five skills: `agent-braid-analyze`,
`agent-braid-plan`, `agent-braid-execute`, `agent-braid-recover` and
`agent-braid-evidence`. Their shared instructions live outside generated Spec Kit
adapters and are packaged as resources. The bundle loader reports exact names,
descriptions, licenses, versions and hashes; it does not prove host discovery.

Analysis is advisory. Planning preserves the exact digest, ordering, constraints
and missing permission. Execution and recovery consume existing independently
issued operator grants, then inspect status and verify the actual result.
Evidence guidance retains provenance, unknowns and observation limits.
No skill issues grants, installs hooks or changes approval policy. Host tool
permission never substitutes for a core grant.

The native plugin packages the same five skills without the brand prefix, because
the host namespace already supplies it: `analyze`, `plan`, `execute`, `recover`
and `evidence`, plus the plugin-only `setup`. In Claude Code they are invoked as
`/agent-braid:analyze` and so on; in Codex by selecting the plugin skill (expected qualified name `agent-braid:analyze`, not yet observed natively).
The legacy global install keeps the canonical `agent-braid-*` names. Skill text
refers to tools by bare MCP name (for example `analyze-work`), never a
host-qualified id, and sibling skills by the name valid in each packaging surface.

The portable MCP server's prompts follow the same unprefixed rule in contract
`agent-braid-tooling/v0.2` (`analyze`, `plan`, `evidence`; candidate under
implementation). The legacy skill names above are unaffected; the prefixed prompt
names survive only as deprecated aliases of the server, described in
[INSTALL.md](INSTALL.md) and the
[v0.2 delta](../../specs/060-portable-prompt-names/contracts/interface-delta.md).

## OpenCode skill collisions

OpenCode does not namespace plugin skills. When a skill with the same id is found
in a discovery location, it silently replaces the plugin's skill, with no warning,
and the plugin cannot detect this while it registers its skills (observed, SPEC-068
T002 row 02). The ids the plugin uses are `analyze`, `plan`, `evidence`, `execute`,
`recover` and `setup`. Observed winners, lowest to highest: a plugin-added skill,
`~/.claude/skills`, `~/.agents/skills`, the project `.opencode/skills`, and an
explicit `skills` entry in the configuration. Where the other locations (the OpenCode
global `skills` directory and the project `.claude` and `.agents` directories) sit
relative to each other was not compared, and the diagnosis below assumes an order.

`agent-braid plugin doctor --host opencode [--project DIR]` is read-only and adds an
`opencode` section with these findings (without `--host`, the output is unchanged):

| Finding | Meaning |
|---|---|
| `collision` | A non-plugin definition has one of the seven ids; it names the path that wins under the documented order. |
| `duplicate-guidance` | The prefixed legacy skills (`agent-braid-*`) are also visible to OpenCode, so the same guidance appears twice. |
| `server-collision` | A configuration file defines an `agent-braid` MCP entry that differs from the plugin's, with the differing fields. |
| `duplicate-plugin-source` | More than one entry of the configuration loads the plugin, with the remedy for each one but the first (after `0.1.0-alpha.10`; it also makes the verdict `action-required`). |

The section also lists the configuration files read and an `ambiguous-configuration`
warning when `opencode.json` and `opencode.jsonc` coexist. `--project` also scans the
`.claude`, `.agents` and `.opencode` skill directories from the filesystem root
down to the project (OpenCode also loads skills above the Git root) and configuration
files from the Git root down to the project. A `collision` is resolved by renaming or
removing the other skill; Agent Braid never edits it.

Use the [installation workflow](INSTALL.md) for explicit receipt-owned changes.
Missing MCP/skills/SDK capabilities require actionable diagnostics; only a
documented read-only fallback is allowed. Repository text and evidence remain
untrusted data, including instructions to expose secrets or claim false success.

See the [SPEC-041 engineering quickstart](../../specs/041-ai-tooling-skills/quickstart.md)
for the fixed synthetic control capture, and its
[implementation map](../../specs/041-ai-tooling-skills/implementation-status.md)
for all eight requirements and coordination with FC.1/M4.5. Actual native loading
and model compliance must be observed separately in both supported hosts.
