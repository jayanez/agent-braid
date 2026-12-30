# SPDX-License-Identifier: AGPL-3.0-only
"""Owner-moved harness promotion pointers (SPEC-085); offline, no authority.

``PointerJournal`` is one SPEC-049 T013 scope's append-only, hash-chained journal in
the ``braid-harness-pointers/v0.1`` format
(``specs/085-harness-promotion-pointers/contracts/pointer-journal.md``). Three closed
labels, ``experimental``, ``candidate`` and ``adopted``, each name one immutable
candidate hash or nothing. Their state is derived only by replaying the journal, so a
decoded journal is checked by the same rules that produced it; every operation returns
a new value.

Only a human actor moves a label: an agent or missing actor is refused
``actor-not-owner`` and an automatic-policy actor ``automatic-promotion-disabled``.
The actor is self-asserted; protection comes from the owner-merged pull request
(SPEC-085 OD-2). A move target must be the arm-C candidate of a verified SPEC-049 T003
registration. ``experimental`` needs no gate. ``candidate`` needs a fresh SPEC-083
``noninferior`` verdict bound to the replayed ``adopted`` hash (or the SPEC-049 arm-A
baseline) and to the corpus manifest read from the repository, plus the owner's
acknowledgement with the typed hard-regression count (REQ-005). ``adopted`` adds that
``candidate`` names the target and one approved same-scope T013 decision covering the
required strata with no revoked cited evidence (REQ-006). The gate hashes are bound in
the record so the T009 CI check can re-evaluate them against the base.

``save`` replaces the file atomically under an exclusive lock and refuses a journal
that does not extend the stored one, so a concurrent update is never lost; the lock
file stays beside the journal and the locking is POSIX-only. The caller supplies
ticks; nothing here reads a clock, host, model or network. A label grants nothing:
``executionAuthorization`` is false on every record and view, and no SPEC-049 T013
registry is written; ``rollback`` only reads the same-scope registry for revocations.
"""
from __future__ import annotations

from collections.abc import Mapping
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import stat
from typing import Any

from .harness_evaluation import REGISTRATION_FORMAT, Registration
from .harness_promotion import ProfileRegistry
from .harness_plain import thaw
from .system_one import InvalidDecision, MAX_BYTES, canonical, digest, freeze, parse_json

POINTER_FORMAT = "braid-harness-pointers/v0.1"
LABELS = ("experimental", "candidate", "adopted")
KINDS = ("move", "rollback")
MAX_RECORDS = 256
MAX_EVIDENCE = 16
MAX_REASON = 512
MAX_PATH = 256
MAX_TICK = 1 << 40
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
_CONTROL = re.compile(r"[\x00-\x1f\x7f\ud800-\udfff]")  # surrogates cannot encode
_RECORD_KEYS = {"seq", "previousSha256", "kind", "label", "fromSha256", "toSha256",
                "registrationSha256", "actor", "reason", "evidence", "gate", "at",
                "executionAuthorization"}


class PointerError(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise PointerError(reason)


def _hash(value: Any) -> bool:
    return type(value) is str and _HASH.fullmatch(value) is not None


def _id(value: Any) -> bool:
    return type(value) is str and _ID.fullmatch(value) is not None


def _tick(value: Any) -> bool:
    return type(value) is int and 0 <= value < MAX_TICK


def _path(value: Any) -> bool:
    return (type(value) is str and 0 < len(value) <= MAX_PATH and "\\" not in value
            and not _CONTROL.search(value)
            and all(part not in ("", ".", "..") for part in value.split("/")))


def _check_actor(actor: Any) -> None:
    _require(type(actor) is dict and set(actor) == {"kind", "id"}, "actor-not-owner")
    _require(type(actor["kind"]) is str, "actor-not-owner")
    _require(actor["kind"] != "automatic-policy", "automatic-promotion-disabled")
    _require(actor["kind"] == "human" and _id(actor["id"]), "actor-not-owner")


def _check_reason(reason: Any) -> None:
    _require(type(reason) is str and 0 < len(reason) <= MAX_REASON
             and not _CONTROL.search(reason), "invalid-reason")


def _check_evidence(evidence: Any) -> None:
    _require(type(evidence) is list and len(evidence) <= MAX_EVIDENCE
             and all(type(e) is dict and set(e) == {"path", "sha256"} and _path(e["path"])
                     and _hash(e["sha256"]) for e in evidence), "invalid-evidence")
    paths = [e["path"] for e in evidence]
    _require(paths == sorted(set(paths)), "invalid-evidence")


def _plain(value: Any, reason: str) -> Any:
    try:
        return thaw(value)
    except RecursionError:
        raise PointerError(reason) from None


def _replay(records: list) -> tuple[dict[str, str | None], dict[str, frozenset[str]]]:
    """Derive the labels and the hashes each label held, refusing any invalid record."""
    labels: dict[str, str | None] = dict.fromkeys(LABELS)
    held: dict[str, set[str]] = {label: set() for label in LABELS}
    previous, last = None, 0
    for index, r in enumerate(records):
        _require(type(r) is dict and set(r) == _RECORD_KEYS, "invalid-record")
        _require(type(r["seq"]) is int and r["kind"] in KINDS and r["label"] in LABELS
                 and (r["previousSha256"] is None or _hash(r["previousSha256"]))
                 and (r["fromSha256"] is None or _hash(r["fromSha256"]))
                 and _hash(r["toSha256"]) and _hash(r["registrationSha256"])
                 and _tick(r["at"]) and r["executionAuthorization"] is False, "invalid-record")
        try:
            _check_actor(r["actor"])
            _check_reason(r["reason"])
            _check_evidence(r["evidence"])
        except PointerError:
            raise PointerError("invalid-record") from None
        _require(_gate_shape(r["kind"], r["label"], r["gate"]), "invalid-gate")
        _require(r["seq"] == index and r["previousSha256"] == previous, "broken-chain")
        label, target = r["label"], r["toSha256"]
        _require(r["fromSha256"] == labels[label] and target != labels[label], "broken-chain")
        _require(r["kind"] == "move" or target in held[label], "broken-chain")
        _require(r["at"] >= last, "time-regression")
        labels[label], last, previous = target, r["at"], digest(r)
        held[label].add(target)
    return labels, {label: frozenset(hashes) for label, hashes in held.items()}


REGRESSION_REGISTRATION = "braid-harness-regression-registration/v0.1"
REGRESSION_REPORT = "braid-harness-regression-report/v0.1"
REGRESSION_ACK = "braid-harness-regression-acknowledgement/v0.1"
ACK_KEYS = {"format", "registrationSha256", "verdictSha256", "summarySha256",
            "hardStandingAfterConfirmation", "acknowledgedAt", "owner", "executionAuthorization"}
_CANDIDATE_GATE = {"verdictSha256", "summarySha256", "baselineSha256", "corpusSha256",
                   "hardRegressions"}


def _count(value: Any) -> bool:
    return type(value) is int and 0 <= value < MAX_TICK


def _digest(value: Any) -> str:
    """SPEC-083 ``hash``; a value that cannot be encoded refuses ``invalid-verdict``."""
    try:
        return digest(value)
    except (TypeError, ValueError, RecursionError):
        raise PointerError("invalid-verdict") from None


def _corpus_sha256(path: Any) -> str:
    """SHA-256 of the SPEC-082 corpus manifest file read from the repository (never a caller hash)."""
    _require(isinstance(path, (str, Path)), "corpus-unavailable")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise PointerError("corpus-unavailable") from None
    try:
        with os.fdopen(fd, "rb") as handle:
            _require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), "corpus-unavailable")
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise PointerError("corpus-unavailable") from None
    _require(len(raw) <= MAX_BYTES, "corpus-unavailable")
    return sha256(raw).hexdigest()


def corpus_sha256(path: Any) -> str:
    """Public read-only entry to the corpus manifest hash (SPEC-085 T008 view, T009 check)."""
    return _corpus_sha256(path)


def _strata_ok(strata: Any) -> bool:
    return (type(strata) is list and 0 < len(strata) <= MAX_EVIDENCE and all(map(_id, strata))
            and strata == sorted(set(strata)))


def _gate_shape(kind: str, label: str, gate: Any) -> bool:
    """The gate binding a record of this kind and label must carry (contract, Gate binding)."""
    if kind == "rollback" or label == "experimental":
        return gate is None
    keys = _CANDIDATE_GATE | ({"decisionSha256", "requiredStrata"} if label == "adopted" else set())
    if type(gate) is not dict or set(gate) != keys:
        return False
    hashes = all(_hash(gate[k]) for k in keys - {"hardRegressions", "requiredStrata"})
    return (hashes and _count(gate["hardRegressions"])
            and ("requiredStrata" not in gate or _strata_ok(gate["requiredStrata"])))


class PointerJournal:
    """Immutable pointer journal of one T013 scope; every operation returns a new one."""

    def __init__(self, scope: str, records: Any):
        _require(_id(scope), "invalid-journal")
        records = _plain(records, "invalid-journal")
        _require(type(records) is list and len(records) <= MAX_RECORDS, "invalid-journal")
        self._labels, self._held = _replay(records)
        self._scope, self._records = scope, freeze(records)

    @classmethod
    def empty(cls, scope: str) -> "PointerJournal":
        return cls(scope, [])

    @property
    def scope(self) -> str:
        return self._scope

    @property
    def records(self) -> tuple[Mapping[str, Any], ...]:
        return self._records

    @property
    def labels(self) -> dict[str, str | None]:
        return dict(self._labels)

    @property
    def tip(self) -> str | None:
        return digest(self._records[-1]) if self._records else None

    @property
    def executionAuthorization(self) -> bool:
        return False

    def held(self, label: str) -> frozenset[str]:
        """Every hash ``label`` has named, the current one included."""
        _require(type(label) is str and label in LABELS, "unknown-label")
        return self._held[label]

    def _append(self, kind: str, label: str, target: Any, *, registration: Any, actor: Any,
                reason: Any, evidence: Any, at: Any, gate=None) -> "PointerJournal":
        """Check the record rules in contract table order, then the gate, then append."""
        _require(type(label) is str and label in LABELS, "unknown-label")
        _require(_hash(target), "invalid-hash")
        _require(type(registration) is Registration
                 and canonical(registration.data) == registration.canonical_bytes, "unregistered-candidate")
        data = registration.to_dict()
        _require(data.get("format") == REGISTRATION_FORMAT
                 and data["arms"]["C"]["candidateSha256"] == target, "unregistered-candidate")
        _check_actor(actor)
        _check_reason(reason)
        evidence = _plain(list(evidence) if type(evidence) in (list, tuple) else evidence,
                          "invalid-evidence")
        _check_evidence(evidence)
        _require(_tick(at), "invalid-record")
        _require(target != self._labels[label], "no-change")
        _require(kind == "move" or target in self._held[label], "not-a-prior-target")
        _require(not self._records or at >= self._records[-1]["at"], "time-regression")
        _require(len(self._records) < MAX_RECORDS, "journal-full")
        binding = gate(data) if gate is not None else None
        _require(_gate_shape(kind, label, binding), "invalid-gate")
        record = {"seq": len(self._records), "previousSha256": self.tip, "kind": kind,
                  "label": label, "fromSha256": self._labels[label], "toSha256": target,
                  "registrationSha256": registration.sha256, "actor": dict(actor),
                  "reason": reason, "evidence": evidence, "gate": binding, "at": at,
                  "executionAuthorization": False}
        journal = PointerJournal(self._scope, thaw(self._records) + [record])
        _require(len(journal.to_bytes()) <= MAX_BYTES, "journal-full")  # load would refuse it
        return journal

    def move(self, label: str, target: str, *, registration: Registration, actor: Any,
             reason: str, evidence: Any = (), at: int, verdict: Any = None,
             corpus_manifest: Path | None = None, registry: ProfileRegistry | None = None,
             decision_sha256: str | None = None, required_strata: Any = None) -> "PointerJournal":
        """Point ``label`` at ``target`` for a human owner, behind its evidence gate.

        ``experimental`` needs no gate. ``candidate`` needs ``verdict`` (the SPEC-083
        registration, report and owner acknowledgement) and ``corpus_manifest``, the
        SPEC-082 corpus manifest file in the repository whose bytes give the corpus hash
        (REQ-005). ``adopted`` also needs the same-scope T013 ``registry``, the approved
        ``decision_sha256`` and the ``required_strata`` it must cover (REQ-006).
        """
        gate = None
        if label in ("candidate", "adopted"):
            def gate(reg049: dict) -> dict:
                return self._gate(label, target, reg049, verdict=verdict,
                                  corpus_manifest=corpus_manifest, registry=registry,
                                  decision_sha256=decision_sha256, required_strata=required_strata)
        return self._append("move", label, target, registration=registration, actor=actor,
                            reason=reason, evidence=evidence, at=at, gate=gate)

    def _gate(self, label: str, target: str, reg049: dict, *, verdict: Any, corpus_manifest: Any,
              registry: Any, decision_sha256: Any, required_strata: Any) -> dict:
        if label == "adopted":
            _require(self._labels["candidate"] == target, "not-at-candidate")
        _require(verdict is not None, "verdict-missing")
        _require(type(verdict) is dict and set(verdict) == {"registration", "report",
                                                            "acknowledgement"}, "invalid-verdict")
        reg, report, ack = (_plain(verdict[k], "invalid-verdict")
                            for k in ("registration", "report", "acknowledgement"))
        _require(type(reg) is dict and reg.get("format") == REGRESSION_REGISTRATION
                 and reg.get("class") == "regression" and _hash(reg.get("sealSha256"))
                 and reg["sealSha256"] == _digest({k: v for k, v in reg.items() if k != "sealSha256"})
                 and all(_hash(reg.get(k)) for k in ("baselineSha256", "candidateSha256",
                                                     "corpusManifestSha256")),
                 "invalid-verdict")
        _require(type(report) is dict and report.get("format") == REGRESSION_REPORT, "invalid-verdict")
        _require(report.get("class") == "regression", "no-regression-verdict")
        # Owner decision 2026-12-01 (SPEC-083 amendment): a report names its registration's
        # seal only; the whole-registration hash is refused with its own code.
        _require(report.get("registrationSha256") != _digest(reg), "registration-not-seal")
        _require(report.get("registrationSha256") == reg["sealSha256"]
                 and report.get("executionAuthorization") is False, "invalid-verdict")
        _require(report.get("result") == "noninferior" and report.get("promotionEligible") is True,
                 "verdict-not-noninferior")
        summary = report.get("regressionSummary")
        _require(type(summary) is dict and _hash(report.get("summarySha256"))
                 and report["summarySha256"] == _digest(summary)
                 and _count(summary.get("hardStandingAfterConfirmation")), "invalid-verdict")
        baseline = self._labels["adopted"] or reg049["arms"]["A"]["candidateSha256"]  # OD-5 (a)
        _require(reg["candidateSha256"] == target and reg["baselineSha256"] == baseline,
                 "verdict-stale")
        corpus = _corpus_sha256(corpus_manifest)
        _require(reg["corpusManifestSha256"] == corpus, "corpus-stale")
        _require(type(ack) is dict and set(ack) == ACK_KEYS and ack["format"] == REGRESSION_ACK
                 and ack["executionAuthorization"] is False and _id(ack["owner"])
                 and type(ack["acknowledgedAt"]) is str and 0 < len(ack["acknowledgedAt"]) <= 64,
                 "acknowledgement-missing")
        verdict_sha = _digest(report)
        _require(ack["verdictSha256"] == verdict_sha and ack["summarySha256"] == report["summarySha256"]
                 and ack["registrationSha256"] == report["registrationSha256"], "stale-acknowledgement")
        typed = ack["hardStandingAfterConfirmation"]
        _require(_count(typed) and typed == summary["hardStandingAfterConfirmation"], "count-mismatch")
        binding = {"verdictSha256": verdict_sha, "summarySha256": report["summarySha256"],
                   "baselineSha256": baseline, "corpusSha256": corpus, "hardRegressions": typed}
        if label == "candidate":
            return binding
        _require(type(registry) is ProfileRegistry and registry.scope == self._scope, "scope-mismatch")
        _require(_hash(decision_sha256) and decision_sha256 in registry.decisions, "decision-missing")
        d = registry.decisions[decision_sha256]
        withdrawn = any(e["event"] == "rolled-back" and e["subject"] == decision_sha256
                        for e in registry.journal)  # T013 refuses to begin it again
        _require(d["decision"] == "approved" and not withdrawn, "decision-not-approved")
        _require(d["profile"]["candidateSha256"] == target and d["profile"]["scope"] == self._scope,
                 "decision-mismatch")
        strata = _plain(required_strata, "invalid-gate")
        _require(_strata_ok(strata), "invalid-gate")
        _require(all(d["regression"].get(s) == "noninferior" for s in strata), "stratum-not-covered")
        cited = {decision_sha256, d["registrationSha256"], d["evaluationSha256"],
                 d["costReportSha256"], *d["evidenceSha256s"], verdict_sha, report["summarySha256"],
                 reg["sealSha256"], _digest(reg), corpus}
        _require(not cited & registry.revoked, "revoked-evidence")
        return {**binding, "decisionSha256": decision_sha256, "requiredStrata": strata}

    def rollback(self, label: str, target: str, *, registration: Registration,
                 registry: ProfileRegistry, actor: Any, reason: str, evidence: Any = (),
                 at: int) -> "PointerJournal":
        """Repoint ``label`` to a hash it named before (REQ-007; OD-4: no fresh verdict).

        Refused ``revoked-evidence`` when the same-scope T013 ``registry`` revoked any
        evidence cited by an earlier record that set ``label`` to ``target`` or by this
        request; a cited T013 decision hash is expanded to the evidence it cites.
        ``registry`` is only read and must be the authoritative same-scope T013 registry:
        a cited decision it does not hold is checked as a bare hash, not expanded. Only
        records of the same ``label`` count; expansion is one level, as T013 decisions
        cite evidence, not other decisions.
        """
        _require(type(registry) is ProfileRegistry and registry.scope == self._scope,
                 "scope-mismatch")
        # _append checks the move rules first; the revocation check reads the built record.
        journal = self._append("rollback", label, target, registration=registration, actor=actor,
                               reason=reason, evidence=evidence, at=at)
        sources = [r for r in self._records if r["label"] == label and r["toSha256"] == target]
        cited: set[str] = set()
        for record in [*sources, journal.records[-1]]:
            cited.add(record["registrationSha256"])
            cited.update(e["sha256"] for e in record["evidence"])
        decisions = [registry.decisions[c] for c in cited if c in registry.decisions]
        for decision in decisions:  # one level: a decision's own citations are leaves
            cited |= {decision["registrationSha256"], decision["evaluationSha256"],
                      decision["costReportSha256"], *decision["evidenceSha256s"]}
        _require(not cited & registry.revoked, "revoked-evidence")
        return journal

    # --- codec -----------------------------------------------------------------------

    def to_bytes(self) -> bytes:
        return canonical({"format": POINTER_FORMAT, "scope": self._scope, "records": self._records})

    @property
    def sha256(self) -> str:
        return sha256(self.to_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PointerJournal":
        """Accept only the exact canonical bytes ``to_bytes`` would produce."""
        try:
            value = parse_json(raw)
        except InvalidDecision:
            raise PointerError("invalid-json") from None
        _require(type(value) is dict and set(value) == {"format", "scope", "records"}
                 and value["format"] == POINTER_FORMAT, "invalid-journal")
        journal = cls(value["scope"], value["records"])
        _require(journal.to_bytes() == raw, "non-canonical")
        return journal


# --- persistence --------------------------------------------------------------------


def load(path: Path) -> PointerJournal:
    """Read a regular, non-linked journal file; a FIFO or directory is refused, not opened."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise PointerError("journal-unavailable") from None
    try:
        with os.fdopen(fd, "rb") as handle:
            _require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), "journal-unavailable")
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise PointerError("journal-unavailable") from None
    return PointerJournal.from_bytes(raw)


def save(path: Path, journal: PointerJournal) -> None:
    """Atomically replace ``path`` unless the stored records are not a prefix of the new ones."""
    _require(type(journal) is PointerJournal, "invalid-journal")
    _require(len(journal.to_bytes()) <= MAX_BYTES, "journal-full")
    path = Path(path)
    try:
        lock = os.open(path.with_name(path.name + ".lock"),
                       os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise PointerError("journal-unavailable") from None
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
        except OSError:
            raise PointerError("journal-unavailable") from None
        if os.path.lexists(path):
            stored = load(path)
            _require(stored.scope == journal.scope
                     and journal.records[:len(stored.records)] == stored.records,
                     "concurrent-update")
        temp = path.with_name(f".{path.name}.tmp-{secrets.token_hex(8)}")
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except OSError:
            raise PointerError("journal-unavailable") from None
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(journal.to_bytes())
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError:
            temp.unlink(missing_ok=True)
            raise PointerError("journal-unavailable") from None
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    finally:
        os.close(lock)
