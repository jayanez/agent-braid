# SPDX-License-Identifier: AGPL-3.0-only
"""Receipt-owned, previewed local host configuration. No host/model sessions."""
from __future__ import annotations

from dataclasses import dataclass
import datetime
import hashlib
from importlib import metadata
from importlib import resources
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import tomllib
from typing import Callable

from . import git_place, host_registry, jsonc

SCHEMA = "agent-braid-installation/v0.1"
MAX_CONFIG = 2 * 1024 * 1024
NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")


class InstallationRefused(ValueError):
    """An ambiguous target or ownership change prevents a local transaction."""

    def __init__(self, message: str, *, diagnostic: dict | None = None, code: str | None = None):
        super().__init__(message)
        self.diagnostic = diagnostic
        self.code = code  # stable refusal code; set only by the OpenCode profile


def _refusal(host: str, code: str, message: str, diagnostic: dict | None = None) -> InstallationRefused:
    """Codex and Claude keep their historical messages; OpenCode adds a stable code."""
    if host == "opencode":
        return InstallationRefused(f"{code}: {message}", diagnostic=diagnostic, code=code)
    return InstallationRefused(message, diagnostic=diagnostic)


def _require(value, message):
    if not value:
        raise InstallationRefused(message)


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _byte_identity(value: bytes | None) -> dict | None:
    if value is None:
        return None
    return {"sha256": _digest(value), "byteLength": len(value)}


def _refusal_diff(*, operation: str, scope: str, current: bytes | None,
                  proposed: bytes | None, expected_owned: bytes | str | None,
                  ownership: str) -> dict:
    """Describe one coalesced byte replacement without returning payload bytes."""
    expected = ({"sha256": _digest(expected_owned), "byteLength": len(expected_owned)}
                if isinstance(expected_owned, bytes) else
                {"sha256": expected_owned, "byteLength": None}
                if isinstance(expected_owned, str) else None)
    hunks = []
    if current != proposed:
        before = current or b""
        after = proposed or b""
        prefix = 0
        limit = min(len(before), len(after))
        while prefix < limit and before[prefix] == after[prefix]:
            prefix += 1
        suffix = 0
        suffix_limit = min(len(before) - prefix, len(after) - prefix)
        while suffix < suffix_limit and before[len(before) - suffix - 1] == after[len(after) - suffix - 1]:
            suffix += 1
        hunks.append({
            "currentByteRange": [prefix, len(before) - suffix],
            "proposedByteRange": [prefix, len(after) - suffix],
        })
    change = ("create" if current is None else "remove" if proposed is None else
              "replace" if current != proposed else "unchanged")
    return {
        "schema": "agent-braid-tooling-refusal/v1",
        "operation": operation,
        "scope": scope,
        "comparison": {
            "status": "compared",
            "direction": "current -> proposed",
            "change": change,
            "coalesced": True,
            "redacted": True,
            "rangeUnit": "zero-based byte offsets; end exclusive",
            "current": _byte_identity(current),
            "proposed": _byte_identity(proposed),
            "expectedOwned": expected,
            "ownership": ownership,
            "ownershipDifference": {
                "unowned": "current bytes have no matching receipt authority, even when equal to proposed bytes",
                "owned_but_modified": "current bytes differ from the receipt-owned identity",
                "concurrent_drift_after_preview": "current bytes changed after the selected preview",
            }.get(ownership),
            "contentChanged": current != proposed,
            "hunks": hunks,
        },
    }


def _unavailable_refusal_diff(*, operation: str, scope: str, reason: str,
                              expected_owned: bytes | str | None = None,
                              ownership: str = "unknown") -> dict:
    expected = ({"sha256": _digest(expected_owned), "byteLength": len(expected_owned)}
                if isinstance(expected_owned, bytes) else
                {"sha256": expected_owned, "byteLength": None}
                if isinstance(expected_owned, str) else None)
    return {
        "schema": "agent-braid-tooling-refusal/v1",
        "operation": operation,
        "scope": scope,
        "comparison": {
            "status": "unavailable",
            "reason": reason,
            "expectedOwned": expected,
            "ownership": ownership,
            "redacted": True,
            "content": "withheld",
        },
    }


def _canonical_toml_value(value):
    """Return a deterministic internal JSON shape for TOML values, including dates."""
    if isinstance(value, dict):
        return {key: _canonical_toml_value(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_canonical_toml_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return {"$tomlType": type(value).__name__, "iso": value.isoformat()}
    raise TypeError("unsupported TOML value")


def _toml_mapping_bytes(mapping: dict) -> bytes:
    value = _json(_canonical_toml_value(mapping))
    _require(len(value) <= MAX_CONFIG, "canonical TOML mapping exceeds the comparison bound")
    return value


def _selected_mapping_bytes(raw: bytes | None, host: str, name: str) -> bytes | None:
    if raw is None:
        return None
    return _PROFILES[host].selected(raw, name)


def _toml_selected(raw: bytes, name: str) -> bytes | None:
    parsed = _toml_parse(raw)
    servers = parsed.get("mcp_servers", {})
    mapping = servers.get(name) if isinstance(servers, dict) else None
    if mapping is None:
        return None
    if not isinstance(mapping, dict):
        raise ValueError("selected server mapping is not a table")
    return _toml_mapping_bytes(mapping)


def _toml_refusal_diff(*, raw: bytes, name: str, operation: str,
                       expected_owned: bytes | None, proposed: dict,
                       ownership: str) -> dict:
    """Compare only canonical selected-server mappings, never the full TOML file."""
    try:
        parsed = _toml_parse(raw)
        servers = parsed.get("mcp_servers", {})
        current_mapping = servers.get(name) if isinstance(servers, dict) else None
        if current_mapping is not None and not isinstance(current_mapping, dict):
            raise ValueError("selected server mapping is unavailable")
        current = _toml_mapping_bytes(current_mapping) if current_mapping is not None else None
        desired = _toml_mapping_bytes(proposed)
        expected = None
        if expected_owned is not None:
            old = _toml_parse(expected_owned).get("mcp_servers", {}).get(name)
            if not isinstance(old, dict):
                raise ValueError("owned server mapping is unavailable")
            expected = _toml_mapping_bytes(old)
    except (InstallationRefused, ValueError, TypeError, OverflowError, RecursionError, AttributeError):
        return _unavailable_refusal_diff(
            operation=operation,
            scope="codex_toml_server_mapping",
            reason="A selected TOML mapping could not be canonicalized safely; no private values or whole-file comparison are included.",
            ownership=ownership,
        )
    if expected is not None and current == expected:
        return {
            "schema": "agent-braid-tooling-refusal/v1",
            "operation": operation,
            "scope": "codex_toml_server_mapping",
            "comparison": {
                "status": "semantic_equal_raw_mismatch",
                "representation": "canonical selected-server mapping",
                "current": _byte_identity(current),
                "proposed": _byte_identity(desired),
                "expectedOwned": _byte_identity(expected),
                "semanticEqualToExpected": True,
                "semanticEqualToProposed": current == desired,
                "ownership": "owned_raw_bytes_changed",
                "redacted": True,
                "rawOwnedBlock": {
                    "status": "mismatch",
                    "byteRangeComparison": "unavailable",
                    "reason": "The owned TOML block's original raw span cannot be isolated safely after formatting or table-boundary drift; the full configuration was not compared.",
                },
            },
        }
    diagnostic = _refusal_diff(
        operation=operation,
        scope="codex_toml_server_mapping",
        current=current,
        proposed=desired,
        expected_owned=expected,
        ownership=ownership,
    )
    diagnostic["comparison"]["representation"] = "canonical selected-server mapping"
    diagnostic["comparison"]["rawOwnedBlock"] = {
        "status": "not-compared",
        "byteRangeComparison": "unavailable",
        "reason": "TOML formatting and table boundaries are not represented by this semantic mapping diff; the full configuration was not compared.",
    }
    return diagnostic


def _ask_new(changes) -> None:
    """Refuse to put a file where another user can exchange it or a directory on the way: the host starts what it names."""
    for change in changes:
        existing = next(parent for parent in change.path.parents if parent.exists())
        try:
            git_place.new_entry(existing / change.path.name)
        except git_place.Elsewhere as exc:
            raise InstallationRefused(f"installation destination is not accepted: {exc}: {exc.open.path}") from exc


def _json(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


ISOLATED = ("-E", "-P")


def _loads_from_start_directory(arguments: list[str]) -> bool:
    """Whether a configured server is one of an earlier version, which loads agent_braid from where it starts."""
    # Python takes several short options in one word, such as -IB, and -m, -W and -X also with their value: -Bmagent_braid.
    letters: set[str] = set()
    for place, word in enumerate(arguments):
        if word[:1] != "-" or word[1:2] == "-":
            continue
        flags, option, value = re.fullmatch(r"-([^mWX]*)([mWX]?)(.*)", word, re.DOTALL).groups()
        letters.update(flags)
        if option == "m":
            module = value or "".join(arguments[place + 1:place + 2])
            return module.partition(".")[0] == "agent_braid" and "I" not in letters and not {"E", "P"} <= letters
    return False


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate JSON member")
        result[key] = value
    return result


def _parse_json(raw: bytes):
    _require(len(raw) <= MAX_CONFIG, "configuration exceeds 2 MiB")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(
                              InstallationRefused("nonfinite JSON value")))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InstallationRefused("invalid UTF-8 JSON configuration") from exc


def _read(path: Path) -> bytes | None:
    _check_path(path)
    try:
        with path.open("rb") as stream:
            value = stream.read(MAX_CONFIG + 1)
    except FileNotFoundError:
        return None
    _require(len(value) <= MAX_CONFIG, "owned/configuration file exceeds 2 MiB")
    return value


def _check_path(path: Path) -> None:
    _require(path.is_absolute(), "destination must be absolute")
    for part in (path, *path.parents):
        _require(not part.is_symlink(), "symlink destinations are not owned")
    if path.exists():
        _require(path.is_file(), "destination is not a regular file")


def _canonical(path: Path) -> Path:
    # Reject symlink spellings rather than granting an alias a wider root. The absolute form of a relative path has no
    # links, so whether the way to the current directory went through one of another user is asked first.
    try:
        git_place.reached(path)
    except git_place.Elsewhere as exc:
        raise InstallationRefused(f"configured root is not accepted: {exc}") from exc
    except OSError:
        pass  # what follows says so
    absolute = path.expanduser().absolute()
    for part in (absolute, *absolute.parents):
        _require(not part.is_symlink(), "root must use its canonical path")
    _require(absolute.is_dir(), "configured root must be an existing directory")
    resolved = absolute.resolve(strict=True)
    _require(resolved == absolute, "root must use its canonical path")
    return resolved


@dataclass(frozen=True)
class Selection:
    host: str
    scope: str
    source_root: Path
    result_root: Path
    name: str = "agent-braid"
    home: Path | None = None
    codex_home: Path | None = None
    destination: Path | None = None
    receipt: Path | None = None
    executable: Path | None = None
    enable_runtime: bool = False
    grant_store: Path | None = None
    telemetry: str = "off"

    def __post_init__(self) -> None:
        # SPEC-087 REQ-004: either spelling selects the host; receipts keep the stored spelling (REQ-005).
        stored = host_registry.stored_input(self.host, "plugin-assets")
        if stored is not None:
            object.__setattr__(self, "host", stored)

    def paths(self) -> tuple[Path, Path, Path]:
        _require(self.telemetry in {"off", "local"}, "telemetry mode must be off or local")
        _require(self.host in _PROFILES, "unsupported host")
        _require(self.scope in {"user", "project"}, "unsupported scope")
        _require(NAME.fullmatch(self.name), "invalid server name")
        home = (self.home or Path.home()).expanduser().absolute()
        source = _canonical(self.source_root)
        results = _canonical(self.result_root)
        _require(not results.is_relative_to(source), "result root overlaps source")
        _require(not source.is_relative_to(results), "source overlaps result root")
        if self.enable_runtime:
            _require(self.grant_store is not None, "runtime requires explicit grant store")
        if self.grant_store is not None:
            grant = self.grant_store.expanduser().absolute()
            for part in (grant, *grant.parents):
                _require(not part.is_symlink(), "grant store must use its canonical path")
                if part.exists():
                    _require(part.is_dir(), "grant store path is not a directory")
            _require(grant.resolve(strict=False) == grant, "grant store must use its canonical path")
            if grant.exists():
                _require(grant.is_dir(), "grant store is not a directory")
            _require(not grant.is_relative_to(source), "grant store overlaps source")
            _require(not grant.is_relative_to(results) and not source.is_relative_to(grant)
                     and not results.is_relative_to(grant), "grant store overlaps configured roots")
        if self.destination is not None:
            base = self.destination.expanduser().absolute()
            config = base / _PROFILES[self.host].destination_config
            skills = base / "skills"
            receipt = base / "receipts" / f"{self.name}.json"
            if self.host == "opencode":
                _opencode_ambiguity(base)
        else:
            config, skills, receipt = _default_paths(self, home, source)
        receipt = self.receipt.expanduser().absolute() if self.receipt else receipt
        _require(receipt != config and not receipt.is_relative_to(skills), "receipt collides with an asset")
        return config, skills, receipt

    def server(self) -> dict:
        self.paths()
        executable = (self.executable or Path(sys.executable)).absolute()
        _require(executable.is_file() and os.access(executable, os.X_OK), "selected executable is unavailable")
        # The host starts it in the directory of the user's work, which can hold a directory agent_braid. Without -P
        # Python looks there first; without -E a relative or empty entry of PYTHONPATH also names that directory.
        args = [*ISOLATED, "-m", "agent_braid", "tooling", "serve", "--source-root", str(_canonical(self.source_root)),
                "--result-root", str(_canonical(self.result_root))]
        if self.telemetry == "local":
            args += ["--telemetry", "local"]
        if self.enable_runtime:
            args += ["--enable-runtime", "--grant-store", str(self.grant_store)]
        return {"command": str(executable), "args": args}


def _members(text: str, start: int = 0):
    """Validated JSON object member spans; preserve every untouched byte."""
    decoder = json.JSONDecoder()
    i = start
    while text[i].isspace():
        i += 1
    _require(text[i] == "{", "configuration member must be an object")
    opening = i
    i += 1
    members = []
    while True:
        while text[i].isspace():
            i += 1
        if text[i] == "}":
            return opening, i, members
        key_start = i
        key, key_end = decoder.raw_decode(text, i)
        i = key_end
        while text[i].isspace():
            i += 1
        _require(text[i] == ":", "invalid JSON member")
        i += 1
        while text[i].isspace():
            i += 1
        value_start = i
        _, value_end = decoder.raw_decode(text, i)
        members.append((key, key_start, value_start, value_end))
        i = value_end
        while text[i].isspace():
            i += 1
        if text[i] == ",":
            i += 1
        else:
            _require(text[i] == "}", "invalid JSON object")
            return opening, i, members


def _json_entry(raw: bytes, name: str) -> bytes | None:
    parsed = _parse_json(raw)
    _require(isinstance(parsed, dict), "host JSON configuration must be an object")
    text = raw.decode("utf-8")
    _, _, members = _members(text)
    servers = next((m for m in members if m[0] == "mcpServers"), None)
    if servers is None:
        return None
    _require(isinstance(parsed["mcpServers"], dict), "mcpServers must be an object")
    _, _, entries = _members(text, servers[2])
    member = next((m for m in entries if m[0] == name), None)
    return text[member[2]:member[3]].encode("utf-8") if member else None


def _json_edit(raw: bytes, name: str, entry: bytes | None) -> bytes:
    _parse_json(raw)
    text = raw.decode("utf-8")
    _, end, members = _members(text)
    servers = next((m for m in members if m[0] == "mcpServers"), None)
    if servers is None:
        _require(entry is not None, "cannot remove missing server")
        addition = json.dumps("mcpServers") + ": {" + json.dumps(name) + ": " + entry.decode() + "}"
        return (text[:end] + ("," if members else "") + addition + text[end:]).encode()
    # Validate object type before scanning; scalars never enter _members.
    _json_entry(raw, name)
    _, end, entries = _members(text, servers[2])
    member = next((m for m in entries if m[0] == name), None)
    if member is None:
        _require(entry is not None, "cannot remove missing server")
        addition = json.dumps(name) + ": " + entry.decode()
        return (text[:end] + ("," if entries else "") + addition + text[end:]).encode()
    if entry is not None:
        return (text[:member[2]] + entry.decode() + text[member[3]:]).encode()
    index = entries.index(member)
    begin, finish = member[1], member[3]
    if index + 1 < len(entries):
        # Remove the following separator, preserving the next member's whitespace.
        comma = text.index(",", finish, entries[index + 1][1])
        finish = comma + 1
    elif index > 0:
        begin = text.index(",", entries[index - 1][3], begin)
    return (text[:begin] + text[finish:]).encode()


def _toml_entry(name: str, server: dict) -> bytes:
    return (f"# agent-braid owned {name} begin\n[mcp_servers.{name}]\n"
            + "command = " + json.dumps(server["command"], ensure_ascii=False) + "\n"
            + "args = " + json.dumps(server["args"], ensure_ascii=False) + "\n"
            + f"# agent-braid owned {name} end\n").encode()


def _toml_parse(raw: bytes):
    try:
        return tomllib.loads(raw.decode("utf-8"))
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise InstallationRefused("invalid UTF-8 TOML configuration") from exc


def _config_entry(raw: bytes, host: str, name: str, owned: bytes | None = None, *, allow_modified=False):
    if host == "claude":
        return _json_entry(raw, name)
    parsed = _toml_parse(raw)
    servers = parsed.get("mcp_servers", {})
    _require(isinstance(servers, dict), "mcp_servers must be a table")
    if name not in servers:
        return None
    if allow_modified and (owned is None or raw.count(owned) != 1):
        return b""  # present, but never authorize deletion of modified bytes
    _require(owned is not None and raw.count(owned) == 1,
             "existing TOML server is unowned or modified")
    # Exact block alone is insufficient if another subtable extends this entry.
    block = _toml_parse(owned)["mcp_servers"][name]
    if allow_modified and servers[name] != block:
        return b""
    _require(servers[name] == block, "owned TOML server has additional shared keys")
    return owned


# --- OpenCode profile: JSONC configuration, servers under ``mcp`` ---------------

OPENCODE_SCOPE = "opencode_jsonc_server_entry"
def _is_native_plugin(spec: str) -> bool:
    """Conservative: the spelling stored by `opencode plugin add` was not observed here;
    a miss is not evidence that the native plugin is absent."""
    spec = spec.strip().lower()
    return (spec == "agent-braid" or spec.startswith("agent-braid@")
            or "jayanez/agent-braid" in spec
            or re.search(r"(^|[/:])plugins/agent-braid($|[/#?@])", spec) is not None)


def _invalid(message: str) -> InstallationRefused:
    return _refusal("opencode", "invalid_configuration", message)


def opencode_home(home: Path | None = None) -> Path:
    """``$XDG_CONFIG_HOME/opencode`` (relative or empty XDG values are ignored)."""
    value = os.environ.get("XDG_CONFIG_HOME", "")
    base = Path(value) if value and os.path.isabs(value) else (home or Path.home()).expanduser().absolute() / ".config"
    return base / "opencode"


def _opencode_ambiguity(directory: Path) -> None:
    plain, commented = directory / "opencode.json", directory / "opencode.jsonc"
    if plain.exists() and commented.exists():
        raise _refusal("opencode", "ambiguous_configuration",
                       f"both {plain} and {commented} exist; remove or merge one before installing")


def _default_paths(selection: "Selection", home: Path, source: Path) -> tuple[Path, Path, Path]:
    name = selection.name
    if selection.host == "codex":
        base = (selection.codex_home or Path(os.environ.get("CODEX_HOME", str(home / ".codex")))).expanduser().absolute()
        config = (base if selection.scope == "user" else source / ".codex") / "config.toml"
        skills = (home if selection.scope == "user" else source) / ".agents" / "skills"
        receipt = (base if selection.scope == "user" else source / ".codex") / "agent-braid-receipts" / f"{name}.json"
    elif selection.host == "opencode":
        if selection.scope == "user":
            directory = opencode_home(home)
            skills, receipt = directory / "skills", directory / "agent-braid-receipts" / f"{name}.json"
        else:
            directory = source
            skills = source / ".opencode" / "skills"
            receipt = source / ".opencode" / "agent-braid-receipts" / f"{name}.json"
        _opencode_ambiguity(directory)
        config = directory / ("opencode.jsonc" if (directory / "opencode.jsonc").exists() else "opencode.json")
    else:
        config = home / ".claude.json" if selection.scope == "user" else source / ".mcp.json"
        skills = (home if selection.scope == "user" else source) / ".claude" / "skills"
        receipt = (home if selection.scope == "user" else source) / ".claude" / "agent-braid-receipts" / f"{name}.json"
    return config, skills, receipt


def _oc_load(raw: bytes):
    """Return ``(text, cleaned, parsed)`` for a valid OpenCode configuration."""
    try:
        text = raw.decode("utf-8")
        parsed = jsonc.parse(text)
        cleaned = jsonc.clean(text)
    except (UnicodeError, jsonc.JsoncError) as exc:
        raise _invalid(f"not valid UTF-8 JSONC ({exc})") from exc
    if not isinstance(parsed, dict):
        raise _invalid("the configuration root must be an object")
    if "mcp" in parsed and not isinstance(parsed["mcp"], dict):
        raise _invalid("mcp must be an object")
    return text, cleaned, parsed


def _oc_members(cleaned, start=0):
    try:
        return jsonc.members(cleaned.text, start)
    except jsonc.JsoncError as exc:
        raise _invalid("configuration object could not be scanned") from exc


def _oc_locate(raw: bytes, name: str):
    text, cleaned, parsed = _oc_load(raw)
    _, end, members = _oc_members(cleaned)
    container = next((m for m in members if m[0] == "mcp"), None)
    if container is None:
        return text, cleaned, end, members, None, None, None
    _, container_end, entries = _oc_members(cleaned, container[2])
    return text, cleaned, end, members, container, entries, (container_end,
                                                              next((m for m in entries if m[0] == name), None))


def _oc_entry(raw: bytes, name: str, owned=None, allow_modified=False) -> bytes | None:
    text, _, _, _, _, _, found = _oc_locate(raw, name)
    member = found[1] if found else None
    return text[member[2]:member[3]].encode("utf-8") if member else None


def _oc_insertion(cleaned, members, end) -> tuple[int, str]:
    """Where and with which separator a new last member goes.

    Without a trailing comma the member goes before the closing brace; with one, it
    goes right after the last value so that the user's trailing comma stays in place.
    """
    if not members:
        return end, ""
    if any(members[-1][3] <= position < end for position in cleaned.trailing):
        return members[-1][3], ","
    return end, ","


def _oc_removal(cleaned, members, index, end) -> list[tuple[int, int]]:
    """Spans to delete: the member and exactly one adjoining separator comma."""
    _, key_start, _, finish = members[index]
    last = index + 1 == len(members)
    if not last:
        own = cleaned.text.index(",", finish, members[index + 1][1])
    else:
        own = next((p for p in cleaned.trailing if finish <= p < end), None)
    preceding = cleaned.text.index(",", members[index - 1][3], key_start) if index > 0 else None
    # A last member keeps its own trailing comma when a predecessor can lose its separator.
    comma = preceding if last and preceding is not None else own if own is not None else preceding
    return [(key_start, finish)] + ([(comma, comma + 1)] if comma is not None else [])


def _cut(text: str, spans) -> str:
    for begin, finish in sorted(spans, reverse=True):
        text = text[:begin] + text[finish:]
    return text


def _oc_edit(raw: bytes, name: str, entry: bytes | None, *, created_container: bool = False) -> tuple[bytes, bool]:
    """Write or remove only ``mcp.<name>``; return the bytes and whether ``mcp`` was created."""
    text, cleaned, end, members, container, entries, found = _oc_locate(raw, name)
    if container is None:
        _require(entry is not None, "cannot remove missing server")
        addition = json.dumps("mcp") + ": {" + json.dumps(name) + ": " + entry.decode() + "}"
        position, prefix = _oc_insertion(cleaned, members, end)
        return (text[:position] + prefix + addition + text[position:]).encode(), True
    container_end, member = found
    if member is None:
        _require(entry is not None, "cannot remove missing server")
        addition = json.dumps(name) + ": " + entry.decode()
        position, prefix = _oc_insertion(cleaned, entries, container_end)
        return (text[:position] + prefix + addition + text[position:]).encode(), False
    if entry is not None:
        return (text[:member[2]] + entry.decode() + text[member[3]:]).encode(), created_container
    spans = _oc_removal(cleaned, entries, entries.index(member), container_end)
    if created_container and len(entries) == 1:
        spans = _oc_removal(cleaned, members, members.index(container), end)
    return _cut(text, spans).encode(), created_container


def _oc_build(name: str, server: dict, old_entry) -> bytes:
    value = {"type": "local", "command": [server["command"], *server["args"]], "codemode": False}
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _oc_shadowed(raw: bytes | None, name: str) -> bool:
    """True when a plural ``mcp.servers.<name>`` exists: OpenCode 2.1.4 reads ``mcp.<name>`` and
    ``mcp.servers.<name>`` alike and keeps the plural entry for one name (SPEC-080 T007)."""
    servers = _oc_load(raw)[2].get("mcp", {}).get("servers") if raw is not None else None
    return isinstance(servers, dict) and name in servers


def _oc_insert(raw, name, new_entry, old_entry, entry, receipt):
    if name == "servers":
        raise _invalid("the server name 'servers' is OpenCode's mcp.servers container (SPEC-080 T007)")
    if _oc_shadowed(raw, name):
        raise _refusal("opencode", "unowned_collision",
                       f"mcp.servers.{name} exists; OpenCode keeps it over mcp.{name} (SPEC-080 T007)")
    created = bool(receipt.get("createdMcp")) if receipt and entry is not None else False
    after, created = _oc_edit(raw, name, new_entry, created_container=created)
    _oc_load(after)
    return after, new_entry, {"createdMcp": created}


def _oc_remove(raw, name, old_entry, receipt):
    return _oc_edit(raw, name, None, created_container=bool(receipt.get("createdMcp")))[0]


def _oc_mapping(raw: bytes, name: str):
    return _oc_load(raw)[2].get("mcp", {}).get(name)


def native_plugin_configured(raw: bytes | None) -> bool:
    """True when the ``plugin`` array of an OpenCode configuration names the native plugin."""
    if raw is None:
        return False
    parsed = _oc_load(raw)[2]
    specs = []
    for key in ("plugin", "plugins"):  # `opencode plugin add` writes "plugins" (T002, 2.1.4); "plugin" is accepted
        values = parsed.get(key, [])
        if isinstance(values, list):
            specs += [item[0] if isinstance(item, list) and item else item for item in values]
    return any(isinstance(spec, str) and _is_native_plugin(spec) for spec in specs)


def _native_plugin_warning(name: str) -> dict:
    return {"code": "native_plugin_shadowed", "serverName": name, "domain":
            "plugin entry in the selected OpenCode configuration; the entry spelling is matched conservatively",
            "message": f"The Agent Braid native OpenCode plugin is configured; mcp.{name} shadows its server."}


# --- per-host table ---------------------------------------------------------------

def _json_diff(*, operation, raw, name, entry, new_entry, server, expected, ownership, scope):
    return _refusal_diff(operation=operation, scope=scope, current=entry, proposed=new_entry,
                         expected_owned=expected, ownership=ownership)


def _toml_diff(*, operation, raw, name, entry, new_entry, server, expected, ownership, scope):
    return _toml_refusal_diff(raw=raw, name=name, operation=operation, expected_owned=expected,
                              proposed=server, ownership=ownership)


def _toml_entry_failure(exc, raw, name, operation, old_entry, selection):
    if operation != "uninstall" and any(
            marker in str(exc) for marker in ("existing TOML server is unowned or modified",
                                              "owned TOML server has additional shared keys")):
        return _toml_refusal_diff(raw=raw, name=name, operation=operation, expected_owned=old_entry,
                                  proposed=selection.server(),
                                  ownership="unowned" if old_entry is None else "owned_but_modified")
    return None


def _toml_build(name, server, old_entry):
    entry = _toml_entry(name, server)
    return b"\n" + entry if old_entry is not None and old_entry.startswith(b"\n") else entry


def _toml_insert(raw, name, new_entry, old_entry, entry, receipt):
    if entry is not None:
        after = raw.replace(old_entry, new_entry, 1)
    else:
        separator = b"" if not raw or raw.endswith(b"\n") else b"\n"
        new_entry = separator + new_entry  # receipt owns inserted separator too
        after = raw + new_entry
    _toml_parse(after)
    return after, new_entry, {}


def _claude_insert(raw, name, new_entry, old_entry, entry, receipt):
    after = _json_edit(raw, name, new_entry)
    _parse_json(after)
    return after, new_entry, {}


@dataclass(frozen=True)
class _Profile:
    destination_config: str   # file name below ``--destination``
    scope: str                # refusal diagnostic scope label
    cli: str                  # executable looked up on PATH by ``doctor``
    empty: bytes              # configuration used when the file does not exist
    arguments: str            # key holding the serve arguments in a configured entry
    entry: Callable           # (raw, name, owned, allow_modified) -> current entry bytes or None
    selected: Callable        # (raw, name) -> comparable entry bytes or None
    parse: Callable           # (raw) -> validates the configuration
    mapping: Callable         # (raw, name) -> configured entry value or None
    build: Callable           # (name, server, old_entry) -> new entry bytes
    insert: Callable          # (raw, name, new_entry, old_entry, entry, receipt) -> (after, entry, receipt extras)
    remove: Callable          # (raw, name, old_entry, receipt) -> after
    diff: Callable            # keyword-only collision diagnostic builder
    entry_failure: Callable = lambda *_: None  # diagnostic for a failed ownership read


_PROFILES = {
    "codex": _Profile("config.toml", "codex_toml_server_mapping", "codex", b"", "args",
                      lambda raw, name, owned, allow_modified: _config_entry(raw, "codex", name, owned, allow_modified=allow_modified),
                      _toml_selected, _toml_parse,
                      lambda raw, name: _toml_parse(raw).get("mcp_servers", {}).get(name),
                      _toml_build, _toml_insert, lambda raw, name, old, receipt: raw.replace(old, b"", 1),
                      _toml_diff, _toml_entry_failure),
    "claude": _Profile("config.json", "claude_json_server_entry", "claude", b"{}\n", "args",
                       lambda raw, name, owned, allow_modified: _json_entry(raw, name),
                       _json_entry, _parse_json,
                       lambda raw, name: _parse_json(raw).get("mcpServers", {}).get(name),
                       lambda name, server, old: _json(server).rstrip(b"\n"), _claude_insert,
                       lambda raw, name, old, receipt: _json_edit(raw, name, None), _json_diff),
    "opencode": _Profile("opencode.json", OPENCODE_SCOPE, "opencode", b"{}\n", "command",
                         _oc_entry, _oc_entry, _oc_load, _oc_mapping,
                         _oc_build, _oc_insert, _oc_remove, _json_diff),
}


@dataclass(frozen=True)
class Change:
    path: Path
    before: bytes | None
    after: bytes | None

    def describe(self):
        return {"path": str(self.path), "beforeSha256": _digest(self.before) if self.before is not None else None,
                "afterSha256": _digest(self.after) if self.after is not None else None,
                "effect": "remove" if self.after is None else "create" if self.before is None else "replace"}


@dataclass
class Transaction:
    changes: list[Change]
    summary: dict

    def preview(self):
        result = dict(self.summary)
        result["changes"] = [change.describe() for change in self.changes]
        result["previewDigest"] = _digest(_json(result))
        return result


def _load_receipt(path: Path, selection: Selection, config: Path, skills: Path):
    raw = _read(path)
    if raw is None:
        return None
    value = _parse_json(raw)
    _require(isinstance(value, dict) and value.get("schema") == SCHEMA, "unknown installation receipt")
    _require((value.get("host"), value.get("scope"), value.get("serverName"), value.get("configPath"), value.get("skillsPath"))
             == (selection.host, selection.scope, selection.name, str(config), str(skills)), "receipt selection mismatch")
    _require(isinstance(value.get("files"), dict), "invalid receipt inventory")
    for relative, digest in value["files"].items():
        _require(re.fullmatch(r"agent-braid-(analyze|plan|execute|recover|evidence)/SKILL.md", relative), "receipt inventory escapes owned skill")
        _require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest), "invalid receipt digest")
    _require(isinstance(value.get("entry"), str), "invalid receipt server entry")
    directories = value.get("skillDirectories", [])
    _require(isinstance(directories, list) and len(directories) == len(set(directories))
             and all(isinstance(name, str) and re.fullmatch(r"agent-braid-(analyze|plan|execute|recover|evidence)", name)
                     for name in directories), "invalid receipt directory inventory")
    backups = value.get("backups", [])
    _require(isinstance(backups, list), "invalid receipt backup inventory")
    allowed_targets = {config, *(skills / name / "SKILL.md" for name in directories)}
    for record in backups:
        _require(isinstance(record, dict) and set(record) == {"path", "sha256"}
                 and isinstance(record["path"], str) and isinstance(record["sha256"], str)
                 and re.fullmatch(r"[a-f0-9]{64}", record["sha256"]), "invalid receipt backup record")
        allowed_names = {str(target.parent / f".{target.name}.braid-backup-{record['sha256']}") for target in allowed_targets}
        _require(record["path"] in allowed_names, "receipt backup is outside generated owned inventory")
    return value


def _planned_backups(changes, previous):
    records = list(previous)
    for change in changes:
        if change.before is not None:
            record = {"path": str(change.path.parent / f".{change.path.name}.braid-backup-{_digest(change.before)}"),
                      "sha256": _digest(change.before)}
            if record not in records:
                records.append(record)
    return records


def _unowned_skill_contents(directory: Path, receipt):
    backups = {record.get("path"): record.get("sha256") for record in receipt.get("backups", [])
               if isinstance(record, dict)} if receipt else {}
    foreign = []
    for item in directory.iterdir():
        if item.name == "SKILL.md":
            continue
        expected = backups.get(str(item))
        if expected is not None and item.is_file() and not item.is_symlink():
            raw = _read(item)
            if raw is not None and _digest(raw) == expected:
                continue
        foreign.append(item.name)
    return foreign


def plan(selection: Selection, *, operation: str = "install", source_checkout: bool = False) -> Transaction:
    """Prepare a local transaction; this function never writes or starts a host."""
    _require(operation in {"configure", "install", "update", "uninstall"}, "unknown lifecycle operation")
    config, skills, receipt_path = selection.paths()
    receipt = _load_receipt(receipt_path, selection, config, skills)
    config_before = _read(config)
    profile = _PROFILES[selection.host]
    raw = config_before if config_before is not None else profile.empty
    old_entry = receipt["entry"].encode() if receipt else None
    try:
        entry = profile.entry(raw, selection.name, old_entry, allow_modified=operation == "uninstall")
    except InstallationRefused as exc:
        diagnostic = profile.entry_failure(exc, raw, selection.name, operation, old_entry, selection)
        if diagnostic is not None:
            raise InstallationRefused(str(exc), diagnostic=diagnostic) from exc
        raise
    changes = []
    residuals = []
    if operation == "uninstall":
        if receipt is None:
            return Transaction([], {"operation": operation, "status": "unowned", "host": selection.host,
                                    "scope": selection.scope, "residuals": ["no receipt; no files removed"]})
        if entry == old_entry:
            after = profile.remove(raw, selection.name, old_entry, receipt)
            # Retain surrounding bytes including empty shared containers.
            if config_before != after:
                changes.append(Change(config, config_before, after))
        elif entry is not None:
            residuals.append("modified server entry retained")
        retained = {}
        for name in receipt.get("skillDirectories", []):
            directory = skills / name
            _require(not directory.is_symlink(), "owned skill directory is unsafe")
            if directory.exists():
                _require(directory.is_dir(), "owned skill directory is unsafe")
                if _unowned_skill_contents(directory, receipt):
                    residuals.append(f"unowned skill contents retained: {name}")
        for relative, digest in receipt["files"].items():
            target = skills / relative
            before = _read(target)
            if before is None:
                continue
            if _digest(before) == digest:
                changes.append(Change(target, before, None))
            else:
                retained[relative] = digest
                residuals.append(f"modified skill retained: {relative}")
        # Keep ownership of residuals so a second uninstall never adopts user edits.
        receipt_after = dict(receipt, files=retained, state="residual" if residuals else "uninstalled", residuals=residuals,
                             backups=_planned_backups(changes, receipt.get("backups", [])))
        before = _read(receipt_path)
        after = _json(receipt_after)
        if before != after:
            changes.append(Change(receipt_path, before, after))
        return Transaction(changes, {"operation": operation, "status": "preview", "host": selection.host,
                                    "scope": selection.scope, "configPath": str(config), "receipt": str(receipt_path),
                                    "residuals": residuals})

    server = selection.server()
    new_entry = profile.build(selection.name, server, old_entry)
    if entry is not None and receipt is None:
        raise _refusal(selection.host, "unowned_collision", "server name collision; no owned receipt",
                       profile.diff(operation=operation, raw=raw, name=selection.name, entry=entry,
                                    new_entry=new_entry, server=server, expected=None,
                                    ownership="unowned", scope=profile.scope))
    if receipt is not None and entry != old_entry and not (entry is None and receipt.get("state") == "uninstalled"):
        raise _refusal(selection.host, "changed_digest", "owned server changed; refusing overwrite",
                       profile.diff(operation=operation, raw=raw, name=selection.name, entry=entry,
                                    new_entry=new_entry, server=server, expected=old_entry,
                                    ownership="owned_but_modified", scope=profile.scope))
    _require(operation != "update" or receipt is not None, "update requires an owned receipt")
    _require(operation != "update" or receipt.get("state") == "installed", "update requires an active installation")
    config_after, new_entry, receipt_extras = profile.insert(raw, selection.name, new_entry, old_entry, entry, receipt)
    if config_before != config_after:
        changes.append(Change(config, config_before, config_after))
    inventory = dict(receipt["files"]) if receipt else {}
    bundle_hash = receipt.get("bundleSha256") if receipt else None
    bundle_version = receipt.get("bundleVersion") if receipt else None
    if operation != "configure":
        from .tooling_assets import load_skill_bundle
        bundle = load_skill_bundle(source_checkout=source_checkout)
        bundle_hash, bundle_version = bundle.sha256, bundle.version
        for asset in bundle.skills:
            relative = f"{asset.name}/SKILL.md"
            target = skills / relative
            if target.parent.exists():
                _require(not target.parent.is_symlink() and target.parent.is_dir(), "skill directory is unsafe")
                if _unowned_skill_contents(target.parent, receipt):
                    raise _refusal(
                        selection.host, "unowned_collision",
                        f"shared skill contents require manual review: {asset.name}",
                        _unavailable_refusal_diff(
                            operation=operation,
                            scope="skill_directory",
                            reason="The directory contains unowned sibling files; those private filenames and contents are withheld, and no single-file comparison can explain directory ownership.",
                            expected_owned=inventory.get(relative),
                            ownership="shared_directory_contents",
                        ),
                    )
            before = _read(target)
            owned = inventory.get(relative)
            after = asset.content.encode("utf-8")
            if before is not None and (owned is None or _digest(before) != owned):
                raise _refusal(
                    selection.host, "unowned_collision" if owned is None else "changed_digest",
                    f"skill collision or user edit: {relative}",
                    _refusal_diff(
                        operation=operation,
                        scope="skill_asset",
                        current=before,
                        proposed=after,
                        expected_owned=owned,
                        ownership="unowned" if owned is None else "owned_but_modified",
                    ),
                )
            if before != after:
                changes.append(Change(target, before, after))
            inventory[relative] = _digest(after)
    receipt_after = {"schema": SCHEMA, "host": selection.host, "hostBuild": "pending observation",
                     "scope": selection.scope, "serverName": selection.name,
                     "configPath": str(config), "skillsPath": str(skills), "entry": new_entry.decode(),
                     "bundleVersion": bundle_version, "bundleSha256": bundle_hash, "files": inventory,
                     "skillDirectories": sorted({relative.split("/")[0] for relative in inventory}),
                     "executable": server["command"], "args": server["args"],
                     "sourceRoot": str(selection.source_root), "resultRoot": str(selection.result_root),
                     "telemetry": {"mode": selection.telemetry, "retentionDays": 30, "automaticUpload": False},
                     "runtimeEnabled": selection.enable_runtime, "state": "installed", "residuals": [],
                     **receipt_extras}
    receipt_before = _read(receipt_path)
    backups = _planned_backups(changes, receipt.get("backups", []) if receipt else [])
    receipt_after["backups"] = backups
    receipt_after["configurationAfterSha256"] = _digest(config_after)
    receipt_after["configurationBeforeSha256"] = (receipt.get("configurationBeforeSha256") if receipt and config_before == config_after
                                                  else _digest(config_before) if config_before is not None else None)
    encoded = _json(receipt_after)
    if receipt_before != encoded:
        changes.append(Change(receipt_path, receipt_before, encoded))
    _require(len({c.path for c in changes}) == len(changes), "transaction destination collision")
    _ask_new(changes)
    summary = {"operation": operation, "status": "preview", "host": selection.host,
               "scope": selection.scope, "serverName": selection.name,
               "server": server, "configPath": str(config), "skillsPath": str(skills),
               "receipt": str(receipt_path), "runtimeEnabled": selection.enable_runtime,
               "telemetry": {"mode": selection.telemetry, "retentionDays": 30, "automaticUpload": False, "purgeOnUninstall": False},
               "bundleVersion": bundle_version, "bundleSha256": bundle_hash,
               "enabledTools": ["analyze-work", "analyze", "prepare"] +
               (["status", "verify", "execute", "recover"] if selection.enable_runtime else []),
               "residuals": residuals}
    if selection.host == "opencode" and native_plugin_configured(config_after):
        summary["warnings"] = [_native_plugin_warning(selection.name)]
    return Transaction(changes, summary)


def _atomic(path: Path, value: bytes | None):
    if value is None:
        path.unlink()
        _sync_directory(path.parent)
        return
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.braid-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        _sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _sync_directory(path: Path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _concurrent_refusal(transaction: Transaction, change: Change, current: bytes | None,
                        message: str) -> InstallationRefused:
    summary = transaction.summary
    operation = str(summary.get("operation", "apply"))
    try:
        relative = change.path.relative_to(Path(summary["skillsPath"]))
    except (KeyError, ValueError):
        relative = None
    if (relative is not None and len(relative.parts) == 2
            and re.fullmatch(r"agent-braid-(analyze|plan|execute|recover|evidence)", relative.parts[0])
            and relative.parts[1] == "SKILL.md"):
        diagnostic = _refusal_diff(
            operation=operation,
            scope="skill_asset",
            current=current,
            proposed=change.after,
            expected_owned=change.before,
            ownership="concurrent_drift_after_preview",
        )
    elif str(change.path) == summary.get("configPath"):
        host = summary.get("host")
        name = summary.get("serverName")
        try:
            current_entry = _selected_mapping_bytes(current, host, name)
            expected_entry = _selected_mapping_bytes(change.before, host, name)
            proposed_entry = _selected_mapping_bytes(change.after, host, name)
            diagnostic = _refusal_diff(
                operation=operation,
                scope=_PROFILES[host].scope,
                current=current_entry,
                proposed=proposed_entry,
                expected_owned=expected_entry,
                ownership="concurrent_drift_after_preview",
            )
            if host == "codex":
                diagnostic["comparison"]["representation"] = "canonical selected-server mapping"
                diagnostic["comparison"]["rawOwnedBlock"] = {
                    "status": "not-compared",
                    "byteRangeComparison": "unavailable",
                    "reason": "Concurrent configuration drift is shown only for the canonical selected-server mapping; the full TOML file and raw block ranges were not compared.",
                }
            diagnostic["comparison"]["concurrentScopeNote"] = (
                "The selected server entry is shown; the file-level concurrent change may also be outside this entry."
            )
        except (InstallationRefused, ValueError, TypeError, OverflowError, RecursionError, AttributeError):
            diagnostic = _unavailable_refusal_diff(
                operation=operation,
                scope=_PROFILES[host].scope,
                reason="The selected server entry could not be isolated after concurrent configuration drift; the full configuration was not compared.",
                ownership="concurrent_drift_after_preview",
            )
    else:
        diagnostic = None
    return _refusal(summary.get("host"), "changed_digest", message, diagnostic)


def apply(transaction: Transaction, *, preview_digest: str,
          fault: Callable[[int, Path], None] | None = None) -> dict:
    """Apply exactly the reviewed preview with rollback and persistent backups."""
    preview = transaction.preview()
    _require(preview_digest == preview["previewDigest"], "selected preview digest does not match")
    for change in transaction.changes:
        current = _read(change.path)
        if current != change.before:
            raise _concurrent_refusal(transaction, change, current,
                                      "concurrent destination edit; refusing transaction")
    if not transaction.changes:
        return dict(preview, status="unchanged", backups=[])
    # One lock per receipt/config scope; never start hosts, dependency installers or grants.
    lock_root = Path(transaction.summary["configPath"]).parent
    created_dirs = []
    for change in transaction.changes:
        pending = []
        parent = change.path.parent
        while not parent.exists():
            pending.append(parent)
            parent = parent.parent
        for directory in reversed(pending):
            _require(not directory.is_symlink(), "symlink destination parent")
            directory.mkdir(mode=0o700)
            created_dirs.append(directory)
        _check_path(change.path)
    lock = lock_root / ".agent-braid-install.lock"
    try:
        descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError as exc:
        raise InstallationRefused("another transaction holds the scope lock") from exc
    backups = []
    applied = []
    try:
        os.close(descriptor)
        for index, change in enumerate(transaction.changes):
            current = _read(change.path)
            if current != change.before:
                raise _concurrent_refusal(transaction, change, current,
                                          "destination changed after preview")
            if change.before is not None:
                backup = change.path.parent / f".{change.path.name}.braid-backup-{_digest(change.before)}"
                existing = _read(backup)
                _require(existing is None or existing == change.before, "backup collision")
                if existing is None:
                    descriptor = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    with os.fdopen(descriptor, "wb") as stream:
                        stream.write(change.before)
                        stream.flush()
                        os.fsync(stream.fileno())
                backups.append({"path": str(backup), "sha256": _digest(change.before)})
            if fault:
                fault(index, change.path)
            current = _read(change.path)
            if current != change.before:
                raise _concurrent_refusal(transaction, change, current,
                                          "destination changed at replacement")
            applied.append(change)
            _atomic(change.path, change.after)
    except BaseException:
        # A third party edit is never overwritten by rollback.
        rollback_errors = []
        for change in reversed(applied):
            try:
                current = _read(change.path)
                if current == change.before:
                    continue  # failing write had no effect
                _require(current == change.after, "rollback destination changed")
                _atomic(change.path, change.before)
            except (InstallationRefused, OSError) as exc:
                rollback_errors.append(type(exc).__name__)
        if rollback_errors:
            raise InstallationRefused("transaction interrupted; rollback has residual changes; inspect backups")
        raise
    finally:
        lock.unlink(missing_ok=True)
        for directory in reversed(created_dirs):
            try:
                directory.rmdir()
            except OSError:
                pass  # only remove empty directories created by this transaction
    return dict(preview, status="applied", backups=backups)


def doctor(selection: Selection, *, source_checkout: bool = False) -> dict:
    """Separate static readiness from actual host discovery/authentication."""
    checks = {}
    executable = (selection.executable or Path(sys.executable)).absolute()
    checks["executable"] = {"status": "ok" if executable.is_file() and os.access(executable, os.X_OK) else "unavailable",
                            "path": str(executable)}
    checks["python"] = {"status": "ok" if sys.version_info >= (3, 12) else "unavailable", "version": sys.version.split()[0],
                         "domain": "doctor interpreter; selected executable not launched"}
    for distribution in ("agent-braid", "mcp"):
        try:
            version = metadata.version(distribution)
            checks[distribution] = {"status": "ok" if distribution != "mcp" or version == "2.3.0" else "incompatible", "version": version}
        except metadata.PackageNotFoundError:
            checks[distribution] = {"status": "unavailable", "version": None}
    try:
        from .tooling_assets import load_skill_bundle
        bundle = load_skill_bundle(source_checkout=source_checkout)
        asset_record = asset_provenance(source_checkout=source_checkout)
        checks["assets"] = {"status": "ok", "bundleSha256": bundle.sha256, "version": bundle.version,
                            "hostMetadataSha256": asset_record["hostMetadataSha256"],
                            "licenseFiles": asset_record["licenseFiles"]}
    except (ValueError, OSError) as exc:
        checks["assets"] = {"status": "unavailable", "reason": type(exc).__name__}
    try:
        config, _, receipt = selection.paths()
        existing = _read(config)
        if existing is not None:
            _PROFILES[selection.host].parse(existing)
        readable = os.access(selection.source_root, os.R_OK)
        writable = os.access(selection.result_root, os.W_OK)
        checks["roots"] = {"status": "ok" if readable and writable else "unavailable",
                           "sourceReadable": readable, "resultWritable": writable}
        checks["configuration"] = {"status": "pending" if existing is None else "present", "scope": selection.scope,
                                   "path": str(config), "receiptPresent": _read(receipt) is not None}
    except (InstallationRefused, OSError) as exc:
        checks["roots"] = {"status": "refused"}
        checks["configuration"] = {"status": "unknown"}
        if getattr(exc, "code", None):
            checks["configuration"]["code"] = exc.code
    host_executable = shutil.which(_PROFILES[selection.host].cli)
    checks["host"] = {"status": "present" if host_executable else "unavailable", "executable": host_executable,
                      "version": None, "domain": "PATH resolution only; build observation pending"}
    checks["protocol"] = {"status": "pending", "domain": "stdio discovery requires a separate local probe receipt"}
    checks["schemas"] = {"status": "pending", "domain": "negotiated SDK discovery receipt required"}
    checks["analysis"] = {"status": "pending", "domain": "positive and negative fixture calls required"}
    checks["runtime"] = {"status": "enabled" if selection.enable_runtime else "disabled", "authority": "existing operator grant required"}
    configured_mode = "unknown"
    try:
        raw = _read(selection.paths()[0])
        if raw is None:
            configured_mode = "not-configured"
        else:
            mapping = _PROFILES[selection.host].mapping(raw, selection.name)
            argument_key = _PROFILES[selection.host].arguments
            if mapping is None:
                configured_mode = "not-configured"
            elif (isinstance(mapping, dict) and isinstance(mapping.get(argument_key), list)
                  and all(isinstance(value, str) for value in mapping[argument_key])):
                arguments = mapping[argument_key]
                if _loads_from_start_directory(arguments):
                    step = (f"agent-braid tooling update --host {selection.host}, with the options of the installation"
                            if checks["configuration"].get("receiptPresent") else
                            "put -E -P before -m in the entry, which this tool did not write")
                    checks["configuration"].update(
                        status="outdated", code="loads_code_of_start_directory",
                        nextStep=f"{step}: the server can load code of the repository that you open")
                modes = []
                for index, value in enumerate(arguments):
                    if value == "--telemetry":
                        modes.append(arguments[index + 1] if index + 1 < len(arguments) else None)
                    elif isinstance(value, str) and value.startswith("--telemetry="):
                        modes.append(value.split("=", 1)[1])
                if not modes:
                    configured_mode = "off"
                elif len(modes) == 1 and modes[0] in {"off", "local"}:
                    configured_mode = modes[0]
    except (InstallationRefused, OSError, ValueError, TypeError, AttributeError):
        pass
    checks["telemetry"] = {"requestedMode": selection.telemetry, "configuredMode": configured_mode,
                           "retentionDays": 30, "automaticUpload": False,
                           "domain": "static server arguments only; no metrics read or created; uninstall retains metrics"}
    if selection.host == "opencode":
        checks.update(_opencode_doctor(selection))
    checks["authentication"] = {"status": "pending", "domain": "actual selected host observation required"}
    checks["hostApproval"] = {"status": "pending", "domain": "interactive selected host approval not observed"}
    return {"schema": "agent-braid-doctor/v0.1", "checks": checks,
            "paidSessionStarted": False, "runtimeDispatched": False, "grantIssued": False}


def _opencode_doctor(selection: Selection) -> dict:
    """OpenCode-only checks: owned entry, owned skills and the native-plugin shadow warning."""
    result = {"ownedEntry": {"status": "unknown"}, "ownedSkills": {"status": "unknown"},
              "nativePlugin": {"status": "unknown"}}
    try:
        config, skills, receipt_path = selection.paths()
        raw = _read(config)
        receipt = _load_receipt(receipt_path, selection, config, skills)
        if receipt is None:
            result["ownedEntry"] = result["ownedSkills"] = {"status": "not-installed"}
        else:
            current = _oc_entry(raw, selection.name) if raw is not None else None
            result["ownedEntry"] = {"status": "ok" if current == receipt["entry"].encode() else
                                    "missing" if current is None else "modified"}
            if result["ownedEntry"]["status"] == "ok" and _oc_shadowed(raw, selection.name):
                result["ownedEntry"] = {"status": "shadowed", "code": "unowned_collision"}
            states = {}
            for relative, digest in receipt["files"].items():
                data = _read(skills / relative)
                states[relative] = "missing" if data is None else "ok" if _digest(data) == digest else "modified"
            result["ownedSkills"] = {"status": "ok" if states and set(states.values()) == {"ok"} else
                                     "missing" if not states or "missing" in states.values() else "modified",
                                     "files": states}
        shadowed = native_plugin_configured(raw)
        result["nativePlugin"] = ({"status": "shadowed", "code": "native_plugin_shadowed",
                                   "message": _native_plugin_warning(selection.name)["message"]} if shadowed else
                                  {"status": "not-detected", "domain": "conservative match on documented plugin entries"})
    except (InstallationRefused, OSError) as exc:
        for key in result:
            result[key] = {"status": "unknown", **({"code": exc.code} if getattr(exc, "code", None) else {})}
    return result


def asset_provenance(*, source_checkout=False) -> dict:
    """Hash versioned installed assets and actual license texts without a host call."""
    from .tooling_assets import load_skill_bundle
    bundle = load_skill_bundle(source_checkout=source_checkout)
    if source_checkout:
        root = Path(__file__).resolve().parents[1]
        base = root / "integrations" / "agent-braid"
        licenses = root / "LICENSES"
    else:
        base = resources.files("agent_braid").joinpath("tooling_assets")
        licenses = base.joinpath("licenses")
    raw = base.joinpath("hosts.json").read_bytes()
    value = _parse_json(raw)
    _require(isinstance(value, dict) and value.get("schema") == "agent-braid-host-assets/v0.1"
             and value.get("hosts") == list(host_registry.stored("plugin-assets")) and value.get("scopes") == ["user", "project"]
             and value.get("transport") == "stdio" and value.get("sdk") == {"distribution": "mcp", "version": "2.3.0"},
             "host asset metadata is incompatible")
    license_records = {}
    for name in ("AGPL-3.0-only.txt", "CC-BY-SA-4.0.txt"):
        contents = licenses.joinpath(name).read_bytes()
        _require(0 < len(contents) <= MAX_CONFIG, "license text is absent or oversized")
        license_records[name] = {"sha256": _digest(contents), "sizeBytes": len(contents)}
    return dict(bundle.inventory(), hostMetadata=value, hostMetadataSha256=_digest(raw), licenseFiles=license_records)


def environment_inventory() -> dict:
    """Record the complete observed environment, including SDK transitives.

    This is an observation of installed distributions, not a lockfile or an
    assertion that unobserved platforms or different executables match it.
    """
    distributions = []
    for distribution in metadata.distributions():
        value = distribution.metadata
        distributions.append({"name": value.get("Name"), "version": distribution.version,
                              "requires": list(distribution.requires or []),
                              "licenseExpression": value.get("License-Expression"),
                              "licenseMetadata": value.get("License"),
                              "licenseClassifiers": [item for item in value.get_all("Classifier", []) if item.startswith("License ::")],
                              "licenseStatus": "declared" if value.get("License-Expression") or value.get("License") else "unavailable"})
    return {"schema": "agent-braid-environment-inventory/v0.1", "python": sys.version,
            "executable": sys.executable, "domain": "this interpreter's installed distributions, including development-only entries",
            "distributions": sorted(distributions, key=lambda value: (value["name"] or "").lower()),
            "limits": ["Declared license metadata is not a legal compatibility decision.",
                       "No provider session or dependency installation was performed."]}
