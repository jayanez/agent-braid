# Agent Braid plugin marketplace

This versioned distribution includes the Agent Braid runtime and skills for Codex,
Claude Code and OpenCode on macOS arm64 and Linux x86_64. Install once per user in each
host, then explicitly select repositories through setup. Git and the selected
native host are prerequisites; Python, pip, uv, Node and Docker are not required.

```sh
codex plugin marketplace add https://github.com/jayanez/agent-braid.git --ref plugin-dist
codex plugin add agent-braid@agent-braid
```

```sh
claude plugin install agent-braid \
  --marketplace 'https://github.com/jayanez/agent-braid.git#plugin-dist' --scope user
```

```sh
opencode plugin add 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'
```

Or use the [source installer](https://github.com/jayanez/agent-braid/blob/develop/install.sh):

```sh
curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh \
  | sh -s -- --host all
```

`--host all` installs for every supported host found on your PATH (Codex, Claude Code,
OpenCode); `--host codex`, `--host claude` or `--host opencode` selects one. A rerun updates.
For Codex and OpenCode it verifies the package before the host changes. `--uninstall` with
`--host` removes the plugin and keeps registered workspaces, results and consents.

Open Agent Braid setup, select repositories, inspect and apply the exact preview,
and reconnect MCP (in OpenCode, `opencode reload`). Availability across repositories does not grant unrestricted
filesystem access. Analysis is the default; setup does not issue execution grants
or start provider sessions. Native managers own updates and removal; private
configuration/results live outside their plugin caches.

This is an engineering package. It has its documentation, with its maturity, in `plugins/agent-braid/README.md`, its
provenance in `plugins/agent-braid/provenance.json`, the complete file inventory in
`plugins/agent-braid/package-inventory.json`, the list of components in `plugins/agent-braid/sbom.cdx.json` and the
licenses in `plugins/agent-braid/LICENSES/`.
The corresponding source is not in this branch: the plugin documentation gives the address of its archive, an asset of
the release of the same version, and the source commit of this repository. `provenance.json` has the SHA-256 of the archive.
Software/executable material is AGPL-3.0-only; documentation/skill instructions are
CC-BY-SA-4.0; bundled dependencies retain their included licenses. Inventory
verification is not publisher authentication, scientific acceptance or official
directory approval.

No host verifies where this branch comes from. You can compare a release with what the build workflow
attested: [check a release before you install it](https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/NATIVE_PLUGINS.md#check-a-release-before-you-install-it).
That attestation is not a signature of the publisher, and older releases have none.

[Full installation guide](https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/NATIVE_PLUGINS.md)
· [Support](https://github.com/jayanez/agent-braid/issues)
