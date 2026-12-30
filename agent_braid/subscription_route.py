# SPDX-License-Identifier: AGPL-3.0-only
"""Which environment variables and key sources mean that a Claude session is not on the subscription.

``lightning_runner`` and the laboratory module ``harness_host_claude`` read them from here. The package leaves the
second one out (``build_support.LABORATORY_MODULES``), so the values cannot be there. The environment hash of the
laboratory covers this file (``harness_containment_macos._COMPONENT_FILES``).
"""
SUBSCRIPTION_KEY_SOURCES = frozenset({"none", "oauth"})
ENV_DENY = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
            "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
            "AWS_BEARER_TOKEN_BEDROCK")
