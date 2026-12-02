# SPDX-License-Identifier: AGPL-3.0-only
# SPEC-084 trial image: claude-code preinstalled and verified (owner decision 2026-12-01,
# specs/084-harbor-evaluation-substrate/evidence/owner-decisions-20261201.md).
#
# The base is the T003 pin (ubuntu:24.04 index by digest). The claude-code binary comes from
# its versioned release path, and BuildKit refuses it unless its SHA-256 equals the linux-arm64
# checksum of the 2.1.333 release manifest pinned in scripts/har_harbor_gates.py. No installer
# script, no package manager, no network at run time, no credential: Harbor's claude-code
# adapter finds `claude --version` = 2.1.333 on PATH and skips its unpinned bootstrap.sh.
# scripts/har_harbor_gates.py checks this file offline (image_recipe_problems); the owner
# builds it with the command in evidence/t006-network.json (runPlan.preconditions).
FROM docker.io/library/ubuntu@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

ADD --checksum=sha256:98fbb6645712107686cffc5813b1cf9048611ebf5b7dcc2fe843cebf95ff75b2 https://downloads.claude.ai/claude-code-releases/2.1.333/linux-arm64/claude /usr/local/bin/claude

RUN test "$(uname -m)" = aarch64 \
    && chmod 0755 /usr/local/bin/claude \
    && echo "98fbb6645712107686cffc5813b1cf9048611ebf5b7dcc2fe843cebf95ff75b2  /usr/local/bin/claude" | sha256sum -c - \
    && DISABLE_AUTOUPDATER=1 /usr/local/bin/claude --version | grep -q '^2\.1\.333 '

LABEL org.agent-braid.spec="SPEC-084" \
      org.agent-braid.base="docker.io/library/ubuntu@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b" \
      org.agent-braid.claude-code.version="2.1.333" \
      org.agent-braid.claude-code.platform="linux-arm64" \
      org.agent-braid.claude-code.sha256="98fbb6645712107686cffc5813b1cf9048611ebf5b7dcc2fe843cebf95ff75b2"
