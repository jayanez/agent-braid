# SPDX-License-Identifier: AGPL-3.0-only
"""The host registry (SPEC-087): every supported host named once.

Each host has a canonical identifier, the input aliases that normalize to it, the spelling each surface
stores for it and the capabilities it has. A capability is the set of hosts one existing feature serves,
as an ordered tuple: its order is the order the sites that observe order have today (plan, membership
table). The registry describes; it is not a qualification, an install observation or an authorization
to run anything, and it reads no environment, file, network, clock or credential.

    normalize("claude")                       -> "claude-code"
    hosts_with("harness-gated")               -> ("claude-code", "codex")
    spelling("claude-code", "viewer")         -> "claude"
    stored("viewer-hosts", "viewer")          -> ("claude", "codex")
    from_spelling("host-events", "claude")    -> "claude-code"
    stored_input("claude-code", "viewer-hosts", "viewer") -> "claude"

Unknown hosts, surfaces and capabilities raise ``ValueError``; consumers keep their own refusal text.
How a host is added: ``docs/tooling/HOSTS.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

IDENTIFIERS = ("codex", "claude-code", "opencode")
SURFACES = ("plugin-assets", "harness", "viewer", "host-events", "lightning", "tooling")

# Capability -> members in the order the observing sites use today (REQ-006).
CAPABILITIES = MappingProxyType({
    "plugin-assets": ("codex", "claude-code", "opencode"),
    "tooling-measurement": ("codex", "claude-code"),
    "host-events": ("codex", "claude-code"),
    "lightning-run": ("claude-code", "opencode"),
    "lightning-tool-classes": ("claude-code", "codex", "opencode"),
    "harness-gated": ("claude-code", "codex"),
    "harness-inventory": ("claude-code", "codex", "opencode"),
    "viewer-hosts": ("claude-code", "codex"),
})


@dataclass(frozen=True)
class Host:
    """One supported host: canonical identifier, input aliases, stored spelling by surface, capabilities."""

    id: str
    aliases: tuple[str, ...]
    spellings: Mapping[str, str]
    capabilities: frozenset[str]


def _host(identifier: str, aliases: tuple[str, ...] = (), **spellings: str) -> Host:
    stored = {surface: spellings.get(surface.replace("-", "_"), identifier) for surface in SURFACES}
    capabilities = frozenset(name for name, members in CAPABILITIES.items() if identifier in members)
    return Host(identifier, aliases, MappingProxyType(stored), capabilities)


# Stored spelling (REQ-005): every surface stores the canonical identifier except where named here.
HOSTS = (
    _host("codex"),
    _host("claude-code", ("claude",), plugin_assets="claude", harness="claude", viewer="claude", host_events="claude"),
    _host("opencode"),
)
_BY_ID = MappingProxyType({host.id: host for host in HOSTS})
_ALIASES = MappingProxyType({alias: host.id for host in HOSTS for alias in host.aliases})


def normalize(value: object) -> str | None:
    """The canonical identifier for a canonical identifier or an alias; ``None`` for anything else."""
    if not isinstance(value, str):
        return None
    return value if value in _BY_ID else _ALIASES.get(value)


def host(identifier: str) -> Host:
    try:
        return _BY_ID[identifier]
    except (KeyError, TypeError):
        raise ValueError(f"unknown host: {identifier!r}") from None


def hosts_with(capability: str) -> tuple[str, ...]:
    """The canonical identifiers having ``capability``, in its fixed order."""
    try:
        return CAPABILITIES[capability]
    except (KeyError, TypeError):
        raise ValueError(f"unknown capability: {capability!r}") from None


def _surface(surface: str) -> str:
    if surface not in SURFACES:
        raise ValueError(f"unknown surface: {surface!r}")
    return surface


def spelling(identifier: str, surface: str) -> str:
    """The spelling ``surface`` stores for the canonical ``identifier``."""
    return host(identifier).spellings[_surface(surface)]


def stored(capability: str, surface: str) -> tuple[str, ...]:
    """The stored spellings of the hosts having ``capability``, in its order."""
    _surface(surface)
    return tuple(spelling(identifier, surface) for identifier in hosts_with(capability))


def from_spelling(surface: str, value: object) -> str | None:
    """The canonical identifier whose stored spelling on ``surface`` is ``value``; ``None`` when none is."""
    _surface(surface)
    return next((item.id for item in HOSTS if item.spellings[surface] == value), None)


def stored_input(value: object, capability: str, surface: str) -> str | None:
    """Normalize a host input for a surface that has ``capability``: its stored spelling, else ``None``.

    Both spellings of a host the capability includes select it (REQ-004); a host outside the capability,
    an unknown value or a non-string give ``None``, so the caller keeps its own refusal.
    """
    identifier = normalize(value)
    if identifier is None or identifier not in hosts_with(capability):
        return None
    return spelling(identifier, surface)
