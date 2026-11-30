# SPDX-License-Identifier: AGPL-3.0-only
"""The host registry (SPEC-087): every supported host named once.

Each host has a canonical identifier, the input aliases that normalize to it, the spelling each surface
stores for it and the capabilities it has. A capability is the set of hosts one existing feature serves,
as an ordered tuple: its order is the order the sites that observe order have today (plan, membership
table), and it belongs to one surface, whose stored spelling it uses. The registry describes; it is not
a qualification, an install observation or an authorization to run anything, and it reads no
environment, file, network, clock or credential.

    normalize("claude")                       -> "claude-code"
    hosts_with("harness-gated")               -> ("claude-code", "codex")
    spelling("claude-code", "viewer")         -> "claude"
    stored("viewer-hosts")                    -> ("claude", "codex")
    from_spelling("host-events", "claude")    -> "claude-code"
    stored_input("claude-code", "viewer-hosts") -> "claude"

Unknown hosts, surfaces and capabilities raise ``ValueError``; consumers keep their own refusal text.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable, Mapping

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
# Capability -> the surface whose stored spelling its sites write and read (plan, spelling table).
CAPABILITY_SURFACES = MappingProxyType({
    "plugin-assets": "plugin-assets",
    "tooling-measurement": "tooling",
    "host-events": "host-events",
    "lightning-run": "lightning",
    "lightning-tool-classes": "lightning",
    "harness-gated": "harness",
    "harness-inventory": "harness",
    "viewer-hosts": "viewer",
})


@dataclass(frozen=True, eq=False)
class Host:
    """One supported host: canonical identifier, input aliases, stored spelling by surface, capabilities."""

    id: str
    aliases: tuple[str, ...]
    spellings: Mapping[str, str]
    capabilities: frozenset[str]


def _host(identifier: str, aliases: tuple[str, ...] = (), spellings: Mapping[str, str] | None = None) -> Host:
    """A host record; every surface stores the canonical identifier except those named in ``spellings``."""
    overrides = dict(spellings or {})
    if set(overrides) - set(SURFACES):
        raise ValueError(f"unknown surface: {sorted(set(overrides) - set(SURFACES))!r}")
    stored = {surface: overrides.get(surface, identifier) for surface in SURFACES}
    capabilities = frozenset(name for name, members in CAPABILITIES.items() if identifier in members)
    return Host(identifier, aliases, MappingProxyType(stored), capabilities)


# Stored spelling (REQ-005): only Claude Code is stored differently, as "claude" on four surfaces.
HOSTS = (
    _host("codex"),
    _host("claude-code", ("claude",),
          {"plugin-assets": "claude", "harness": "claude", "viewer": "claude", "host-events": "claude"}),
    _host("opencode"),
)
_BY_ID = MappingProxyType({item.id: item for item in HOSTS})
_ALIASES = MappingProxyType({alias: item.id for item in HOSTS for alias in item.aliases})


def normalize(value: object) -> str | None:
    """The canonical identifier for a canonical identifier or an alias; ``None`` for anything else."""
    if not isinstance(value, str):
        return None
    return value if value in _BY_ID else _ALIASES.get(value)


def host(identifier: str) -> Host:
    """The record of a canonical identifier; an alias or anything else raises ``ValueError``."""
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


def stored(capability: str) -> tuple[str, ...]:
    """The stored spellings of the hosts having ``capability``, in its order, on its surface."""
    members = hosts_with(capability)
    return tuple(spelling(identifier, CAPABILITY_SURFACES[capability]) for identifier in members)


def from_spelling(surface: str, value: object) -> str | None:
    """The canonical identifier whose stored spelling on ``surface`` is ``value``; ``None`` when none is."""
    valid = _surface(surface)
    return next((item.id for item in HOSTS if item.spellings[valid] == value), None)


def stored_input(value: object, capability: str) -> str | None:
    """A host input for a site of ``capability``, as that capability's stored spelling, else ``None``.

    Both spellings of a member select it (REQ-004). A host outside the capability, an unknown value or a
    non-string gives ``None``, so the caller keeps its own refusal; an unknown capability raises.
    """
    members = hosts_with(capability)
    identifier = normalize(value)
    if identifier not in members:
        return None
    return spelling(identifier, CAPABILITY_SURFACES[capability])


def input_type(capability: str) -> Callable[[str], str]:
    """An argparse ``type`` for a ``--host`` option of a ``capability`` site; use it with ``choices``.

    Either spelling of a member becomes the capability's stored spelling. Any other value is returned
    unchanged, so the option's ``choices`` (the capability's ``stored`` spellings) refuse it with the
    same text and exit status as before (REQ-004, REQ-005). Without ``choices`` nothing is refused.
    """
    hosts_with(capability)  # refuse an unknown capability when the parser is built

    def to_stored(value: str) -> str:
        return stored_input(value, capability) or value

    return to_stored
