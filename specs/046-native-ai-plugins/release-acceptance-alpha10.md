<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Native plugin release record: alpha.10

`0.1.0-alpha.10` is the build of the team pilot with Claude Code. It was published on 2026-12-27: the annotated tag first, public before
18:29 UTC, and then the [GitHub pre-release](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10) at 18:30 UTC. **`plugin-dist` did not move:** the default
installation still gives the withdrawn `0.1.0-alpha.9`, and alpha.10 is installed only by its tag. This record says what was published and what was
seen. It is not a human acceptance, and it closes no task.

| Item | Value |
|---|---|
| Tag | `agent-braid--v0.1.0-alpha.10`, tag object `40f4af210d6b99d0369fda5af8520df0b59d1121` |
| Package commit, which the tag names | `d5d036186f9dd9d551e0acbdc0aaf701175769f8`, on top of `fb6db542f547db28df41ea34e7bbe997ed09c81a` (alpha.9) |
| Source commit | `10c36e9f445d19c93b0fae83f3f86e82452053f9` of `develop` |
| `treeSha256` of the build | `8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a` |
| Builds, with the same digest | runs [52126119807](https://github.com/jayanez/agent-braid/actions/runs/52126119807) (published) and [52126176058](https://github.com/jayanez/agent-braid/actions/runs/52126176058) |
| Qualification on Linux and on macOS without a host | run [52127732571](https://github.com/jayanez/agent-braid/actions/runs/52127732571) |
| Variant | `none`: no companion plugin, no notices, no hooks |

| Artifact | SHA-256 |
|---|---|
| `plugins/agent-braid/package-inventory.json` | `1f5d95a85496d46824e2f541a45524584fba1d08b8eeb071bb27b82f831982a5` |
| `plugins/agent-braid/provenance.json` | `982ab31faee19e7bdad9afa4e27c078f773492242a156974e03b48c9f215d38f` |
| `sources/agent-braid-0.1.0-alpha.10-source.tar.gz` | `f3df3fca64fba7a956a81af38d6dd13274fc7430dd5e92de0491bf8769b19a7e` |

The tag has 7,503 files, and the package inventory lists 7,498.

## Decision

The owner delegated the publication of the pilot as a tag and a pre-release
([delegation](../../docs/development/plans/beta-owner-delegation-20261224.md)). The tech lead agent decided it on 2026-12-27, after three independent
model reviews did not refute the pilot gate ([ledger](../../docs/development/plans/beta-progress.md#decision-log)). No person reviewed the build.

## Observed with the public tag

All of it without a session of a model host.

- **The tag is the measured build.** A fresh public clone of the tag has the same files as the build output (`diff -r`).
- **Time to a first answer from the public tag,** three runs on each system, slowest: 9.7 s on Linux x86_64
  (run [52152508683](https://github.com/jayanez/agent-braid/actions/runs/52152508683)) and 23.5 s on macOS arm64.
  A script typed the commands ([figures and limits](../../docs/pilot/README.md#the-checks-of-the-pilot-build)).
- **Update, going back and uninstalling with the public tags** on macOS arm64 with Claude Code 2.1.358, in new home directories: alpha.9 installed and used, updated to alpha.10,
  back to alpha.9, to alpha.10 again and uninstalled. After each change every earlier data file was there with the same content, except the usage counters, which only
  grew. Both workspaces answered with each version ([record](evidence/version-changes-alpha10.json)).
- **The installation without `--ref`** gave alpha.9, as said above.
- **Managed settings** on a disposable Linux runner with Claude Code 2.1.358: the 11 examples gave what the
  [administrator guide](../../docs/pilot/ADMIN_GUIDE.md#managed-settings) says, with no difference (run [52153145540](https://github.com/jayanez/agent-braid/actions/runs/52153145540)).

## Not observed

- A session of Claude Code with this build, on any system: how Claude chooses the tool, words the answer or shows an error.
- Codex and OpenCode with this build. The pilot does not cover them.
- The version changes from the public tags on Linux. There they were run with the same files from a local marketplace (run 52127732571).
- The time of a person who follows the guide.
- A signature: the release has none. An SBOM of the whole product does not exist.

**Open at the publication:** no critical or high security finding, three medium ones (two only with an old Git, and the missing signature) and ten low ones. The licence
texts have [two small gaps](../../docs/tooling/DATA_AND_LICENSE_NOTE.md#7-third-party-components). The owner was asked about them and has not answered, so they are not accepted.

Known faults and limits: [release notes](../../docs/tooling/RELEASE_NOTES_ALPHA10.md#not-validated) and
[security review](../../docs/development/plans/security-review-alpha10-20261227.md).
