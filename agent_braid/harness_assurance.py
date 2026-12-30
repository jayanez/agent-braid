# SPDX-License-Identifier: AGPL-3.0-only
"""Assurance profiles: closed checkpoint catalog, allowed-mode table, schema and floors; offline, advisory.

A profile (``braid-harness-assurance-profile/v0.1``, SPEC-067 contract) assigns every lifecycle checkpoint
of a closed catalog one human-in-the-loop (HITL) mode, and the ``pre-pr-review`` checkpoint also a review
depth ``R0``..``R4`` (Q6: depth applies to no other checkpoint in v0.1). ``validate_profile`` accepts
only a complete, exact profile and refuses everything else with one fixed reason and no partial view:
an unknown or missing checkpoint, a depth anywhere but ``pre-pr-review``, an unknown depth, a mode
outside the checkpoint's allowed set, an unknown key. The five REQ-003 floor checkpoints (``release``,
``clarification``, ``grant``, ``native-effect``, ``auto-promotion``) are ``human-only`` and a profile
listing one as anything else is refused. Only ``merge`` admits ``standing-authorization`` (Q2).

``PRESETS`` are the named profiles ``lite``, ``standard`` and ``strict``; Q1 fixes the names, the ``standard``
default and R2 for code, while the other per-checkpoint values are this task's proposal, never below a floor.

``resolve`` follows the SPEC-058 REQ-006 / ``ownership.resolve_settings`` precedence (repository over user, the
profile as lowest source) per checkpoint and dimension (mode, depth); the conversation scope may only raise the
value so resolved, and a lower request is not applied and is recorded as ``conversation-lowering-refused`` (its
``floor`` field then holds the value the request may not go below). A scope value
that would lower a REQ-003 floor, or disable the no-attribution invariant, is not applied: the floor holds and
the attempt is recorded with its scope in ``refusedLowerings``. Scope documents and the profile are read only
from operator-owned locations (``read_operator_file``: no symlink, regular file, not group/other-writable,
inside the config directory, outside every working tree). ``ProfileJournal`` records profile changes as an
append-only begin/commit/abort/rollback journal following the ``harness_promotion`` pattern (that module is
not used): versions are immutable and strictly increasing per name, a change is applied only when its
caller-declared actor is a human and its declared source file, if any, lies in the operator-owned directory and
outside every working tree; otherwise it is refused and the refusal is recorded (before any state check), and
the previous version stays restorable. Like ``harness_promotion`` this is binding, not authenticity: actor and
source are asserted by the caller, ``source=None`` means no file source was declared, the source check is a
location check, and the journal digest detects inconsistent edits only, not a recomputed journal.

Nothing here executes, merges, releases or approves anything, reads a clock, host, network or model, and
``executionAuthorization`` is never true: a profile is operator-owned advisory configuration. Review depth
is unrelated to the "assurance level" compatibility classes of TERMINOLOGY.md.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import stat
from types import MappingProxyType
from typing import Any, NamedTuple

from .harness_plain import exact, texts, thaw
from .system_one import MAX_BYTES, InvalidDecision, canonical, digest, parse_json

PROFILE_FORMAT = "braid-harness-assurance-profile/v0.1"
VIEW_FORMAT = "braid-harness-assurance-view/v0.1"
COMPILED_FORMAT = "braid-harness-assurance-compiled/v0.1"
EXECUTION_AUTHORIZATION = False

CHECKPOINTS = (
    "intake-spec", "clarification", "plan-tasks", "track-dispatch", "implementation", "pre-commit",
    "pre-pr-review", "pr-open", "ci", "merge", "release", "post-merge", "grant", "harness-self-change",
    "auto-promotion", "native-effect",
)
MODES = ("autonomous", "notify", "standing-authorization", "approve-each", "human-only")  # ordered, low to high
DEPTHS = ("R0", "R1", "R2", "R3", "R4")
DEPTH_CHECKPOINT = "pre-pr-review"
FLOORS = ("release", "clarification", "grant", "native-effect", "auto-promotion")  # REQ-003: human-only
NO_ATTRIBUTION = ("pr-open", "merge", "release", "post-merge")  # REQ-003 invariant, true and not settable
STANDING_CHECKPOINTS = ("merge",)  # Q2
HUMAN_ONLY = (*FLOORS, "harness-self-change")  # allowed mode: human-only
_NO_STANDING = tuple(mode for mode in MODES if mode != "standing-authorization")
ALLOWED_MODES: Mapping[str, tuple[str, ...]] = MappingProxyType({
    **{checkpoint: _NO_STANDING for checkpoint in CHECKPOINTS},
    **{checkpoint: MODES for checkpoint in STANDING_CHECKPOINTS},
    # SPEC-050 / research R2: harness self-change (lesson/profile promotion) stays human-only.
    **{checkpoint: ("human-only",) for checkpoint in HUMAN_ONLY},
})

REASONS = (
    "invalid-profile", "unsupported-schema", "unknown-key", "missing-key", "invalid-name", "invalid-version",
    "unknown-checkpoint", "missing-checkpoint", "missing-mode", "unknown-mode", "mode-not-allowed",
    "floor-not-human-only", "depth-not-allowed", "missing-depth", "unknown-depth", "invalid-risk-rule",
    "invalid-standing-authorization", "unknown-preset", "invalid-json",
    "unknown-scope", "scope-mismatch", "invalid-settings", "unobservable-source", "invalid-actor",
    "agent-identity", "agent-writable-source", "invalid-time", "time-regression", "invalid-reason",
    "invalid-journal", "journal-full", "profile-hash-mismatch", "version-not-newer", "no-transaction",
    "transaction-pending", "no-active-profile", "invalid-registry", "non-canonical", "concurrent-update",
    "journal-unavailable", "attribution-invariant", "invalid-diff-summary", "conversation-lowering-refused",
    "invalid-artifact", "execution-authorization", "digest-mismatch", "input-hash-mismatch",
)

MAX_RULES = 16
MAX_PATTERNS = 16
MAX_PATTERN = 128
MAX_LINES = 10_000_000
MAX_AUTHORIZATIONS = 16
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
_PROFILE_KEYS = frozenset({"schema", "name", "version", "checkpoints", "riskRules", "standingAuthorizations"})
_RULE_KEYS = frozenset({"id", "match", "raiseTo", "modeAtLeast"})
_MATCH_KEYS = frozenset({"paths", "minChangedLines"})


class AssuranceError(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str = "invalid-profile"):
        self.reason = reason
        super().__init__(reason)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise AssuranceError(reason)


def _id(value: Any) -> bool:
    return type(value) is str and _ID.fullmatch(value) is not None


def _int(value: Any, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _exact(value: Any, keys: frozenset[str], reason: str) -> None:
    _require(type(value) is dict, reason)
    _require(set(value) <= keys, "unknown-key")
    _require(set(value) == keys, reason)


def _check_checkpoint(checkpoint: str, entry: Any) -> None:
    _require(type(entry) is dict, "invalid-profile")
    _require(set(entry) <= {"mode", "depth"}, "unknown-key")
    _require("mode" in entry, "missing-mode")
    mode = entry["mode"]
    _require(type(mode) is str and mode in MODES, "unknown-mode")
    _require(checkpoint not in FLOORS or mode == "human-only", "floor-not-human-only")
    _require(mode in ALLOWED_MODES[checkpoint], "mode-not-allowed")
    if checkpoint != DEPTH_CHECKPOINT:
        _require("depth" not in entry, "depth-not-allowed")
        return
    _require("depth" in entry, "missing-depth")
    _require(type(entry["depth"]) is str and entry["depth"] in DEPTHS, "unknown-depth")


def _check_rule(rule: Any) -> str:
    _exact(rule, _RULE_KEYS, "invalid-risk-rule")
    _require(_id(rule["id"]), "invalid-risk-rule")
    _exact(rule["match"], _MATCH_KEYS, "invalid-risk-rule")
    paths = rule["match"]["paths"]
    _require(type(paths) is list and 0 < len(paths) <= MAX_PATTERNS, "invalid-risk-rule")
    _require(all(type(p) is str and 0 < len(p) <= MAX_PATTERN and p.isprintable() and "\\" not in p
                 and all(part not in ("", ".", "..") for part in p.split("/")) for p in paths), "invalid-risk-rule")
    # Raise-only against the configured depth and mode is checked where those are known (T004).
    _require(_int(rule["match"]["minChangedLines"], 0, MAX_LINES), "invalid-risk-rule")
    _require(type(rule["raiseTo"]) is str and rule["raiseTo"] in DEPTHS, "invalid-risk-rule")
    _require(type(rule["modeAtLeast"]) is str and rule["modeAtLeast"] in MODES, "invalid-risk-rule")
    return rule["id"]


def exact_texts(value: Any, reason: str) -> Any:
    """``value`` with an exact ``str`` for each text, so that what is compared is what is hashed."""
    try:
        return texts(value)
    except RecursionError:
        raise AssuranceError(reason) from None


def exact_copy(value: Any, reason: str) -> Any:
    """What the JSON of ``value`` says, for a value whose containers are not checked level by level."""
    try:
        return exact(value)
    except (TypeError, ValueError, RecursionError):
        raise AssuranceError(reason) from None


def validate_profile(profile: Any) -> dict[str, Any]:
    """Return an independent copy of a complete, exact profile, or raise ``AssuranceError`` with a fixed reason."""
    profile = exact_texts(profile, "invalid-profile")
    _require(type(profile) is dict, "invalid-profile")
    _exact(profile, _PROFILE_KEYS, "missing-key")
    _require(profile["schema"] == PROFILE_FORMAT, "unsupported-schema")
    _require(_id(profile["name"]), "invalid-name")
    _require(_int(profile["version"], 1, (1 << 31) - 1), "invalid-version")
    checkpoints = profile["checkpoints"]
    _require(type(checkpoints) is dict, "invalid-profile")
    _require(all(c in CHECKPOINTS for c in checkpoints), "unknown-checkpoint")
    _require(all(c in checkpoints for c in CHECKPOINTS), "missing-checkpoint")
    for checkpoint in CHECKPOINTS:
        _check_checkpoint(checkpoint, checkpoints[checkpoint])
    rules = profile["riskRules"]
    _require(type(rules) is list and len(rules) <= MAX_RULES, "invalid-risk-rule")
    ids = [_check_rule(rule) for rule in rules]
    _require(len(set(ids)) == len(ids), "invalid-risk-rule")
    grants = profile["standingAuthorizations"]
    _require(type(grants) is list and len(grants) <= MAX_AUTHORIZATIONS and all(map(_id, grants))
             and grants == sorted(set(grants)), "invalid-standing-authorization")
    return thaw(profile)


def parse_profile(raw: bytes) -> dict[str, Any]:
    """Validate a profile from bounded UTF-8 JSON without duplicate keys."""
    try:
        return validate_profile(parse_json(raw))
    except InvalidDecision:
        raise AssuranceError("invalid-json") from None


def profile_digest(profile: Any) -> str:
    """SHA-256 over the canonical bytes of a valid profile."""
    return digest(validate_profile(profile))


def _checkpoint_rows(profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One row per checkpoint, in catalog order, with mode, depth (``pre-pr-review`` only) and source."""
    rows = []
    for checkpoint in CHECKPOINTS:
        entry = profile["checkpoints"][checkpoint]
        row = {"checkpoint": checkpoint, "mode": entry["mode"], "modeSource": "profile"}
        if "depth" in entry:
            row.update(depth=entry["depth"], depthSource="profile")
        rows.append(row)
    return rows


def profile_view(profile: Any) -> dict[str, Any]:
    """The compiled per-checkpoint view of a valid profile; refused whole when the profile is invalid."""
    profile = validate_profile(profile)
    return {
        "schema": VIEW_FORMAT,
        "profile": {"name": profile["name"], "version": profile["version"], "digest": digest(profile)},
        "checkpoints": _checkpoint_rows(profile),
        "noAttribution": {"checkpoints": list(NO_ATTRIBUTION), "enforced": True},
        "executionAuthorization": EXECUTION_AUTHORIZATION,
    }


# Q1: ``standard`` is the default; each column is a preset, strictness never decreases left to right.
_PRESET_TABLE = {
    #                      lite                standard            strict
    "intake-spec":        ("autonomous",       "notify",           "approve-each"),
    "clarification":      ("human-only",) * 3,
    "plan-tasks":         ("autonomous",       "notify",           "approve-each"),
    "track-dispatch":     ("notify",           "notify",           "approve-each"),
    "implementation":     ("autonomous",       "autonomous",       "notify"),
    "pre-commit":         ("autonomous",       "autonomous",       "notify"),
    "pre-pr-review":      ("autonomous",       "notify",           "approve-each"),
    "pr-open":            ("notify",           "notify",           "approve-each"),
    "ci":                 ("autonomous",       "notify",           "notify"),
    "merge":              ("standing-authorization", "standing-authorization", "approve-each"),
    "release":            ("human-only",) * 3,
    "post-merge":         ("autonomous",       "notify",           "notify"),
    "grant":              ("human-only",) * 3,
    "harness-self-change": ("human-only",) * 3,
    "auto-promotion":     ("human-only",) * 3,
    "native-effect":      ("human-only",) * 3,
}
PRESET_DEPTHS = {"lite": "R1", "standard": "R2", "strict": "R3"}
DEFAULT_PRESET = "standard"
PRESETS = tuple(PRESET_DEPTHS)


def preset(name: str) -> dict[str, Any]:
    """A fresh, validated copy of the ``lite``, ``standard`` or ``strict`` profile."""
    _require(type(name) is str and name in PRESET_DEPTHS, "unknown-preset")
    column = PRESETS.index(name)
    checkpoints = {c: {"mode": _PRESET_TABLE[c][column]} for c in CHECKPOINTS}
    checkpoints[DEPTH_CHECKPOINT]["depth"] = PRESET_DEPTHS[name]
    return validate_profile({"schema": PROFILE_FORMAT, "name": name, "version": 1, "checkpoints": checkpoints,
                             "riskRules": [], "standingAuthorizations": []})


# --- scope settings and resolution (REQ-003) ------------------------------------------

SETTINGS_FORMAT = "braid-harness-assurance-settings/v0.1"
RESOLVED_FORMAT = "braid-harness-assurance-resolved/v0.1"
SCOPES = ("conversation", "repository", "user")  # most specific first; the profile is the lowest source
_SETTINGS_KEYS = frozenset({"schema", "scope", "checkpoints", "noAttribution"})
_HASH = re.compile(r"[0-9a-f]{64}\Z")


def _hash(value: Any) -> bool:
    return type(value) is str and _HASH.fullmatch(value) is not None


def validate_settings(document: Any) -> dict[str, Any]:
    """Return an independent copy of a scope settings document, or raise ``AssuranceError``.

    A human-only checkpoint (floors, ``harness-self-change``) set to anything but ``human-only`` and ``noAttribution: false`` are well-formed
    requests; ``resolve`` refuses and records them. Everything else malformed is refused here.
    """
    document = exact_texts(document, "invalid-settings")
    _require(type(document) is dict, "invalid-settings")
    _require(set(document) <= _SETTINGS_KEYS, "unknown-key")
    _require({"schema", "scope"} <= set(document), "missing-key")
    _require(document["schema"] == SETTINGS_FORMAT, "unsupported-schema")
    _require(type(document["scope"]) is str and document["scope"] in SCOPES, "unknown-scope")
    checkpoints = document.get("checkpoints", {})
    _require(type(checkpoints) is dict, "invalid-settings")
    for checkpoint, entry in checkpoints.items():
        _require(checkpoint in CHECKPOINTS, "unknown-checkpoint")
        _require(type(entry) is dict and entry, "invalid-settings")
        _require(set(entry) <= {"mode", "depth"}, "unknown-key")
        if "mode" in entry:
            mode = entry["mode"]
            _require(type(mode) is str and mode in MODES, "unknown-mode")
            _require(checkpoint in HUMAN_ONLY or mode in ALLOWED_MODES[checkpoint], "mode-not-allowed")
        if "depth" in entry:
            _require(checkpoint == DEPTH_CHECKPOINT, "depth-not-allowed")
            _require(type(entry["depth"]) is str and entry["depth"] in DEPTHS, "unknown-depth")
    _require(type(document.get("noAttribution", True)) is bool, "invalid-settings")
    return thaw(document)


def parse_settings(raw: bytes) -> dict[str, Any]:
    """Validate a scope settings document from bounded UTF-8 JSON without duplicate keys."""
    try:
        return validate_settings(parse_json(raw))
    except InvalidDecision:
        raise AssuranceError("invalid-json") from None


def resolve(profile: Any, documents: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Resolve the profile and already-read scope documents into the effective per-checkpoint view.

    The most specific operator scope that sets a value wins (repository over user over the profile), separately
    for each checkpoint's mode and for the ``pre-pr-review`` depth, and the source of every value is recorded.
    The conversation scope may only raise the value so resolved (founder decision 2026-11-02, "Solo subir"): a
    lower request is not applied and is recorded with reason ``conversation-lowering-refused``; an equal one
    changes nothing. A request to lower a floor or to disable the no-attribution invariant is never applied and is
    recorded in ``refusedLowerings`` with its scope, so the floors hold whatever the sources say. Risk
    escalation (T004) only raises and is applied after this step.
    """
    profile = validate_profile(profile)
    documents = {} if documents is None else documents
    _require(isinstance(documents, Mapping) and all(scope in SCOPES for scope in documents), "unknown-scope")
    checked = {}
    for scope in SCOPES:
        if scope in documents:
            checked[scope] = validate_settings(documents[scope])
            _require(checked[scope]["scope"] == scope, "scope-mismatch")
    rows = _checkpoint_rows(profile)
    refused: list[dict[str, Any]] = []
    for scope in ("repository", "user", "conversation"):  # operator scopes first: conversation only raises
        document = checked.get(scope)
        if document is None:
            continue
        for row in rows:
            entry = document.get("checkpoints", {}).get(row["checkpoint"], {})
            for dimension in ("mode", "depth"):
                if dimension not in entry:
                    continue
                value = entry[dimension]
                order = MODES if dimension == "mode" else DEPTHS
                requested, current = order.index(value), order.index(row[dimension])
                # conversation: only a strict raise applies; operator scopes: only while the profile still holds
                applies = requested > current if scope == "conversation" else row[f"{dimension}Source"] == "profile"
                refusal = None
                if dimension == "mode" and row["checkpoint"] in HUMAN_ONLY and value != "human-only":
                    refusal = ("human-only", "floor-not-human-only")
                elif scope == "conversation" and requested < current:
                    refusal = (row[dimension], "conversation-lowering-refused")
                if refusal is not None:
                    refused.append({"checkpoint": row["checkpoint"], "dimension": dimension, "requested": value,
                                    "scope": scope, "floor": refusal[0], "reason": refusal[1]})
                elif applies:
                    row[dimension], row[f"{dimension}Source"] = value, scope
        if document.get("noAttribution", True) is not True:
            refused.append({"checkpoint": None, "dimension": "noAttribution", "requested": False, "scope": scope,
                            "floor": True, "reason": "attribution-invariant"})
    refused.sort(key=lambda item: SCOPES.index(item["scope"]))  # stable: most specific scope first
    return {
        "schema": RESOLVED_FORMAT,
        "profile": {"name": profile["name"], "version": profile["version"], "digest": digest(profile)},
        "scopeSources": list(checked),
        "checkpoints": rows,
        "noAttribution": {"checkpoints": list(NO_ATTRIBUTION), "enforced": True},
        "refusedLowerings": refused,
        "executionAuthorization": EXECUTION_AUTHORIZATION,
    }


# --- review ladder and compiled advisory artifact (REQ-005, REQ-006) --------------------

CODE_LADDER = {  # contract review ladder: each depth adds to the one below
    "R0": (), "R1": ("code-review",), "R2": ("quality-review", "simplification-review"),
    "R3": ("adversarial-security-review",), "R4": ("independent-multi-agent-review",),
}
DOCS_LADDER = {**CODE_LADDER, "R1": ("accuracy-review",), "R2": ("claim-discipline-review", "concision-review")}
# documentation-only: R1 and R2 are accuracy, claim discipline and concision; R3 and R4 add what they add for code
INDEPENDENT_REVIEW = "independent-multi-agent-review"
MIN_INDEPENDENT_REVIEWERS = 2  # distinct from the author and from each other, one receipt each
COMPILED_KEYS = frozenset({"schema", "profile", "scopeSources", "checkpoints", "noAttribution", "refusedLowerings",
                            "executionAuthorization", "risk", "inputs", "reviews", "digest"})


def required_reviews(depth: str, docs_only: bool) -> tuple[str, ...]:
    """The reviews a ``pre-pr-review`` gate at ``depth`` requires; documentation-only changes swap R1 and R2."""
    _require(type(docs_only) is bool, "invalid-artifact")
    _require(type(depth) is str and depth in DEPTHS, "unknown-depth")
    ladder = DOCS_LADDER if docs_only else CODE_LADDER
    return tuple(name for level in DEPTHS[:DEPTHS.index(depth) + 1] for name in ladder[level])


def _artifact_inputs(profile: Mapping[str, Any], documents: Mapping[str, Any], classification: Any) -> dict[str, Any]:
    return {"profile": digest(profile), "scopes": {scope: digest(documents[scope]) for scope in SCOPES if scope in documents},
            "risk": digest(classification)}


def compile_artifact(profile: Any, documents: Mapping[str, Any] | None, classification: Any) -> dict[str, Any]:
    """Compile profile, scope documents and risk classification into the advisory artifact (a fresh dict).

    The artifact is the resolved and risk-raised view plus the SHA-256 of each input, the required-review table
    for the effective ``pre-pr-review`` depth and a digest over all of it. It grants nothing:
    ``executionAuthorization`` is false. Equal inputs yield byte-identical canonical output. A classification
    whose reasons ``profile`` would not derive from its paths and line count (one computed under another profile)
    is refused with ``invalid-diff-summary`` (``check_profile_binding``), so ``verify_artifact`` refuses it too.
    """
    from .harness_assurance_risk import apply_risk, check_profile_binding  # deferred: the risk module imports this one
    profile = validate_profile(profile)
    check_profile_binding(profile, classification)
    documents = {} if documents is None else documents
    view = apply_risk(resolve(profile, documents), classification)
    row = next(r for r in view["checkpoints"] if r["checkpoint"] == DEPTH_CHECKPOINT)
    docs_only = view["risk"]["docsOnly"]
    required = required_reviews(row["depth"], docs_only)
    body = {
        **view,
        "schema": COMPILED_FORMAT,
        "inputs": _artifact_inputs(profile, documents, view["risk"]),
        "reviews": {"checkpoint": DEPTH_CHECKPOINT, "depth": row["depth"], "docsOnly": docs_only,
                    "required": list(required),
                    "minIndependentReviewers": MIN_INDEPENDENT_REVIEWERS if INDEPENDENT_REVIEW in required else 0},
    }
    return {**body, "digest": digest(body)}


def verify_artifact(artifact: Any, profile: Any, documents: Mapping[str, Any] | None, classification: Any) -> dict[str, Any]:
    """Return the artifact when it is exactly what the inputs compile to; otherwise raise a fixed reason.

    ``execution-authorization`` (anything but false) is refused first, then ``digest-mismatch`` (an edit without
    recomputing the digest), then ``input-hash-mismatch`` (any content or input that differs from a fresh
    compilation, including a recomputed digest over edited content).
    """
    _require(type(artifact) is dict, "invalid-artifact")
    artifact = exact_copy(artifact, "invalid-artifact")
    _require(set(artifact) == COMPILED_KEYS, "invalid-artifact")
    _require(artifact["schema"] == COMPILED_FORMAT, "unsupported-schema")
    _require(artifact["executionAuthorization"] is False, "execution-authorization")
    try:
        stored = digest({k: v for k, v in artifact.items() if k != "digest"})
    except (TypeError, ValueError, RecursionError):
        raise AssuranceError("invalid-artifact") from None
    _require(artifact["digest"] == stored, "digest-mismatch")
    _require(canonical(artifact) == canonical(compile_artifact(profile, documents, classification)), "input-hash-mismatch")
    return artifact


# --- operator-owned locations ---------------------------------------------------------

ASSURANCE_DIRECTORY = "assurance"
PROFILE_FILE, SETTINGS_FILE, JOURNAL_FILE = "profile.json", "settings.json", "journal.json"


def _inside(path: str, roots: Collection[str]) -> bool:
    return any(path == root or path.startswith(root.rstrip(os.sep) + os.sep) for root in roots)


@dataclass(frozen=True)
class OperatorSpace:
    """The operator-owned configuration directory and the working trees an agent can write."""

    config_dir: str
    working_trees: tuple[str, ...] = ()

    def location(self, name: str, repository_digest: str | None = None) -> Path:
        base = Path(self.config_dir) / ASSURANCE_DIRECTORY
        if repository_digest is None:
            return base / name
        _require(_hash(repository_digest), "unobservable-source")
        return base / "repositories" / repository_digest / name

    def owns(self, path: str | os.PathLike) -> bool:
        """True when ``path`` is inside the config directory and inside no working tree."""
        real = os.path.realpath(path)
        return (_inside(real, [os.path.realpath(self.config_dir)])
                and not _inside(real, [os.path.realpath(root) for root in self.working_trees]))


def read_operator_file(path: str | os.PathLike, space: OperatorSpace) -> bytes | None:
    """Read an operator-owned file; ``None`` when it does not exist.

    Refused with ``unobservable-source``: a symlink, anything that is not a regular file, a file writable by
    group or others, a file owned by another user, and a file outside the config directory or inside any working tree.
    """
    try:
        if os.path.islink(path):
            raise AssuranceError("unobservable-source")
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError:
        raise AssuranceError("unobservable-source") from None
    try:
        info = os.fstat(descriptor)
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
                or info.st_uid != os.getuid() or not space.owns(path)):
            raise AssuranceError("unobservable-source")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            raw = handle.read(MAX_BYTES + 1)
    finally:
        os.close(descriptor)
    if len(raw) > MAX_BYTES:
        raise AssuranceError("unobservable-source")
    return raw


def load_profile(space: OperatorSpace) -> dict[str, Any] | None:
    """The operator's profile file, or ``None`` when there is none."""
    raw = read_operator_file(space.location(PROFILE_FILE), space)
    return None if raw is None else parse_profile(raw)


def load_scope_documents(space: OperatorSpace, *, repository_digest: str | None = None,
                         conversation: bytes | None = None) -> dict[str, dict[str, Any]]:
    """Read the user and repository settings from operator-owned files and the conversation scope as given."""
    documents = {}
    sources = [("user", space.location(SETTINGS_FILE))]
    if repository_digest is not None:
        sources.append(("repository", space.location(SETTINGS_FILE, repository_digest)))
    for scope, path in sources:
        raw = read_operator_file(path, space)
        if raw is not None:
            documents[scope] = parse_settings(raw)
    if conversation is not None:
        documents["conversation"] = parse_settings(conversation)
    return documents


# --- journaled profile changes (REQ-008) ----------------------------------------------

JOURNAL_FORMAT = "braid-harness-assurance-journal/v0.1"
ACTOR_KINDS = ("human", "agent", "model", "tool")
EVENTS = ("begun", "committed", "aborted", "rolled-back", "refused")
REFUSALS = ("agent-identity", "agent-writable-source")
MAX_JOURNAL = 256  # accepted events; recorded refusals are bounded separately by the same number
MAX_PROFILES = 64
MAX_TICK = 1 << 40
_REASONED = frozenset({"aborted", "rolled-back"})
_EVENT_KEYS = frozenset({"seq", "event", "subject", "actor", "at", "reason"})


@dataclass(frozen=True)
class Change:
    """A requested profile change: who asks, from which file (if any), at which caller-supplied tick."""

    actor_kind: str
    actor_id: str
    at: int
    source: str | None = None


class Outcome(NamedTuple):
    """The resulting journal and the refusal reason when the change was refused and only recorded."""

    journal: "ProfileJournal"
    refusal: str | None


class _State(NamedTuple):
    active: str | None
    previous: tuple[str, ...]
    pending: str | None


def _tick(value: Any) -> bool:
    return type(value) is int and 0 <= value < MAX_TICK


def _reason_ok(event: str, reason: Any) -> bool:
    if event == "refused":
        return reason in REFUSALS
    return _id(reason) if event in _REASONED else reason is None


def _replay(profiles: Mapping[str, Any], journal: list[Any]) -> _State:
    active = pending = None
    previous: list[str] = []
    begun: set[str] = set()
    newest: dict[str, int] = {}
    last = 0
    for index, entry in enumerate(journal):
        _require(type(entry) is dict and set(entry) == _EVENT_KEYS, "invalid-journal")
        event, subject, actor, at, reason = (entry[k] for k in ("event", "subject", "actor", "at", "reason"))
        _require(entry["seq"] == index and _tick(at) and at >= last, "invalid-journal")
        _require(event in EVENTS and (subject is None or _hash(subject)), "invalid-journal")
        _require(type(actor) is dict and set(actor) == {"kind", "id"} and actor["kind"] in ACTOR_KINDS
                 and _id(actor["id"]), "invalid-journal")
        _require(_reason_ok(event, reason), "invalid-journal")
        last = at
        if event == "refused":
            continue
        _require(actor["kind"] == "human", "invalid-journal")
        if event == "begun":
            _require(pending is None and subject in profiles, "invalid-journal")
            name, version = profiles[subject]["name"], profiles[subject]["version"]
            _require(version > newest.get(name, 0), "version-not-newer")
            begun.add(subject)
            newest[name] = version
            pending = subject
        elif event == "rolled-back":
            _require(active is not None and subject == active, "invalid-journal")
            active = previous.pop() if previous else None
        else:
            _require(pending is not None and subject == pending, "invalid-journal")
            if event == "committed":
                if active is not None:
                    previous.append(active)
                active = pending
            pending = None
    _require(set(profiles) == begun, "invalid-registry")
    return _State(active, tuple(previous), pending)


class ProfileJournal:
    """Immutable journal of profile versions; every operation returns a new one.

    The state (active version, restorable earlier versions, pending transaction) is derived only by replaying
    the append-only event list, so a decoded journal is checked by the rules that produced it. Profile versions
    are keyed by digest, immutable, and strictly increasing per profile name.
    """

    def __init__(self, profiles: Mapping[str, Any] | None = None, journal: Any = None):
        profiles, journal = thaw(profiles or {}), thaw(journal or [])
        _require(type(profiles) is dict and len(profiles) <= MAX_PROFILES
                 and type(journal) is list and len(journal) <= 2 * MAX_JOURNAL, "invalid-registry")
        for key, profile in profiles.items():
            _require(_hash(key) and key == digest(validate_profile(profile)), "profile-hash-mismatch")
        self._state = _replay(profiles, journal)
        self._profiles, self._journal = profiles, journal

    @property
    def journal(self) -> tuple[dict[str, Any], ...]:
        return tuple(thaw(self._journal))

    @property
    def active(self) -> str | None:
        return self._state.active

    @property
    def pending(self) -> str | None:
        return self._state.pending

    @property
    def previous(self) -> tuple[str, ...]:
        return self._state.previous

    @property
    def active_profile(self) -> dict[str, Any] | None:
        return None if self._state.active is None else thaw(self._profiles[self._state.active])

    def _append(self, event: str, subject: str | None, change: Change, reason: str | None,
                profile: Mapping[str, Any] | None = None) -> "ProfileJournal":
        recorded = sum((e["event"] == "refused") == (event == "refused") for e in self._journal)
        _require(recorded < MAX_JOURNAL, "journal-full")
        _require(_tick(change.at), "invalid-time")
        _require(not self._journal or change.at >= self._journal[-1]["at"], "time-regression")
        entry = {"seq": len(self._journal), "event": event, "subject": subject,
                 "actor": {"kind": change.actor_kind, "id": change.actor_id}, "at": change.at, "reason": reason}
        profiles = dict(self._profiles)
        if profile is not None:
            profiles[subject] = profile
        grown = ProfileJournal(profiles, [*self._journal, entry])
        _require(len(grown.to_bytes()) <= MAX_BYTES, "journal-full")  # the reader refuses a larger file
        return grown

    def _act(self, event: str, change: Change, space: OperatorSpace, *, reason: str | None = None,
             profile: Mapping[str, Any] | None = None, subject: str | None = None,
             precondition: tuple[bool, str] = (True, "")) -> Outcome:
        _require(isinstance(change, Change) and type(change.actor_kind) is str and change.actor_kind in ACTOR_KINDS
                 and _id(change.actor_id), "invalid-actor")
        _require(_reason_ok(event, reason), "invalid-reason")
        refusal = None
        if change.actor_kind != "human":
            refusal = "agent-identity"
        elif change.source is not None and not space.owns(change.source):
            refusal = "agent-writable-source"
        if refusal is not None:  # recorded before any state check, so a refused actor learns nothing about state
            return Outcome(self._append("refused", subject, change, refusal), refusal)
        _require(*precondition)
        return Outcome(self._append(event, subject, change, reason, profile), None)

    def begin(self, profile: Any, change: Change, space: OperatorSpace) -> Outcome:
        """Start activating a new profile version; the active profile is unchanged until ``commit``."""
        profile = validate_profile(profile)
        return self._act("begun", change, space, profile=profile, subject=digest(profile),
                         precondition=(self._state.pending is None, "transaction-pending"))

    def commit(self, change: Change, space: OperatorSpace) -> Outcome:
        """Make the pending version active; the former active version stays restorable."""
        return self._act("committed", change, space, subject=self._state.pending,
                         precondition=(self._state.pending is not None, "no-transaction"))

    def abort(self, change: Change, space: OperatorSpace, *, reason: str) -> Outcome:
        """Drop the pending version; the active profile is kept."""
        return self._act("aborted", change, space, reason=reason, subject=self._state.pending,
                         precondition=(self._state.pending is not None, "no-transaction"))

    def rollback(self, change: Change, space: OperatorSpace, *, reason: str) -> Outcome:
        """Withdraw the active version and restore the newest earlier one."""
        return self._act("rolled-back", change, space, reason=reason, subject=self._state.active,
                         precondition=(self._state.active is not None, "no-active-profile"))

    def to_bytes(self) -> bytes:
        return canonical({"format": JOURNAL_FORMAT, "profiles": self._profiles, "journal": self._journal})

    @property
    def sha256(self) -> str:
        return sha256(self.to_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, raw: bytes) -> "ProfileJournal":
        """Accept only the exact canonical bytes ``to_bytes`` would produce."""
        try:
            value = parse_json(raw)
        except InvalidDecision:
            raise AssuranceError("invalid-json") from None
        _require(type(value) is dict and set(value) == {"format", "profiles", "journal"}
                 and value["format"] == JOURNAL_FORMAT,
                 "invalid-registry")
        journal = cls(value["profiles"], value["journal"])
        _require(journal.to_bytes() == raw, "non-canonical")
        return journal


def load_journal(space: OperatorSpace) -> ProfileJournal:
    """The operator's journal file, or an empty journal when there is none."""
    raw = read_operator_file(space.location(JOURNAL_FILE), space)
    return ProfileJournal() if raw is None else ProfileJournal.from_bytes(raw)


def save_journal(space: OperatorSpace, journal: ProfileJournal) -> None:
    """Atomically replace the journal file; ``concurrent-update`` when the stored events are not a prefix of the new ones."""
    _require(type(journal) is ProfileJournal, "invalid-registry")
    _require(len(journal.to_bytes()) <= MAX_BYTES, "journal-full")  # before any write: the stored file stays intact
    path = space.location(JOURNAL_FILE)
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = os.open(path.with_name(path.name + ".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise AssuranceError("journal-unavailable") from None
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.lexists(path):
            stored = load_journal(space)
            _require(journal.journal[:len(stored.journal)] == stored.journal, "concurrent-update")
        temp = path.with_name(f".{path.name}.tmp-{secrets.token_hex(8)}")
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(journal.to_bytes())
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        except OSError:
            temp.unlink(missing_ok=True)
            raise AssuranceError("journal-unavailable") from None
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    finally:
        os.close(lock)
