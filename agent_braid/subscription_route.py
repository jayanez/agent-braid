# SPDX-License-Identifier: AGPL-3.0-only
"""Which environment variables and key sources mean that a Claude session is not on the subscription.

``harness_host_claude`` has the same two values. It is a laboratory module that the package leaves out
(``build_support.LABORATORY_MODULES``) and its bytes are pinned by SPEC-065, so it does not read them from here;
``tests/test_package_without_laboratory.py`` shows that they are equal.
"""
SUBSCRIPTION_KEY_SOURCES = frozenset({"none", "oauth"})
ENV_DENY = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
            "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
