# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic AIM 0.2 interaction analysis without execution or LLM calls.

Rule set ``path-overlap-footprints-v2``: two operations share a resource when
``footprint_overlap`` says their resource strings name the same path or one
path contains the other. A shared resource with a write-like effect makes the
pair ``conflicting``. A pair of resources that the strings cannot settle, with
a write-like effect on either, makes the pair ``unknown``. A key of
``readVersions`` counts as a read of that resource against the write-like
effects of the other operation. An operation with no effect is ``unknown``
unless the caller of ``analyze`` states, in code, that the records are
observations. Reports of rule set
``exact-resource-footprints-v1`` compared resource strings for equality only;
their classifications are not comparable with these.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, deque
from itertools import combinations

from .analysis_reasons import (
    DEPENDENCY_ORDER, EVIDENCE_METHODS, EXTERNAL_EFFECT, NO_EFFECTS, OVERLAPPING_WRITE, PARTIAL_COVERAGE,
    PATHS_DISJOINT, PATHS_NO_WRITE_CONFLICT, READ_VERSION, RULE_SET_PATHS, UNDECIDED_PATH,
)
from .footprint_overlap import PATH_SCHEMES, UNKNOWN_CAUSES, _first_names, _fold_path, _literal, _parse, _veiled


REPORT_VERSION = "0.1.0-alpha"
ANALYZER_VERSION = "0.1.0-alpha"
RULE_SET = RULE_SET_PATHS
EFFECT_KINDS = {
    "read", "write", "call", "transform", "emit", "delete", "deploy", "unknown"
}
EXTERNAL_OR_TRANSFORMING = {"call", "transform", "emit", "delete", "deploy", "unknown"}
WRITE_LIKE = {"write", "transform", "delete", "deploy"}
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


class InvalidAnalysis(ValueError):
    """The analysis input is malformed or outside the supported contract.

    A structural refusal carries ``pointer`` (a JSON Pointer into the request) and
    ``expected`` (the accepted form); a semantic refusal carries a fixed ``code``.
    All three are built from fixed text and schema-defined names only: request
    values are never echoed, and request keys not defined by the contract are
    replaced by ``_key_token`` (SPEC-069 REQ-007).

    ``errors`` is this refusal and, after it, the other structural refusals that were found
    in the same request: at most ``MAX_STRUCTURAL_ERRORS`` in all, in the order of the checks.
    The text names them all, each after ``; also: ``. ``pointer``, ``expected`` and the
    start of the text are those of the first, as when only one is found.
    """

    def __init__(self, message: str, *, pointer: str | None = None,
                 expected: str | None = None, code: str | None = None,
                 also: tuple["InvalidAnalysis", ...] = ()) -> None:
        self.message, self.pointer, self.expected, self.code = message, pointer, expected, code
        text = message
        if pointer is not None:
            text += f" at {pointer or '/'}"
            if expected:
                text += f"; expected {expected}"
        if code:
            text += f" [{code}]"
        self.text, self.errors = text, (self, *also)
        super().__init__("".join([text, *(f"; also: {other.text}" for other in also)]))


MAX_STRUCTURAL_ERRORS = 5


class _Structural:
    """Keeps the structural refusals of one request so that one answer names several of them.

    ``with errors:`` around a check keeps its refusal, when it has a pointer, and goes on;
    ``finish()`` raises what was kept, the first with the others after it. The fifth refusal
    is raised at once. A semantic refusal, which has a code and no pointer, is never kept.
    """

    def __init__(self) -> None:
        self.found: list[InvalidAnalysis] = []

    def __enter__(self) -> "_Structural":
        return self

    def __exit__(self, kind, error, _trace) -> bool:
        if type(error) is not InvalidAnalysis or error.pointer is None:
            return False
        self.found.extend(error.errors)
        if len(self.found) >= MAX_STRUCTURAL_ERRORS:
            self.finish()
        return True

    def finish(self) -> None:
        if self.found:
            first, *others = self.found[:MAX_STRUCTURAL_ERRORS]
            raise InvalidAnalysis(first.message, pointer=first.pointer, expected=first.expected,
                                  also=tuple(others)) from None


def _require(condition: bool, message: str, *, pointer: str | None = None,
             expected: str | None = None, code: str | None = None) -> None:
    if not condition:
        raise InvalidAnalysis(message, pointer=pointer, expected=expected, code=code)


def key_token(key: str) -> str:
    """Stable placeholder for a request key that the contract does not define."""
    return "<key:" + hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()[:8] + ">"


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def _digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


NONBLANK = "a non-blank string"
DIGEST_FORM = "a string like sha256:<64 lowercase hex digits>"


def _nonempty(value: object, label: str, pointer: str | None = None) -> str:
    _require(type(value) is str and bool(value.strip()), f"invalid {label}",
             pointer=pointer, expected=NONBLANK)
    return value


def _is(value: object, names: set[str]) -> bool:
    """Whether ``value`` is one of ``names``. A subclass of ``str`` can say that it is equal, so it is none of them."""
    return type(value) is str and value in names


def exact_keys(value: dict, required: set[str], message: str, pointer: str) -> None:
    """Require exactly the named properties; report missing names and tokenized unknown keys."""
    if set(value) == required and all(type(key) is str for key in value):
        return
    missing = sorted(required - set(value))
    unknown = sorted(key_token(key) for key in value if type(key) is not str or key not in required)
    detail = []
    if missing:
        detail.append("missing " + ", ".join(missing))
    if unknown:
        detail.append("unknown " + ", ".join(unknown))
    raise InvalidAnalysis(message, pointer=pointer, expected=(
        "an object with exactly the properties " + ", ".join(sorted(required))
        + " (" + "; ".join(detail) + ")"))


AIM_FORMS = ("an AIM record (an object with aimVersion 0.2.0-draft), a nonempty array of AIM records, or an analysis "
             "input envelope (an object with analysisInputVersion " + REPORT_VERSION + ")")
ENVELOPE_FIELDS = {"analysisInputVersion", "source", "operations"}


def _records(value: object) -> tuple[list[dict], str]:
    """The records of a request and its source kind; a refusal names the place and the accepted form.

    An object is read as an envelope when it has ``analysisInputVersion``, or ``operations``
    or ``source`` and no ``aimVersion``; as one record when it has ``aimVersion``. Text is
    refused, and text that holds a JSON object or array is told so. Nothing of the request is
    repeated: a string is parsed only to tell those two apart.
    """
    source_kind = "aim"
    where = ""
    errors = _Structural()
    if isinstance(value, str):
        try:
            holds = value.lstrip()[:1] in ("{", "[") and isinstance(json.loads(value), (dict, list))
        except (ValueError, RecursionError):
            holds = False
        _require(not holds, "the AIM request is a string that holds JSON", pointer="",
                 expected="the JSON value itself, an object or an array, and not a string that holds it")
        _require(False, "the AIM request is a string", pointer="", expected=AIM_FORMS + ", and not a string")
    if isinstance(value, dict) and "aimVersion" not in value and ENVELOPE_FIELDS & set(value):
        with errors:
            exact_keys(value, ENVELOPE_FIELDS, "invalid analysis input envelope", "")
        with errors:
            _require(_is(value.get("analysisInputVersion", REPORT_VERSION), {REPORT_VERSION}),
                     "unsupported analysis input version", pointer="/analysisInputVersion",
                     expected="the constant " + REPORT_VERSION)
        source = value.get("source", {"kind": "aim", "description": "absent"})
        with errors:
            _require(isinstance(source, dict), "invalid source description",
                     pointer="/source", expected="an object with exactly the properties description, kind")
            exact_keys(source, {"kind", "description"}, "invalid source description", "/source")
            source_kind = _nonempty(source.get("kind"), "source kind", "/source/kind")
            _nonempty(source.get("description"), "source description", "/source/description")
        if "operations" not in value:
            errors.finish()
        value = value["operations"]
        where = "/operations"
    elif isinstance(value, dict) and "aimVersion" in value:
        value = [value]
    with errors:
        _require(isinstance(value, list) and value, "expected AIM record or nonempty AIM array",
                 pointer=where, expected=AIM_FORMS if not where else "a nonempty array of AIM records")
        for index, item in enumerate(value):
            with errors:
                _require(isinstance(item, dict), "AIM records must be objects",
                         pointer=f"{where}/{index}", expected="an AIM record object")
    errors.finish()
    return list(value), source_kind


def _bases(value: object, count: int) -> list[str]:
    """JSON Pointer of each record inside the request, for the request form ``_records`` accepted."""
    if isinstance(value, dict) and "aimVersion" not in value:
        return [f"/operations/{index}" for index in range(count)]
    if isinstance(value, dict):
        return [""]
    return [f"/{index}" for index in range(count)]


EFFECT_FORM = "an object with exactly the properties kind, resource"
EFFECTS_FORM = "an array of objects {kind, resource}"
RECORD_FIELDS = {
    "aimVersion", "instanceId", "attemptId", "definition", "inputDigest",
    "dependencies", "readVersions", "effects", "evidence",
}


def _validate_record(record: dict, base: str = "", errors: _Structural | None = None) -> None:
    """Check one record. With ``errors`` the structural refusals of its fields are kept there, one
    for each field at most; without it they are raised together when the record has been read."""
    own = _Structural() if errors is None else errors
    before = len(own.found)
    with own:
        exact_keys(record, RECORD_FIELDS, "AIM record fields do not match 0.2.0-draft", base)
    if len(own.found) == before:  # the fields are all there, so each can be read
        with own:
            _require(_is(record["aimVersion"], {"0.2.0-draft"}), "unsupported AIM version",
                     pointer=f"{base}/aimVersion", expected="the constant 0.2.0-draft")
        with own:
            _nonempty(record["instanceId"], "instanceId", f"{base}/instanceId")
        with own:
            _nonempty(record["attemptId"], "attemptId", f"{base}/attemptId")
        for check in (_check_definition, _check_input_digest, _check_dependencies, _check_read_versions,
                      _check_effects, _check_evidence):
            with own:
                check(record, base)
    elif "effects" not in record:  # the list of the fields does not say what an effect looks like
        with own:
            _require(False, "missing effects", pointer=f"{base}/effects",
                     expected="an object with coverage, and declared, inferred and observed, each " + EFFECTS_FORM)
    if errors is None:
        own.finish()


def _check_definition(record: dict, base: str) -> None:
    definition = record["definition"]
    _require(isinstance(definition, dict), "invalid definition", pointer=f"{base}/definition",
             expected="an object with exactly the properties digest, id")
    exact_keys(definition, {"id", "digest"}, "invalid definition", f"{base}/definition")
    _nonempty(definition["id"], "definition id", f"{base}/definition/id")
    _require(type(definition["digest"]) is str and DIGEST.fullmatch(definition["digest"]),
             "invalid definition digest", pointer=f"{base}/definition/digest", expected=DIGEST_FORM)


def _check_input_digest(record: dict, base: str) -> None:
    _require(type(record["inputDigest"]) is str and DIGEST.fullmatch(record["inputDigest"]),
             "invalid input digest", pointer=f"{base}/inputDigest", expected=DIGEST_FORM)


def _check_dependencies(record: dict, base: str) -> None:
    dependencies = record["dependencies"]
    _require(isinstance(dependencies, list), "dependencies must be an array",
             pointer=f"{base}/dependencies", expected="an array of nonempty strings")
    for index, item in enumerate(dependencies):
        _require(type(item) is str and item, "invalid dependency",
                 pointer=f"{base}/dependencies/{index}", expected="a nonempty string")
    _require(len(dependencies) == len(set(dependencies)), "duplicate dependency",
             pointer=f"{base}/dependencies", expected="an array of unique strings")


def _check_read_versions(record: dict, base: str) -> None:
    versions = record["readVersions"]
    _require(isinstance(versions, dict), "readVersions must be an object",
             pointer=f"{base}/readVersions", expected="an object mapping resource names to integers >= 0")
    for resource, version in versions.items():
        _require(type(resource) is str and bool(resource.strip()), "invalid version resource",
                 pointer=f"{base}/readVersions", expected="non-blank resource names as property names")
        _require(type(version) is int and version >= 0, "invalid read version",
                 pointer=f"{base}/readVersions/{key_token(resource)}", expected="an integer >= 0")


def _check_effects(record: dict, base: str) -> None:
    effects = record["effects"]
    _require(isinstance(effects, dict) and bool(effects), "invalid effects", pointer=f"{base}/effects",
             expected="an object with exactly the properties coverage, declared, inferred, observed; each of the "
                      "last three is " + EFFECTS_FORM)
    exact_keys(effects, {"declared", "inferred", "observed", "coverage"}, "invalid effects", f"{base}/effects")
    for channel in ("declared", "inferred", "observed"):
        _require(isinstance(effects[channel], list), f"{channel} effects must be an array",
                 pointer=f"{base}/effects/{channel}", expected=EFFECTS_FORM)
        for index, effect in enumerate(effects[channel]):
            where = f"{base}/effects/{channel}/{index}"
            _require(isinstance(effect, dict), "invalid effect", pointer=where, expected=EFFECT_FORM)
            exact_keys(effect, {"kind", "resource"}, "invalid effect", where)
            _require(_is(effect["kind"], EFFECT_KINDS), "unsupported effect kind", pointer=f"{where}/kind",
                     expected="one of " + ", ".join(sorted(EFFECT_KINDS)))
            _nonempty(effect["resource"], "effect resource", f"{where}/resource")
    coverage = effects["coverage"]
    _require(isinstance(coverage, dict), "invalid coverage", pointer=f"{base}/effects/coverage",
             expected="an object with exactly the properties domain, method, status")
    exact_keys(coverage, {"status", "domain", "method"}, "invalid coverage", f"{base}/effects/coverage")
    _require(_is(coverage["status"], {"complete", "partial", "unknown"}), "invalid coverage status",
             pointer=f"{base}/effects/coverage/status", expected="one of complete, partial, unknown")
    _nonempty(coverage["domain"], "coverage domain", f"{base}/effects/coverage/domain")
    _nonempty(coverage["method"], "coverage method", f"{base}/effects/coverage/method")


def _check_evidence(record: dict, base: str) -> None:
    _require(isinstance(record["evidence"], list) and record["evidence"],
             "evidence must be a nonempty array", pointer=f"{base}/evidence",
             expected="a nonempty array of evidence items")


def _validate_batch(records: list[dict], bases: list[str] | None = None) -> None:
    bases = bases or [f"/{index}" for index in range(len(records))]
    errors = _Structural()
    for record, base in zip(records, bases):
        _validate_record(record, base, errors)
    errors.finish()
    identifiers = [record["instanceId"] for record in records]
    attempts = [record["attemptId"] for record in records]
    _require(len(identifiers) == len(set(identifiers)), "duplicate instance ID", code="duplicate-instance-id")
    _require(len(attempts) == len(set(attempts)), "duplicate attempt ID", code="duplicate-attempt-id")
    known = set(identifiers)
    for record in records:
        _require(set(record["dependencies"]) <= known, "unknown dependency", code="unknown-dependency")
        _require(record["instanceId"] not in record["dependencies"], "self dependency", code="self-dependency")
    completed: set[str] = set()
    while len(completed) < len(records):
        ready = {
            record["instanceId"] for record in records
            if set(record["dependencies"]) <= completed
        } - completed
        _require(bool(ready), "cyclic dependencies", code="cyclic-dependencies")
        completed.update(ready)


def _effect_map(record: dict) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for channel in ("declared", "inferred", "observed"):
        for effect in record["effects"][channel]:
            result.setdefault(effect["resource"], set()).add(effect["kind"])
    return result


class _Footprint(dict):
    """Resource to effect kinds for one operation, with the index built on first comparison."""

    __slots__ = ("index",)


def _footprints(record: dict) -> dict[str, _Footprint]:
    """The footprints one record is compared on.

    ``effects`` is every resource with its kinds, ``writes`` the resources with a write-like
    effect, and ``versions`` a read of every resource named in ``readVersions``.
    """
    effects = _effect_map(record)
    return {
        "effects": _Footprint(effects),
        "writes": _Footprint({resource: kinds for resource, kinds in effects.items() if kinds & WRITE_LIKE}),
        "versions": _Footprint({resource: {"read"} for resource in record["readVersions"]}),
    }


def _nothing() -> None:
    """The ``check`` of a caller that sets no time limit; see ``analyze``."""


def _counted(group: dict, written: bool) -> dict:
    group["count"] += 1
    group["written"] += written
    return group


def _index(effects: dict[str, set[str]], check=_nothing) -> dict:
    """Group resources by scheme, scope and root so a pair of footprints needs no pair-by-pair scan.

    ``{scheme: {count, written, unclear: [(resource, cause, written)], clear: {count, written},
    scopes: {scope: {count, written, roots: {absolute: {count, written, paths, ends, spelled, plain}}}},
    literal: {paths, ends}, veiled: {scheme: written}}}``.
    ``paths`` maps the folded path (``footprint_overlap._fold_path``, the same form ``compare``
    uses, so it can be shorter or longer than the segments) to its entries ``(resource, segments,
    written)`` and ``ends`` maps the last mark of a folded path (``_marks``) to the paths that end on it.
    ``spelled`` maps the mark of each directory of a path, with the folded name by which the path
    goes on from it (``footprint_overlap._first_names``), to the segments that spell that name there in
    another way than the folded name itself, and whether a path through each is written. ``plain``
    holds the hash of such a key where a path spells the name as it folds, apart for the paths
    that are written. Two spellings under one key are rule 8 of ``compare`` (``_respelled``).
    No prefix of a path is stored, so the index grows with the length of the resources.

    ``literal`` holds the resources like ``file:`` with no ``//`` under the segments ``compare`` reads
    them by (``footprint_overlap._literal``); they are in ``unclear`` too. ``veiled`` names the
    schemes that plain paths show behind a mark (``footprint_overlap._veiled``), each with
    whether one of those paths is written.
    """
    index = getattr(effects, "index", None)
    if index is not None:
        return index
    index = {}
    for resource, kinds in effects.items():
        check()
        scheme, scope, absolute, segments, cause = _parse(resource)
        written = bool(kinds & WRITE_LIKE)
        group = _counted(index.setdefault(scheme, {"count": 0, "written": 0, "unclear": [],
                                                   "clear": {"count": 0, "written": 0}, "scopes": {},
                                                   "literal": {"paths": {}, "ends": {}}, "veiled": {}}), written)
        veiled = _veiled(resource) if scheme is None else None
        if veiled:
            group["veiled"][veiled] = group["veiled"].get(veiled, False) or written
        if cause:
            group["unclear"].append((resource, cause, written))
            names = _literal(resource) if cause == "scheme" else None
            if names:
                _place(group["literal"], tuple(names), (resource, tuple(names), written))
            continue
        _counted(group["clear"], written)
        scoped = _counted(group["scopes"].setdefault(scope, {"count": 0, "written": 0, "roots": {}}), written)
        root = _counted(scoped["roots"].setdefault(absolute, {"count": 0, "written": 0, "paths": {}, "ends": {},
                                                             "spelled": {}, "plain": (set(), set())}), written)
        _place(root, tuple(_fold_path(segments)), (resource, tuple(segments), written))
        for segment, mark, name in zip(segments, _marks(tuple(segments)), _first_names(segments)):
            if name == segment:  # the usual case costs one number
                root["plain"][written].add(hash((mark, name)))
            elif name is not None:
                spellings = root["spelled"].setdefault((mark, name), {})
                spellings[segment] = spellings.get(segment, False) or written
    if isinstance(effects, _Footprint):
        effects.index = index
    return index


def _place(root: dict, folded: tuple[str, ...], entry: tuple) -> None:
    """Add one entry to ``paths`` and ``ends`` of ``root`` under its folded path."""
    if folded not in root["paths"]:
        root["ends"].setdefault(deque(_marks(folded), maxlen=1)[0], []).append(folded)
    root["paths"].setdefault(folded, []).append(entry)


def _facing(mine: dict, theirs: dict, check=_nothing):
    """``(entries of mine, entries of theirs)`` for every two paths where one is a prefix of the other.

    Theirs at or above each of mine, then mine strictly above each of theirs: both walks follow
    one path down.
    """
    for folded, entries in mine["paths"].items():
        check()
        if above := _above(theirs, folded):
            yield entries, above
    for folded, entries in theirs["paths"].items():
        check()
        if above := _above(mine, folded, proper=True):
            yield above, entries


def _by_segments(entries: list) -> dict[tuple[str, ...], list]:
    """Exact segments to the resources spelled with them and to how many of those are written."""
    found: dict[tuple[str, ...], list] = {}
    for resource, segments, write in entries:
        group = found.setdefault(segments, [[], 0])
        group[0].append(resource)
        group[1] += write
    return found


def _written_pairs(one: int, one_written: int, other: int, other_written: int) -> int:
    """How many pairs of two groups have a written side."""
    return one * other - (one - one_written) * (other - other_written)


def _decided(entries: list, candidates: list) -> tuple[set[str], bool, bool]:
    """What the exact segments say of entries whose folded paths overlap.

    The resources of every pair of which one path is a prefix of the other, whether such a pair is
    written, and whether a pair that is none is written. The pairs are counted and not visited:
    thousands of names can differ only in letter case.
    """
    one, other = _by_segments(entries), _by_segments(candidates)
    shared: set[str] = set()
    joined = 0
    for shorter, longer, proper in ((other, one, False), (one, other, True)):
        lengths = sorted({len(segments) for segments in shorter})
        for segments, (resources, written) in longer.items():
            for length in lengths:
                if length > len(segments) or proper and length == len(segments):
                    break
                above = shorter.get(segments[:length])
                if above is not None:
                    shared.update(resources, above[0])
                    joined += _written_pairs(len(resources), written, len(above[0]), above[1])
    every = _written_pairs(len(entries), sum(write for _, _, write in entries),
                           len(candidates), sum(write for _, _, write in candidates))
    return shared, joined > 0, every > joined


def _respelled(mine: dict, theirs: dict) -> bool:
    """Whether a path of each root leaves a directory they share by one folded name in two spellings,
    with one of the two paths written (rule 8 of ``footprint_overlap.compare``)."""
    for one, other in ((mine, theirs), (theirs, mine)):
        for key, spellings in one["spelled"].items():
            if hash(key) in other["plain"][True] or hash(key) in other["plain"][False] and any(spellings.values()):
                return True
    few, many = sorted((mine["spelled"], theirs["spelled"]), key=len)
    # A written spelling and one of the other root that is not the same.
    return any(write and len(others) > (segment in others)
               for key, spellings in few.items() if key in many
               for these, others in ((spellings, many[key]), (many[key], spellings))
               for segment, write in these.items())


def _marks(folded: tuple[str, ...]):
    """A running hash of every prefix of a folded path, from the empty prefix to the whole path."""
    mark = 0
    yield mark
    for segment in folded:
        mark = hash((mark, segment))
        yield mark


def _above(root: dict, folded: tuple[str, ...], proper: bool = False) -> list:
    """Entries of ``root`` whose folded path is a prefix of ``folded``; with ``proper``, never ``folded`` itself."""
    found = []
    for length, mark in enumerate(_marks(folded)):
        if proper and length == len(folded):
            break
        for candidate in root["ends"].get(mark, ()):
            # The mark only finds the candidate; equal segments decide.
            if candidate == folded[:length]:
                found.extend(root["paths"][candidate])
    return found


def footprint_overlaps(left: dict[str, set[str]], right: dict[str, set[str]],
                       check=_nothing) -> tuple[list[str], bool, list[str]]:
    """Compare two footprints, each a mapping of resource to effect kinds.

    Returns ``(shared, written, causes)``. ``shared`` is the sorted resources of both sides that
    ``footprint_overlap.compare`` calls a conflict with a resource of the other side, in every
    spelling given. ``written`` is true when one such pair has a write-like effect on either
    resource. ``causes`` lists, in the order of ``footprint_overlap.UNKNOWN_CAUSES``, the cause of
    every pair that ``compare`` calls unknown and that has a write-like effect on either resource.

    The result equals a scan of every pair with ``compare``; the index only avoids the scan.
    """
    one, other = _index(left, check), _index(right, check)
    shared, causes, written = set(), set(), False
    for resource in left.keys() & right.keys():
        # Identical strings conflict whatever they contain.
        shared.add(resource)
        written = written or bool((left[resource] | right[resource]) & WRITE_LIKE)
    for scheme, mine in one.items():
        if scheme in PATH_SCHEMES and any(
                name != scheme and name in other and (mine["written"] or other[name]["written"])
                for name in PATH_SCHEMES):
            causes.add("scheme")
        theirs = other.get(scheme)
        if theirs is None:
            continue
        doubtful = Counter((cause, write) for _, cause, write in theirs["unclear"])
        # Two resources like ``file:`` with no ``//`` that both readings join are a conflict: the
        # equal segments decide here, and the same string is among them.
        joined = {}
        for entries, candidates in _facing(mine["literal"], theirs["literal"], check):
            for resource, _, write in entries:
                for candidate, _, candidate_write in candidates:
                    shared.update((resource, candidate))
                    written = written or write or candidate_write
                    joined.setdefault(resource, Counter())[("scheme", candidate_write)] += 1
        for resource, cause, write in mine["unclear"]:
            if theirs["clear"]["count"] and (write or theirs["clear"]["written"]):
                causes.add(cause)
            # Two ambiguous resources: the cause that comes first, as in ``compare``. A conflict
            # on the other side, the same string or a joined one, is not a doubt.
            same = right.get(resource)
            conflicts = joined.get(resource) or ({(cause, bool(same & WRITE_LIKE)): 1} if same is not None else {})
            for (facing, facing_write), count in doubtful.items():
                if (write or facing_write) and count > conflicts.get((facing, facing_write), 0):
                    causes.add(min(cause, facing, key=UNKNOWN_CAUSES.index))
        if mine["clear"]["count"]:
            causes.update(cause for _, cause, write in theirs["unclear"] if write or mine["clear"]["written"])
        for scope, scoped in mine["scopes"].items():
            match = theirs["scopes"].get(scope)
            rest = theirs["clear"]["count"] - (match["count"] if match else 0)
            rest_written = theirs["clear"]["written"] - (match["written"] if match else 0)
            if rest and (scoped["written"] or rest_written):
                causes.add("authority")
            for absolute, root in scoped["roots"].items() if match else ():
                opposite = match["roots"].get(not absolute)
                if opposite and (root["written"] or opposite["written"]):
                    causes.add("absolute-path")
                facing = match["roots"].get(absolute)
                if not facing:
                    continue
                # Two paths overlap when one is a prefix of the other.
                for entries, candidates in _facing(root, facing, check):
                    # Folded segments overlap here; the exact ones decide conflict or doubt.
                    resources, conflict, doubt = _decided(entries, candidates)
                    shared |= resources
                    written = written or conflict
                    if doubt:
                        causes.add("case-or-unicode")
                if "case-or-unicode" not in causes and _respelled(root, facing):
                    causes.add("case-or-unicode")
    for mine, theirs in ((one, other), (other, one)):
        # A plain path that shows a scheme behind a mark, against the resources of that scheme.
        for scheme, write in mine.get(None, {"veiled": {}})["veiled"].items():
            if scheme in theirs and scheme not in PATH_SCHEMES and (write or theirs[scheme]["written"]):
                causes.add("scheme")
    return sorted(shared), written, [cause for cause in UNKNOWN_CAUSES if cause in causes]


def _ancestors(records: list[dict]) -> dict[str, set[str]]:
    direct = {record["instanceId"]: set(record["dependencies"]) for record in records}
    result = {identifier: set(items) for identifier, items in direct.items()}
    changed = True
    while changed:
        changed = False
        for identifier in result:
            expanded = result[identifier] | {
                ancestor for item in list(result[identifier]) for ancestor in result[item]
            }
            if expanded != result[identifier]:
                result[identifier] = expanded
                changed = True
    return result


DECLARED_NOT_OBSERVED = "declared-not-observed"


def _only_declared(record: dict) -> bool:
    """True when every evidence item of the record has method ``declared``."""
    evidence = record.get("evidence")
    return bool(evidence) and all(isinstance(item, dict) and _is(item.get("method"), {"declared"}) for item in evidence)


def _interaction(left: dict, right: dict, ancestors: dict[str, set[str]],
                 footprints: dict[str, dict[str, _Footprint]] | None = None, observed: bool = False,
                 check=_nothing) -> dict:
    """Classify one pair. ``footprints`` holds each record's footprints by ``instanceId`` so a batch
    indexes them once; ``observed`` is true when the caller observed the records' effects."""
    left_id, right_id = left["instanceId"], right["instanceId"]
    left_effects, right_effects = _effect_map(left), _effect_map(right)
    mine, theirs = ((footprints or {}).get(name) or _footprints(record)
                    for name, record in ((left_id, left), (right_id, right)))
    shared, shared_write, undecided = footprint_overlaps(mine["effects"], theirs["effects"], check)
    for versions, writes in ((mine["versions"], theirs["writes"]), (theirs["versions"], mine["writes"])):
        if versions and writes:
            # A read version is a read: it conflicts with a write of the same path by the other operation.
            read, _, doubts = footprint_overlaps(versions, writes, check)
            shared = sorted({*shared, *read})
            shared_write = shared_write or bool(read)
            undecided = [cause for cause in UNKNOWN_CAUSES if cause in {*undecided, *doubts}]
    all_kinds = {kind for kinds in (*left_effects.values(), *right_effects.values()) for kind in kinds}
    coverage = {left["effects"]["coverage"]["status"], right["effects"]["coverage"]["status"]}
    reasons: list[str] = []
    constraints: list[str] = []

    if left_id in ancestors[right_id] or right_id in ancestors[left_id]:
        classification = "ordered"
        reasons.append(DEPENDENCY_ORDER)
        constraints.append("preserve-dependency-order")
    elif shared_write:
        classification = "conflicting"
        reasons.append(OVERLAPPING_WRITE)
        constraints.append("serialize-or-isolate")
    elif coverage != {"complete"}:
        classification = "unknown"
        reasons.append(PARTIAL_COVERAGE)
        constraints.append("serialize-unless-stronger-evidence")
    elif all_kinds & EXTERNAL_OR_TRANSFORMING:
        classification = "unknown"
        reasons.append(EXTERNAL_EFFECT)
        constraints.append("serialize-unless-stronger-evidence")
    elif not observed and not (left_effects and right_effects):
        classification = "unknown"
        reasons.append(NO_EFFECTS)
        constraints.append("serialize-unless-stronger-evidence")
    elif undecided:
        classification = "unknown"
        reasons.extend(UNDECIDED_PATH[cause] for cause in undecided)
        constraints.append("serialize-unless-stronger-evidence")
    else:
        classification = "independent-candidate"
        reasons.append(PATHS_NO_WRITE_CONFLICT if shared else PATHS_DISJOINT)
        constraints.append("requires-execution-contract-before-parallelism")

    if left["readVersions"] or right["readVersions"]:
        constraints.append("validate-read-versions-at-use")
        reasons.append(READ_VERSION)

    interaction = {
        "left": left_id,
        "right": right_id,
        "classification": classification,
        "sharedResources": shared,
        "reasons": reasons,
        "constraints": sorted(set(constraints)),
        "evidence": {
            "method": EVIDENCE_METHODS[RULE_SET],
            "assuranceClass": 1 if classification == "independent-candidate" else 0,
            "coverage": sorted(coverage),
            "ruleSet": RULE_SET,
        },
    }
    if classification == "independent-candidate" and not observed and _only_declared(left) and _only_declared(right):
        # SPEC-069 REQ-015 / D7: completeness here is the producer's declaration, not an observation.
        interaction["completenessBasis"] = DECLARED_NOT_OBSERVED
    return interaction


def analyze(value: object, *, observed: bool = False, check=_nothing) -> dict:
    """Analyze AIM records and return a deterministic, non-authorizing report.

    ``observed`` says that the records are observations of what each operation did, so one with
    no effect is a fact and not a missing declaration. Only code can say so: nothing in ``value``,
    its ``source.kind`` included, sets it. Without it an operation with no effect is ``unknown``.

    ``check`` is called again and again while the paths are compared; what it raises, for a call
    that was cancelled or whose time is over, ends the analysis.
    """
    records, source_kind = _records(value)
    _validate_batch(records, _bases(value, len(records)))
    records = sorted(records, key=lambda item: item["instanceId"])
    ancestors = _ancestors(records)
    footprints = {record["instanceId"]: _footprints(record) for record in records}
    interactions = [
        _interaction(left, right, ancestors, footprints, observed, check)
        for left, right in combinations(records, 2)
    ]
    counts = Counter(item["classification"] for item in interactions)
    uncertainty = []
    if any(record["effects"]["coverage"]["status"] != "complete" for record in records):
        uncertainty.append("At least one operation lacks complete effect coverage.")
    if any(_effect_map(record) == {} for record in records):
        # The same words as the reason of such a pair.
        uncertainty.append(NO_EFFECTS)
    if any(
        kind in EXTERNAL_OR_TRANSFORMING
        for record in records for kinds in _effect_map(record).values() for kind in kinds
    ):
        uncertainty.append("External or transforming effects require adapter-specific contracts.")
    report = {
        "reportVersion": REPORT_VERSION,
        "analysisId": "",
        "inputDigest": _digest(records),
        "sourceKind": source_kind,
        "analyzer": {
            "name": "agent-braid",
            "version": ANALYZER_VERSION,
            "ruleSet": RULE_SET,
        },
        "operations": [
            {
                "instanceId": record["instanceId"],
                "attemptId": record["attemptId"],
                "dependencies": sorted(record["dependencies"]),
                "coverage": record["effects"]["coverage"],
                "resources": sorted(_effect_map(record)),
            }
            for record in records
        ],
        "interactions": interactions,
        "summary": {
            "operationCount": len(records),
            "pairCount": len(interactions),
            "classifications": {
                name: counts.get(name, 0)
                for name in ("independent-candidate", "ordered", "conflicting", "unknown")
            },
        },
        "uncertainty": uncertainty,
        "limits": [
            "Resource paths are compared as text: equal paths and a path inside another overlap; "
            "symbolic links, other aliases and semantic dependencies are not inferred.",
            "A candidate establishes no concurrent-execution refinement, authorization, or task correctness.",
            "The analyzer does not execute agents, tools, Git operations, or external effects.",
        ],
        "executionAuthorization": False,
    }
    report["analysisId"] = _digest({**report, "analysisId": None})
    return report


def render_text(report: dict) -> str:
    lines = [
        f"Agent Braid analysis {report['analysisId']}",
        f"Operations: {report['summary']['operationCount']}  Pairs: {report['summary']['pairCount']}",
    ]
    for item in report["interactions"]:
        lines.append(f"{item['left']} / {item['right']}: {item['classification']}")
        for reason in item["reasons"]:
            lines.append(f"  - {reason}")
        lines.append("  constraints: " + ", ".join(item["constraints"]))
        if item.get("completenessBasis"):
            lines.append("  completeness: declared by the producer, not observed")
    if report["uncertainty"]:
        lines.append("Uncertainty:")
        lines.extend(f"  - {item}" for item in report["uncertainty"])
    lines.append("Execution authorization: false")
    return "\n".join(lines) + "\n"



def analyze_with_advice(value: object, *, advice_request_bytes: bytes,
                        expected_context_digest: str, expected_registry_digest: str,
                        cancellation=None) -> tuple[dict, object]:
    """Opt-in sidecar; preserve the complete legacy report and analysis budget.

    The analyzer-choice packet is metadata only. It cannot select a different
    analyzer, prune operations or change the report's shape or digest.
    """
    from agent_braid.system_one_advisors import advise_bound_stage
    records, _ = _records(value)
    report = analyze(value)
    advice = advise_bound_stage(advice_request_bytes,
        expected_context_digest=expected_context_digest,
        expected_registry_digest=expected_registry_digest,
        stage='analyzer-choice', population_ids=[r['instanceId'] for r in records],
        operations=records, cancellation=cancellation)
    return report, advice
