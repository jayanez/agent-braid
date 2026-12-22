# SPDX-License-Identifier: AGPL-3.0-only
"""Shared guard for the SPEC-080 T010 tests that run the vendored cell parser under node."""

from __future__ import annotations

import os
import shutil
import unittest

REQUIRE_NODE = os.environ.get("AGENT_BRAID_REQUIRE_NODE") == "1"


def node_missing() -> bool:
    return shutil.which("node") is None


def requires_node(target):
    """Skip without node, unless AGENT_BRAID_REQUIRE_NODE=1 (CI): then a missing node fails instead of skipping."""
    if REQUIRE_NODE:
        return target
    return unittest.skipIf(node_missing(), "node is not on PATH (the Codex cell parser runs under node)")(target)
