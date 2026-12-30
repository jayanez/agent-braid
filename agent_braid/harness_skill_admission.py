# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 G5 deterministic skill admission and G6 context-threshold checkpoints.

Offline, standard library only, no clock, file, network, host or model. Every result
carries ``executionAuthorization`` false.

G5 ``admit_skill`` admits at most one skill for a request, and only when its exact
``fractions.Fraction`` BM25 score clears ``FLOOR``, at least ``MIN_TERMS`` distinct
request terms match it, and it leads the runner-up by ``MARGIN`` (the runner-up scores 0
when there is one skill). Otherwise it abstains with a fixed reason. Scores are exact
rationals; the inverse document frequency is the rational
``(N - n + 1/2) / (n + 1/2) + 1`` (a monotone, log-free stand-in, because a logarithm is
not exactly representable). The constants are a regression pin on the synthetic corpus
``tests/fixtures/spec092-skill-admission.json``, not a measure of accuracy: a lexical
match abstains on paraphrase, and abstaining is the safe outcome.

G6 ``context_checkpoint`` emits at most one record when usage first reaches 90 % and at
most one when it first reaches 96 %; ``checkpoint_proposal`` turns a record into an
``ExperienceStore`` proposal of kind ``inconclusive``, which ``ExperienceStore.add``
leaves quarantined. The proposal is bound to no real source, host, tool set or policy
(placeholder hashes), so ``ExperienceStore.query`` never serves it.

Adapted in idea only from the BM25 admission gate and context-threshold hooks of
everything-claude-code (MIT); no code is copied.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import re
from typing import Any

from .system_one import digest

ADMISSION_FORMAT = "braid-harness-skill-admission/v0.1"
CHECKPOINT_FORMAT = "braid-harness-checkpoint/v0.1"
MAX_SKILLS = 64
MAX_REQUEST_CHARS = 4096
MAX_FIELD_CHARS = 2048
MAX_COUNT = 1 << 40
K1 = Fraction(6, 5)
B = Fraction(3, 4)
FLOOR = Fraction(10)
MIN_TERMS = 2
MARGIN = Fraction(3)
THRESHOLDS = (("0.90", 90), ("0.96", 96))
STOP_WORDS = frozenset(
    "the and for with from that this these those are was were been being have has had not but "
    "you your our their its any all can could should would will shall may might must into onto "
    "over under about after before then than also use used using when where which while what who "
    "how why please need want make let get got via per out off one two".split())
_WORD = re.compile(r"[a-z]{3,}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")


class AdmissionError(ValueError):
    """A refused input with a fixed reason code."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise AdmissionError(reason)


def tokens(text: str) -> list[str]:
    """Lowercase ASCII words of 3+ letters minus the fixed stop list; other characters split."""
    ascii_only = "".join(c if c.isascii() else " " for c in text.lower())
    return [w for w in _WORD.findall(ascii_only) if w not in STOP_WORDS]


def _ratio(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _result(outcome: str, score: Fraction, runner_up: Fraction, *, skill: str | None = None,
            reason: str | None = None) -> dict:
    out: dict[str, Any] = {"format": ADMISSION_FORMAT, "outcome": outcome, "score": _ratio(score),
                           "runnerUp": _ratio(runner_up), "executionAuthorization": False}
    if skill is not None:
        out["skill"] = skill
    if reason is not None:
        out["reason"] = reason
    return out


def _scores(query: list[str], docs: list[list[str]]) -> tuple[list[Fraction], list[int]]:
    count = len(docs)
    total = sum(len(d) for d in docs)
    scores = [Fraction(0)] * count
    matched = [0] * count
    if total == 0:
        return scores, matched
    avg = Fraction(total, count)
    for term in sorted(set(query)):
        df = sum(1 for d in docs if term in d)
        if df == 0:
            continue
        idf = Fraction(2 * (count - df) + 1, 2 * df + 1) + 1
        for i, doc in enumerate(docs):
            tf = doc.count(term)
            if tf == 0:
                continue
            matched[i] += 1
            norm = tf + K1 * (1 - B + B * Fraction(len(doc)) / avg)
            scores[i] += idf * tf * (K1 + 1) / norm
    return scores, matched


def admit_skill(request: str, skills: Sequence[Mapping[str, str]]) -> dict:
    """Admit at most one skill by exact BM25, or abstain with a fixed reason."""
    _require(type(request) is str and len(request) <= MAX_REQUEST_CHARS, "invalid-request")
    _require(isinstance(skills, Sequence) and not isinstance(skills, (str, bytes)), "invalid-skills")
    _require(len(skills) <= MAX_SKILLS, "too-many-skills")
    names: list[str] = []
    docs: list[list[str]] = []
    for skill in skills:
        _require(isinstance(skill, Mapping) and set(skill) == {"name", "description"}, "invalid-skills")
        name, description = skill["name"], skill["description"]
        _require(type(name) is str and _NAME.fullmatch(name) is not None
                 and type(description) is str and len(description) <= MAX_FIELD_CHARS, "invalid-skills")
        names.append(name)
        docs.append(tokens(name.replace("-", " ").replace("_", " ")) + tokens(description))
    _require(len(set(names)) == len(names), "duplicate-skill")
    if not docs:
        return _result("abstained", Fraction(0), Fraction(0), reason="no-skills")
    scores, matched = _scores(tokens(request), docs)
    order = sorted(range(len(docs)), key=lambda i: (-scores[i], names[i]))
    top = order[0]
    runner = scores[order[1]] if len(order) > 1 else Fraction(0)
    best = scores[top]
    if matched[top] < MIN_TERMS:
        return _result("abstained", best, runner, reason="too-few-terms")
    if best < FLOOR:
        return _result("abstained", best, runner, reason="below-floor")
    if best - runner < MARGIN:
        return _result("abstained", best, runner, reason="near-tie")
    return _result("admitted", best, runner, skill=names[top])


# --- G6 context-threshold checkpoints -----------------------------------------------


@dataclass(frozen=True)
class CheckpointState:
    """Caller-held, immutable record of the thresholds already fired in this session."""

    fired: tuple[str, ...] = ()


def _count(value: Any) -> bool:
    return type(value) is int and 0 <= value < MAX_COUNT


def context_checkpoint(state: CheckpointState, used: int, window: int) -> tuple[CheckpointState, dict | None]:
    """Return the new state and a record when a threshold is first reached.

    A jump past both thresholds emits one record for the higher one and marks both fired.
    Usage falling back below a threshold never re-arms it.
    """
    _require(type(state) is CheckpointState and all(f in dict(THRESHOLDS) for f in state.fired),
             "invalid-state")
    _require(_count(used) and _count(window) and window > 0, "invalid-usage")
    reached = [name for name, pct in THRESHOLDS if used * 100 >= window * pct]
    fresh = [name for name in reached if name not in state.fired]
    if not fresh:
        return state, None
    fired = tuple(name for name, _ in THRESHOLDS if name in reached or name in state.fired)
    record = {"format": CHECKPOINT_FORMAT, "threshold": fresh[-1], "used": used, "window": window,
              "executionAuthorization": False}
    return CheckpointState(fired), record


def _placeholder(label: str) -> str:
    return sha256(f"spec092-unbound:{label}".encode()).hexdigest()


def checkpoint_proposal(record: Mapping, entry_id: str, at: int) -> dict:
    """Build an ``ExperienceStore`` proposal (kind ``inconclusive``) from a checkpoint record."""
    _require(isinstance(record, Mapping) and set(record) == {
        "format", "threshold", "used", "window", "executionAuthorization"}, "invalid-record")
    _require(type(record["format"]) is str and type(record["threshold"]) is str, "invalid-record")
    _require(record["format"] == CHECKPOINT_FORMAT and record["threshold"] in dict(THRESHOLDS)
             and _count(record["used"]) and _count(record["window"]) and record["window"] > 0
             and record["executionAuthorization"] is False, "invalid-record")
    _require(type(entry_id) is str and _NAME.fullmatch(entry_id) is not None, "invalid-id")
    _require(type(at) is int and 0 <= at < MAX_COUNT, "invalid-time")
    percent = int(record["threshold"][2:])
    record_sha = digest(dict(record))
    return {
        "id": entry_id,
        "kind": "inconclusive",
        "cue": f"Context usage reached {percent} percent of the window",
        "lesson": (f"Observed context usage reached {percent} percent of the window, "
                   "so a checkpoint was suggested. No effect of acting on it was measured."),
        "applicability": {"domain": "context-window", "sourceSha256": _placeholder("source"),
                          "host": "unbound", "toolSetSha256": _placeholder("tools"),
                          "policySha256": _placeholder("policy")},
        "provenance": {"producer": "context-checkpoint", "sourceRecordSha256": record_sha,
                       "generatedAt": at},
        "evidence": [{"sha256": record_sha, "observedAt": at, "polarity": "supporting"}],
        "expiresAt": None,
        "revalidateAfter": None,
    }
