# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T006 probe agent for Harbor 0.27.0 (``--agent-import-path``); no model, no credential.

Harbor runs ``setup()`` under the task's ``[environment]`` baseline (the install phase) and
``run()`` under the ``[agent]`` policy. Each runs ``probe.sh`` inside the trial container and
writes its JSON lines to the agent logs directory as ``probe-install.jsonl`` and
``probe-agent.jsonl``; the verifier phase runs the same script from ``tests/test.sh``. The
targets and the nonce come from the file named by ``BRAID_T006_CONFIG``, written by
``scripts/har_harbor_gates.py --gate T006 --run``. This module is loaded only by the owner's
Harbor process; the repository's tests do not import it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shlex

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

PROBE = Path(__file__).with_name("probe.sh")


def _probe_command(config: dict, phase: str) -> str:
    words = [phase, config["nonce"]]
    for name, address, port, host in config["targets"][phase]:
        words += [name, address, str(port), host]
    return "bash -c " + shlex.quote(PROBE.read_text(encoding="utf-8")) + " probe.sh " + " ".join(
        shlex.quote(w) for w in words)


class ProbeAgent(BaseAgent):
    @staticmethod
    def name() -> str:
        return "braid-t006-probe"

    def version(self) -> str:
        return "1"

    async def _probe(self, environment: BaseEnvironment, phase: str) -> None:
        config = json.loads(Path(os.environ["BRAID_T006_CONFIG"]).read_text(encoding="utf-8"))
        result = await environment.exec(_probe_command(config, phase), timeout_sec=300)
        raw = result.stdout or ""
        # Harbor merges docker compose warnings into stdout; keep the probe's own lines for the
        # gate and the whole output beside them.
        lines = [line for line in raw.splitlines() if line.startswith('{"phase":')]
        logs = Path(self.logs_dir)
        (logs / f"probe-{phase}.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        (logs / f"probe-{phase}.raw").write_text(raw, encoding="utf-8")
        (logs / f"probe-{phase}.exit").write_text(str(result.return_code), encoding="utf-8")

    async def setup(self, environment: BaseEnvironment) -> None:
        await self._probe(environment, "install")

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        await self._probe(environment, "agent")
