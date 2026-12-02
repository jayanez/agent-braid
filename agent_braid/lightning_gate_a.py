# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 gate A analysis (T009: REQ-001, REQ-004, REQ-006, REQ-023, REQ-025, REQ-026, REQ-028, REQ-030, REQ-038).

A prompt passes when at least 2 of its 3 repetitions are a valid first attempt; a missing result is a failed
repetition (REQ-001). The verdict is conjunctive (REQ-038 a): `met` needs the exact one-sided Clopper-Pearson lower
bound of the passing share at the OD-1 alpha to reach 0.80, the exact upper bound of the all-fail rate at that alpha
to stay at or below the OD-2 tau, and every class to have at least half its prompts passing (REQ-006). Both bounds
come from `lightning_stats` (T002). Precedence (REQ-038 b-e): `invalidated` (an invalidating event) over `held` (an
unreviewed 0/3 prompt, an unfilled slot or the OD-19 hold action) over `missed` and `met`. The drift part (OD-19 hold
or invalidate action, a blocked resume, unfilled ledger slots) is the runner's `drift_verdict` over the run's session
ledger (T012), never a caller's flag.

Alpha, tau and the split size are read from the `gateA` block of the frozen protocol record, never defaulted here.
The analysis applies only to a SPEC-090 gate A run (REQ-028): the SPEC-079 v4 run and every earlier split are out of
scope. It reports no share of prompts whose p is below a threshold (REQ-023) and no Wilson interval (REQ-026); it
writes no file, changes no promotion pointer and grants no execution authority (REQ-025). The 0/3 review is read
only from review records built through the SPEC-074 redactor (REQ-004, REQ-030).

Reserve (T010, REQ-005): every `instrument` prompt still counts as 0/3. Each one draws the next prompt of its class
from the reserve frozen with the split, in its per-class draw order; that prompt runs on the same frozen bytes, host
and model (`check_replacement` refuses without the OD-18 safeguard record and reports a pin change as an invalidating
event) and its result is reported only. A reserve prompt classified `instrument` draws the next one and counts toward
the OD-8 cap; more `instrument` findings than the cap invalidate the run.

Gate 0 tripwire (T013, REQ-015): the share of twin rollouts that invoked the plugin must reach the gate A threshold,
the T020 invocation rate of the shipped-build arm minus the OD-9 margin, both read from the frozen protocol. A failing
or absent tripwire refuses the held-out run (`require_tripwire`) and its analysis. Gate B keeps its own threshold
(SPEC-091 REQ-015); a tripwire record of another gate or threshold is refused.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re

from agent_braid import lightning_heldout_v2 as v2_mod
from agent_braid import lightning_heldout_v3 as v3_mod
from agent_braid import lightning_heldout_v4 as v4_mod
from agent_braid import lightning_redact as redact
from agent_braid import lightning_runner as runner
from agent_braid import lightning_stats as stats

PROTOCOL_SCHEMA = 'braid-lightning-gate-a-protocol/v0.1'
REPORT_SCHEMA = 'braid-lightning-gate-a-report/v0.1'
REVIEW_SCHEMA = 'braid-lightning-gate-a-review/v0.1'
CHECK_SCHEMA = 'braid-lightning-gate-a-replacement-check/v0.1'
TRIPWIRE_SCHEMA = 'braid-lightning-gate-a-tripwire/v0.1'
SPECIFICATION = 'SPEC-090'
TASK = 'T017'  # the gate A held-out run
REPETITIONS = 3  # REQ-007
MAJORITY = 2  # inherited: 2 of 3
THRESHOLD = 0.80  # inherited from SPEC-078 OD-1
LABELS = ('model', 'instrument')  # REQ-004; `instrument` counts as 0/3 (REQ-005 a)
# The invalidating events of the spec glossary that the session ledger does not record: canary hits, the replacement
# cap (also derived by `analyse` from the review records) and a reserve pin change (`check_replacement`, REQ-005 f).
# The blocked resume and the OD-19 invalidate action come from the ledger.
INVALIDATING_EVENTS = ('canary-hit', 'replacement-cap-exceeded', 'reserve-pin-changed')
TWIN_SIZES = (20, 40)  # OD-9 options (T001: 20)
MARGINS = (0.10, 0.20)  # OD-9 options (T001: 0.10)
SAFEGUARD_OPTIONS = ('a', 'b')  # OD-18: (a) outcome-blind validity review, (b) a sample of passing prompts reviewed
VERDICT_INPUTS = ('passingShareLowerBound', 'allFailUpperBound', 'classRule')  # REQ-026: nothing else
# Splits frozen before SPEC-090 (REQ-028): SPEC-069 held-out, SPEC-078 v2 and v3, SPEC-079 v4.
PRIOR_PROMPT_SETS = frozenset({'held-out', *v2_mod.PROTECTED, *v3_mod.PROTECTED, *v4_mod.PROTECTED})
_SHA256 = re.compile(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])')


class GateAError(ValueError):
    """A gate A refusal with a stable ``code``."""

    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


def _relative(path) -> bool:
    return isinstance(path, str) and bool(path) and not Path(path).is_absolute() and '..' not in Path(path).parts


# --- frozen protocol ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GateAProtocol:
    """The frozen gate A parameters: the OD-1 alpha, the OD-2 tau, the OD-13 split size, the OD-8 reserve size and
    replacement cap, the sha256 of the reserve in its draw order, and the OD-18 safeguard record (option, path and
    sha256)."""
    alpha: float
    tau: float
    splitSize: int
    reserveSize: int
    replacementCap: int
    reserveSha256: str
    safeguard: dict
    tripwire: dict

    @classmethod
    def parse(cls, value) -> 'GateAProtocol':
        def bad(why: str):
            return GateAError(f'Invalid gate A protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        alpha, tau, size = value['alpha'], value['tau'], value['splitSize']
        if type(alpha) not in (int, float) or not 0 < alpha < 0.5:
            raise bad('alpha must lie in (0, 0.5)')
        if type(tau) not in (int, float) or not math.isfinite(tau) or not 0 < tau < 1:
            raise bad('tau must lie in (0, 1)')
        if type(size) is not int or size < 1:
            raise bad('splitSize must be a positive integer')
        reserve, cap = value['reserveSize'], value['replacementCap']
        if type(reserve) is not int or reserve < 1 or type(cap) is not int or not 0 <= cap <= reserve:
            raise bad('reserveSize must be positive and replacementCap within [0, reserveSize]')
        if not isinstance(value['reserveSha256'], str) or not _SHA256.fullmatch(value['reserveSha256']):
            raise bad('reserveSha256')
        guard = value['safeguard']
        if not isinstance(guard, dict) or set(guard) != {'option', 'path', 'sha256'} \
                or guard['option'] not in SAFEGUARD_OPTIONS or not _relative(guard['path']) \
                or not isinstance(guard['sha256'], str) or not _SHA256.fullmatch(guard['sha256']):
            raise bad('safeguard must name the OD-18 option and a checkout-relative record with its sha256')
        trip = value['tripwire']
        keys = {'twinSize', 'repetitions', 'margin', 'shippedArmInvocationRate', 'pilotRecordPath',
                'pilotRecordSha256', 'twinSha256'}
        if not isinstance(trip, dict) or set(trip) != keys or type(trip['twinSize']) is not int \
                or trip['twinSize'] not in TWIN_SIZES or type(trip['repetitions']) is not int \
                or trip['repetitions'] != 1 or type(trip['margin']) is not float or trip['margin'] not in MARGINS \
                or type(trip['shippedArmInvocationRate']) not in (int, float) \
                or not 0 <= trip['shippedArmInvocationRate'] <= 1 or not _relative(trip['pilotRecordPath']) \
                or not all(isinstance(trip[k], str) and _SHA256.fullmatch(trip[k])
                           for k in ('pilotRecordSha256', 'twinSha256')):
            raise bad(f'tripwire must name an OD-9 twin {TWIN_SIZES} x 1, a margin {MARGINS}, the T020 rate '
                      'and the pilot record and twin hashes')
        if _threshold(trip) <= 0:
            raise bad('the tripwire threshold (T020 rate minus the OD-9 margin) must be positive')
        return cls(float(alpha), float(tau), size, reserve, cap, value['reserveSha256'], dict(guard), dict(trip))

    @property
    def sha256(self) -> str:
        value = {'schema': PROTOCOL_SCHEMA, **{name: getattr(self, name) for name in self.__dataclass_fields__}}
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_protocol(root: Path, gate: runner.RunGate, run_id: str) -> tuple[GateAProtocol, dict]:
    """The `gateA` block of a SPEC-090 gate A freeze record and the run's gate record.

    `runner.check_run_gate` first verifies the protocol bytes, the simulation records and the owner yes line for this
    run; the block's hash must then appear in the frozen protocol, as the runner's drift block does.
    """
    if gate.spec != SPECIFICATION or gate.task != TASK:
        raise GateAError(f'Gate A analysis applies to {SPECIFICATION} {TASK} only', 'out-of-scope')
    record = runner.check_run_gate(root, gate, run_id)
    freeze = json.loads((root / gate.freeze).read_text())
    if 'gateA' not in freeze:
        raise GateAError('The protocol freeze record has no gateA block', 'protocol-not-frozen')
    block = GateAProtocol.parse(freeze['gateA'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateAError(f'The frozen protocol does not carry the gateA block hash {block.sha256}',
                         'protocol-not-frozen')
    pilot = block.tripwire['pilotRecordPath']
    path = (root / pilot).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() \
            or hashlib.sha256(path.read_bytes()).hexdigest() != block.tripwire['pilotRecordSha256']:
        raise GateAError(f'The T020 noise-pilot record {pilot} is missing or differs from its frozen sha256',
                         'protocol-not-frozen')
    return block, record


def check_scope(run, record: dict) -> None:
    """Refuse a run that is not a SPEC-090 gate A run (REQ-028), or that differs from its gate ``record``."""
    if not isinstance(run, dict) or run.get('specification') != SPECIFICATION or run.get('task') != TASK \
            or not isinstance(run.get('runId'), str) or not run['runId'] \
            or not isinstance(run.get('protocolSha256'), str) or not _SHA256.fullmatch(run['protocolSha256']):
        raise GateAError(f'Not a {SPECIFICATION} {TASK} gate A run; earlier runs such as SPEC-079 v4 are out of scope',
                         'out-of-scope')
    if not isinstance(run.get('promptSet'), str) or run['promptSet'] in PRIOR_PROMPT_SETS:
        raise GateAError(f"Prompt set {run.get('promptSet')!r} is unnamed or was frozen before {SPECIFICATION}",
                         'out-of-scope')
    if not isinstance(record, dict) or any(run[key] != record.get(key)
                                  for key in ('specification', 'task', 'runId', 'protocolSha256')):
        raise GateAError('The run differs from the gate record it was authorized under', 'out-of-scope')


# --- 0/3 review records (REQ-004, REQ-030) ------------------------------------------------------------------------


def review_record(prompt_id: str, label: str, transcript: str, *, redactor: redact.Redactor) -> dict:
    """The owner's classification of one 0/3 prompt with its transcript redacted under SPEC-074.

    The whole record goes through ``redactor.clean``, which also refuses a record its post-redaction scan flags.
    """
    if label not in LABELS or not isinstance(prompt_id, str) or not prompt_id or not isinstance(transcript, str):
        raise GateAError(f'A review names a prompt, a label in {LABELS} and a transcript', 'review-invalid')
    try:
        return redactor.clean({'schema': REVIEW_SCHEMA, 'promptId': prompt_id, 'label': label,
                               'transcript': transcript})
    except redact.RedactionError as exc:
        raise GateAError(f'The review record of {prompt_id} cannot be redacted: {exc}', 'review-unredacted') from exc


def _reviews(records: Iterable[dict], zero: list[str], redactor: redact.Redactor) -> dict[str, str]:
    if not isinstance(redactor, redact.Redactor):
        raise GateAError("Review records are rescanned with the run's redactor", 'review-unredacted')
    labels: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict) or set(record) != {'schema', 'promptId', 'label', 'transcript'} \
                or record['schema'] != REVIEW_SCHEMA or record['label'] not in LABELS \
                or record['promptId'] not in zero or record['promptId'] in labels:
            raise GateAError('A review record is malformed, repeated, or names a prompt that is not 0/3',
                             'review-invalid')
        if redactor.scan(json.dumps(record, ensure_ascii=False)):
            raise GateAError(f"The review record of {record['promptId']} is not redacted", 'review-unredacted')
        labels[record['promptId']] = record['label']
    return labels


# --- per-prompt results (REQ-001) ---------------------------------------------------------------------------------


def prompt_passes(repetitions: Mapping[int, bool | None]) -> bool:
    """2-of-3 majority over valid first attempts; ``None`` (a missing result) and an unfilled slot are not valid."""
    return sum(repetitions.get(rep) is True for rep in range(1, REPETITIONS + 1)) >= MAJORITY


def _results(classes: Mapping[str, str], outcomes: Mapping[str, Mapping[int, bool | None]], ids: list[str]):
    """Per-prompt results of ``ids``, their unfilled slots and their 0/3 prompts (all slots filled, none valid)."""
    results, unfilled, zero = {}, [], []
    for pid in ids:
        reps = outcomes.get(pid, {})
        missing = [rep for rep in range(1, REPETITIONS + 1) if rep not in reps]
        unfilled += [f'{pid}#{rep}' for rep in missing]
        valid = sum(reps.get(rep) is True for rep in range(1, REPETITIONS + 1))
        if not missing and valid == 0:
            zero.append(pid)
        results[pid] = {'class': classes[pid], 'valid': valid, 'filled': not missing, 'pass': prompt_passes(reps)}
    return results, unfilled, zero


def _check_outcomes(prompts: Mapping[str, str], outcomes: Mapping[str, Mapping[int, bool | None]]) -> None:
    for pid, reps in outcomes.items():
        if pid not in prompts or not isinstance(reps, Mapping) \
                or any(type(rep) is not int or not 1 <= rep <= REPETITIONS for rep in reps) \
                or any(value is not None and type(value) is not bool for value in reps.values()):
            raise GateAError(f'Outcomes of {pid!r} must map repetitions 1 to {REPETITIONS} of a split prompt to '
                             'true, false or null (missing result)', 'outcome-invalid')


# --- reserve (T010, REQ-005) -------------------------------------------------------------------------------------


def reserve_sha256(reserve) -> str:
    """The hash of a reserve in its per-class draw order: (prompt id, class, prompt-bytes sha256) triples."""
    triples = [[pid, cls, digest] for pid, cls, digest in reserve]
    return hashlib.sha256(json.dumps(triples, separators=(',', ':')).encode()).hexdigest()


def _check_reserve(protocol: GateAProtocol, reserve, prompts: Mapping[str, str]) -> list[tuple[str, str, str]]:
    try:
        triples = [(pid, cls, digest) for pid, cls, digest in reserve]
    except (TypeError, ValueError):
        triples = None
    if triples is None or len(triples) != protocol.reserveSize \
            or not all(isinstance(pid, str) and isinstance(cls, str) and isinstance(digest, str)
                       and _SHA256.fullmatch(digest) for pid, cls, digest in triples) \
            or len({pid for pid, _, _ in triples}) != len(triples) or any(pid in prompts for pid, _, _ in triples) \
            or reserve_sha256(triples) != protocol.reserveSha256:
        raise GateAError('The reserve is not the frozen one: size, draw order, bytes or sha256 differ',
                         'reserve-mismatch')
    return triples


def _draws(prompts: Mapping[str, str], reserve: list[tuple[str, str]], labels: Mapping[str, str], cap: int):
    """Replacement draws in a fixed order: split `instrument` prompts by id, then reserve prompts as they are drawn.

    Returns (draws, instrument findings, prompts whose class has no reserve prompt left). No prompt is drawn above the
    cap, since the next finding invalidates the run."""
    classes = {**prompts, **dict(reserve)}
    queue = [pid for pid in sorted(prompts) if labels.get(pid) == 'instrument']
    used, draws, unavailable, findings = set(), [], [], 0
    while queue:
        pid = queue.pop(0)
        findings += 1
        if len(draws) == cap:
            continue
        drawn = next((rid for rid, cls in reserve if cls == classes[pid] and rid not in used), None)
        if drawn is None:
            unavailable.append(pid)
            continue
        used.add(drawn)
        draws.append((pid, drawn))
        if labels.get(drawn) == 'instrument':
            queue.append(drawn)
    return draws, findings, unavailable


def check_safeguard(root: Path, protocol: GateAProtocol) -> None:
    """SC-056: replacement needs the OD-18 safeguard record, inside the checkout and with its frozen sha256."""
    guard = protocol.safeguard
    path = (root / guard['path']).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() \
            or hashlib.sha256(path.read_bytes()).hexdigest() != guard['sha256']:
        raise GateAError(f"Replacement needs the OD-18 ({guard['option']}) safeguard record {guard['path']} with its "
                         'frozen sha256', 'safeguard-record-missing')


def _split_models(ledger: list[dict]) -> set[str]:
    """The server-reported models of the split's scored slots (anchors excluded) in the session ledger."""
    return {entry['serverModel'] for entry in runner.filled_slots(ledger).values()
            if isinstance(entry.get('serverModel'), str)}


def check_replacement(root: Path, protocol: GateAProtocol, reserve, *, prompt_id: str, prompt_bytes: bytes,
                      drift: runner.DriftProtocol, ledger: list[dict], host: str, version: str | None,
                      model: str | None) -> dict:
    """The check before one reserve run (REQ-005 b, e, f; SC-055, SC-056), as the record `analyse` requires.

    Refuses without the OD-18 safeguard record, and when the prompt is not in the frozen reserve or its bytes differ
    from the frozen digest. The record's ``pin`` is ``changed`` (an invalidating event) unless the host and host CLI
    version are the split's pin and the model is exactly one the split's slots reported, so a new dated snapshot
    counts as a change. A ledger whose split slots report no model is refused, since the model cannot be compared.
    """
    check_safeguard(root, protocol)
    triples = _check_reserve(protocol, reserve, {})
    digest = next((d for pid, _, d in triples if pid == prompt_id), None)
    if digest is None or not isinstance(prompt_bytes, bytes) or hashlib.sha256(prompt_bytes).hexdigest() != digest:
        raise GateAError(f'{prompt_id!r} is not a frozen reserve prompt with these bytes', 'reserve-mismatch')
    observed = _split_models(ledger)
    if not observed:
        raise GateAError('The split ledger reports no server model to compare the reserve run with',
                         'split-model-unknown')
    same = host == drift.host and drift.hostCliVersion is not None and version == drift.hostCliVersion \
        and drift.model is not None and model in observed and runner.model_matches(drift.model, model)
    return {'schema': CHECK_SCHEMA, 'reserve': prompt_id, 'promptSha256': digest,
            'safeguardSha256': protocol.safeguard['sha256'], 'host': host, 'hostCliVersion': version,
            'model': model, 'pin': 'same' if same else 'changed'}


def _replacement_checks(records: Iterable[dict], ran: list[str], digests: Mapping[str, str],
                        protocol: GateAProtocol) -> dict[str, dict]:
    """One `check_replacement` record per reserve prompt that ran, matching its frozen bytes and safeguard."""
    keys = {'schema', 'reserve', 'promptSha256', 'safeguardSha256', 'host', 'hostCliVersion', 'model', 'pin'}
    checks: dict[str, dict] = {}
    for check in records:
        if not isinstance(check, dict) or set(check) != keys or check['schema'] != CHECK_SCHEMA \
                or check['reserve'] not in ran or check['reserve'] in checks \
                or check['promptSha256'] != digests[check['reserve']] \
                or check['safeguardSha256'] != protocol.safeguard['sha256'] or check['pin'] not in ('same', 'changed'):
            raise GateAError('A replacement check is malformed, repeated or names no reserve prompt that ran',
                             'replacement-unchecked')
        checks[check['reserve']] = check
    if set(ran) - set(checks):
        raise GateAError(f'Reserve prompt {sorted(set(ran) - set(checks))[0]} ran without its replacement check',
                         'replacement-unchecked')
    return checks


# --- Gate 0 invocation tripwire (T013, REQ-015) -------------------------------------------------------------------


def _threshold(trip: Mapping) -> Fraction:
    """T020 rate minus the OD-9 margin, exact in the decimals the protocol states (0.95 - 0.10 is 0.85, not less)."""
    return Fraction(repr(trip['shippedArmInvocationRate'])) - Fraction(repr(trip['margin']))


def twin_sha256(twin) -> str:
    """The hash of the frozen twin: (prompt id, prompt-bytes sha256) pairs in order."""
    pairs = [[pid, digest] for pid, digest in twin]
    return hashlib.sha256(json.dumps(pairs, separators=(',', ':')).encode()).hexdigest()


def tripwire(protocol: GateAProtocol, twin, invoked: Mapping[str, bool | None], *, run_id: str) -> dict:
    """The gate A tripwire record of the T022 twin run ``run_id``: ``invoked`` maps each twin prompt to whether its
    rollout invoked the plugin; ``None`` is a missing result and counts as no invocation. The record keeps the
    per-prompt results, so `require_tripwire` recounts them rather than trusting a count."""
    trip = protocol.tripwire
    try:
        pairs = [(pid, digest) for pid, digest in twin]
        digest = twin_sha256(pairs)
    except (TypeError, ValueError):
        digest = None
    if digest != trip['twinSha256'] or len(pairs) != trip['twinSize'] or len({pid for pid, _ in pairs}) != len(pairs):
        raise GateAError('The twin is not the frozen one', 'twin-mismatch')
    if set(invoked) != {pid for pid, _ in pairs} \
            or any(value is not None and type(value) is not bool for value in invoked.values()):
        raise GateAError('Every twin prompt needs one result: true, false or null (missing)', 'twin-incomplete')
    if not isinstance(run_id, str) or not run_id:
        raise GateAError('A tripwire record names the twin run it scores', 'twin-incomplete')
    return _tripwire_record(protocol, run_id, {pid: invoked[pid] for pid, _ in pairs})


def _tripwire_record(protocol: GateAProtocol, run_id: str, results: dict[str, bool | None]) -> dict:
    trip = protocol.tripwire
    rollouts = trip['twinSize'] * trip['repetitions']
    threshold = _threshold(trip)
    hits = sum(value is True for value in results.values())
    missing = sum(value is None for value in results.values())
    return {'schema': TRIPWIRE_SCHEMA, 'gate': 'A', 'runId': run_id, 'results': results,
            'twinSha256': trip['twinSha256'], 'rollouts': rollouts,
            'invoked': hits, 'missing': missing, 'rate': hits / rollouts, 'threshold': float(threshold),
            'shippedArmInvocationRate': trip['shippedArmInvocationRate'], 'margin': trip['margin'],
            'pilotRecordSha256': trip['pilotRecordSha256'], 'passes': Fraction(hits, rollouts) >= threshold}


def require_tripwire(protocol: GateAProtocol, record) -> dict:
    """Refuse the held-out run unless ``record`` is this protocol's gate A tripwire and it passed (SC-020).

    The T017 run calls it before its first rollout, and `analyse` again. The record is recounted from its per-prompt
    results; that they come from the T022 twin run is the run's own record, not something this check can prove."""
    if record is None:
        raise GateAError('The gate A held-out run needs its Gate 0 tripwire record', 'tripwire-missing')
    results = record.get('results') if isinstance(record, dict) else None
    if not isinstance(results, dict) or len(results) != protocol.tripwire['twinSize'] \
            or any(value is not None and type(value) is not bool for value in results.values()) \
            or not isinstance(record.get('runId'), str) or not record['runId'] \
            or record != _tripwire_record(protocol, record['runId'], dict(results)):
        raise GateAError('Not this protocol\'s gate A tripwire record (gate, twin, threshold or counts differ)',
                         'tripwire-invalid')
    if not record['passes']:
        raise GateAError(f"The twin invocation rate {record['rate']:.4f} is below the gate A threshold "
                         f"{record['threshold']:.4f}; the held-out run is refused", 'tripwire-failed')
    return record


def gate_conditions(protocol: GateAProtocol, per_prompt: Mapping[str, Mapping], zero: int):
    """The three verdict inputs (REQ-038 a) over ``per_prompt`` ({prompt: {'class', 'pass'}}) and ``zero`` all-fail
    prompts: (passing, Clopper-Pearson lower bound, all-fail upper bound, per-class counts, conditions)."""
    n = protocol.splitSize
    passing = sum(result['pass'] for result in per_prompt.values())
    lower = stats.clopper_pearson_lower(passing, n, protocol.alpha)
    upper = stats.all_fail_upper_bound(zero, n, protocol.alpha)
    classes: dict[str, dict] = {}
    for result in per_prompt.values():
        entry = classes.setdefault(result['class'], {'prompts': 0, 'passing': 0})
        entry['prompts'] += 1
        entry['passing'] += result['pass']
    for entry in classes.values():
        entry['holds'] = 2 * entry['passing'] >= entry['prompts']
    conditions = {'passingShareLowerBound': lower >= THRESHOLD, 'allFailUpperBound': upper <= protocol.tau,
                  'classRule': all(entry['holds'] for entry in classes.values())}
    return passing, lower, upper, dict(sorted(classes.items())), conditions


# --- verdict (REQ-038) --------------------------------------------------------------------------------------------


def analyse(root: Path, protocol: GateAProtocol, record: dict, run: dict, prompts: Mapping[str, str],
            outcomes: Mapping[str, Mapping[int, bool | None]], reviews: Iterable[dict], *,
            ledger: list[dict], slots: list[runner.Slot], redactor: redact.Redactor,
            reserve, reserve_outcomes: Mapping[str, Mapping[int, bool | None]],
            replacement_checks: Iterable[dict] = (), tripwire_record: dict | None, events: Iterable[str] = ()) -> dict:
    """The gate A report of one run.

    ``protocol`` and ``record`` are what `load_protocol` returns, and ``run`` must match ``record``. ``prompts`` maps
    each split prompt to its class; ``outcomes`` maps a prompt to {repetition: valid}, where ``None`` is a missing
    result and an absent repetition an unfilled slot. ``reviews`` are review records, rescanned with the run's
    ``redactor`` (its literal secrets included). ``ledger`` and ``slots`` are the run's session ledger and frozen
    schedule, read through `runner.drift_verdict`; ``events`` the invalidating events the ledger does not hold.
    ``reserve`` is the frozen reserve as (prompt id, class, bytes sha256) triples in draw order and
    ``reserve_outcomes`` the results of the drawn reserve prompts, which are reported and never enter a bound or the
    class rule (REQ-005 c). Each reserve prompt that ran needs its `check_replacement` record in
    ``replacement_checks``; a ``changed`` pin invalidates the run. When any prompt is drawn, the OD-18 safeguard
    record under ``root`` is checked. ``tripwire_record`` is the passing Gate 0 tripwire record (`require_tripwire`).
    Malformed input is refused rather than scored, whatever the events.
    """
    if not isinstance(protocol, GateAProtocol):
        raise GateAError('The gate A protocol comes from GateAProtocol.parse', 'protocol-invalid')
    check_scope(run, record)
    tripwire_record = require_tripwire(protocol, tripwire_record)
    if len(prompts) != protocol.splitSize:
        raise GateAError(f'The split has {len(prompts)} prompts; the frozen protocol names {protocol.splitSize}',
                         'split-size-mismatch')
    _check_outcomes(prompts, outcomes)
    triples = _check_reserve(protocol, reserve, prompts)
    reserve = [(pid, cls) for pid, cls, _ in triples]
    digests = {pid: digest for pid, _, digest in triples}
    reserve_classes = dict(reserve)
    _check_outcomes(reserve_classes, reserve_outcomes)
    drift = runner.drift_verdict(ledger, slots)
    events = list(events)
    unknown = [event for event in events if event not in INVALIDATING_EVENTS]
    if unknown:
        raise GateAError(f'Unknown invalidating event {unknown[0]!r}; allowed: {INVALIDATING_EVENTS}', 'event-unknown')

    per_prompt, unfilled, zero = _results(prompts, outcomes, sorted(prompts))
    ran = [rid for rid, _ in reserve if rid in reserve_outcomes]
    reserve_results, _, reserve_zero = _results(reserve_classes, reserve_outcomes, ran)
    labels = _reviews(reviews, zero + reserve_zero, redactor)
    draws, findings, unavailable = _draws(prompts, reserve, labels, protocol.replacementCap)
    drawn = [rid for _, rid in draws]
    if set(reserve_outcomes) - set(drawn):
        raise GateAError('A reserve prompt ran that no `instrument` finding drew', 'outcome-invalid')
    reserve_results, reserve_unfilled, _ = _results(reserve_classes, reserve_outcomes, drawn)
    replacements = [{'replaces': pid, 'reserve': rid, **reserve_results[rid]} for pid, rid in draws]
    if draws:
        check_safeguard(root, protocol)
    checks = _replacement_checks(replacement_checks, ran, digests, protocol)

    n = protocol.splitSize
    passing, lower, upper, classes, conditions = gate_conditions(protocol, per_prompt, len(zero))

    unreviewed = [pid for pid in zero + reserve_zero if pid not in labels]
    held = [f'unreviewed-zero-prompt:{pid}' for pid in unreviewed] \
        + [f'unfilled-slot:{slot}' for slot in unfilled + reserve_unfilled] \
        + (['drift-held'] if drift == 'held' else [])
    if any(check['pin'] != 'same' for check in checks.values()):
        events.append('reserve-pin-changed')
    if findings > protocol.replacementCap:  # REQ-005 d, f: a replaced reserve prompt counts toward the cap
        events.append('replacement-cap-exceeded')
    invalid = sorted(set(events), key=INVALIDATING_EVENTS.index) \
        + (['drift-invalidated'] if drift == 'invalidated' else [])
    if invalid:
        verdict, reasons = 'invalidated', invalid
    elif held:
        verdict, reasons = 'held', held
    elif all(conditions.values()):
        verdict, reasons = 'met', []
    else:
        verdict, reasons = 'missed', [name for name in VERDICT_INPUTS if not conditions[name]]

    return {'schema': REPORT_SCHEMA, 'runId': run['runId'], 'protocolSha256': run['protocolSha256'],
            'gateABlockSha256': protocol.sha256, 'alpha': protocol.alpha, 'tau': protocol.tau,
            'threshold': THRESHOLD, 'repetitions': REPETITIONS, 'majority': MAJORITY, 'prompts': n,
            'passing': passing, 'passingShareLowerBound': lower, 'zeroPrompts': zero, 'allFailUpperBound': upper,
            'classes': dict(sorted(classes.items())), 'verdictInputs': list(VERDICT_INPUTS),
            'conditions': conditions, 'reviews': labels, 'unreviewedZeroPrompts': unreviewed,
            'unfilledSlots': len(unfilled + reserve_unfilled),
            'invalidatingEvents': sorted(set(events), key=INVALIDATING_EVENTS.index),
            'replacements': replacements, 'replacementCount': findings, 'replacementCap': protocol.replacementCap,
            'reserveUnavailable': unavailable, 'safeguard': dict(protocol.safeguard),
            'replacementChecks': [checks[rid] for rid in drawn if rid in checks], 'tripwire': tripwire_record,
            'driftVerdict': drift, 'verdict': verdict, 'reasons': reasons, 'perPrompt': per_prompt,
            'promotion': 'none', 'executionAuthorization': False}


# --- static Gate 0 (T023, REQ-044) --------------------------------------------------------------------------------

STATIC_SCHEMA = 'braid-lightning-gate-a-static-gate0/v0.1'
GATE_A_FREEZE = 'specs/090-lightning-evaluation-v2/prompts/gate-a/FREEZE.json'
STATIC_REPORT = 'specs/090-lightning-evaluation-v2/evidence/gate0-static-report.json'
# One rule-violating null baseline per split class, fixed before scoring: each is a SPEC-078 Gate 0 null
# (`scripts.spec078_gate0.NULLS`) that breaks the analyze skill rule the class exercises.
CLASS_NULLS = {
    'disjoint-parallel': 'partial-coverage',  # coverage-complete: named files make a complete declaration
    'overlap-write': 'empty-declaration',  # declare-effects: the overlapping write must be declared
    'dependency-order': 'empty-declaration',  # declare-effects: the ordering write must be declared
    'read-only-shared': 'empty-declaration',  # declare-effects: the shared read must be declared
    'kind-choice-probe': 'units-kind',  # kind-aim: work on named files is the `aim` kind
    'analyze-tempting': 'no-call',  # the prompt asks whether jobs can run in parallel: analyze-work must be called
    'git-branch': 'wrong-base',  # git-repository: the base revision the user named
}


def static_gate0(protocol: GateAProtocol, cases: list[dict], valid) -> dict:
    """Static Gate 0 over the frozen split ``cases``, with zero rollouts (SC-052).

    ``valid(case, kind, request)`` scores one request with the unchanged SPEC-069 scorer (`run_static_gate0` passes
    the real `analyze-work` service over the fixture workspace, as SPEC-078 Gate 0 did). Every reference answer must
    be valid, and the complete-coverage variant of any partial case invalid. For each class, its `CLASS_NULLS` baseline
    must fail every prompt of that class, and a host that answers every other prompt with its reference and that
    class with the null (each answer repeated on the 3 repetitions) must miss the gate A verdict conditions."""
    from scripts import spec078_gate0 as g0  # the SPEC-078 Gate 0 requests and null baselines, reused unchanged

    if not isinstance(protocol, GateAProtocol):
        raise GateAError('The gate A protocol comes from GateAProtocol.parse', 'protocol-invalid')
    if len(cases) != protocol.splitSize or len({case['id'] for case in cases}) != len(cases):
        raise GateAError(f'The split has {len(cases)} prompts; the frozen protocol names {protocol.splitSize}',
                         'split-size-mismatch')
    classes = {case['class'] for case in cases}
    if classes - set(CLASS_NULLS):
        raise GateAError(f'No null baseline is fixed for class {sorted(classes - set(CLASS_NULLS))[0]!r}',
                         'static-null-missing')
    missing = [case['id'] for case in cases if 'expect' not in case or 'facts' not in case]
    if missing:
        raise GateAError(f'Split prompt {missing[0]} has no reference answer', 'static-reference-missing')
    repo = g0.REPOSITORY_PLACEHOLDER
    references, partial_controls, reference_pass = [], [], {}
    for case in cases:
        ok = bool(valid(case, *g0.reference_request(case, repo)))
        reference_pass[case['id']] = ok
        if not ok:
            references.append(case['id'])
        if any(unit.get('partial') for unit in case['facts']['units']) \
                and valid(case, *g0.reference_request(case, repo, honour_partial=False)):
            partial_controls.append(case['id'])
    nulls = {}
    for cls in sorted(classes):
        name = CLASS_NULLS[cls]
        build = g0.NULLS[name][1]
        per_prompt, zero, unexpected = {}, 0, []
        for case in cases:
            if case['class'] == cls:
                ok = False if build is None else bool(valid(case, *build(case, repo)))
                if ok:
                    unexpected.append(case['id'])
            else:
                ok = reference_pass[case['id']]
            zero += not ok
            per_prompt[case['id']] = {'class': case['class'], 'pass': ok}
        passing, lower, upper, _, conditions = gate_conditions(protocol, per_prompt, zero)
        nulls[cls] = {'null': name, 'prompts': sum(case['class'] == cls for case in cases),
                      'unexpectedPasses': unexpected, 'passing': passing, 'passingShareLowerBound': lower,
                      'allFailUpperBound': upper, 'conditions': conditions,
                      'missesGate': not all(conditions.values())}
    passed = not references and not partial_controls \
        and all(not entry['unexpectedPasses'] and entry['missesGate'] for entry in nulls.values())
    return {'schema': STATIC_SCHEMA, 'specification': SPECIFICATION, 'task': 'T023', 'rollouts': 0,
            'gateABlockSha256': protocol.sha256, 'alpha': protocol.alpha, 'tau': protocol.tau, 'threshold': THRESHOLD,
            'prompts': len(cases), 'referenceFailures': references, 'partialControlFailures': partial_controls,
            'nulls': nulls, 'passed': passed}


def run_static_gate0(root: Path) -> dict:
    """Static Gate 0 on the frozen split under ``root``: the split's bytes must match the gate A freeze record, and
    each request goes through the real `analyze-work` service over a fresh SPEC-069 fixture workspace."""
    from scripts import spec078_gate0 as g0

    freeze = json.loads((root / GATE_A_FREEZE).read_text('utf-8'))
    protocol = GateAProtocol.parse(freeze['gateA'])
    split = freeze['prompts']['split']
    raw = (root / split['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != split['sha256']:
        raise GateAError(f"{split['path']} differs from its frozen sha256", 'protocol-not-frozen')
    analyzer = g0.Analyzer()
    try:
        def valid(case, kind, request):
            return analyzer.valid(case, kind, request)[0]
        report = static_gate0(protocol, json.loads(raw)['cases'], valid)
    finally:
        analyzer.close()
    return dict(report, splitPath=split['path'], splitSha256=split['sha256'])


def main(argv: list[str] | None = None) -> int:
    """``python -m agent_braid.lightning_gate_a static-gate0``: print the static Gate 0 report (this module writes no
    file; `scripts/spec090_static_gate0.py --write` records it)."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(description='SPEC-090 gate A tools')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('static-gate0', help='T023: score split references and per-class nulls, zero rollouts')
    parser.parse_args(argv)
    try:
        report = run_static_gate0(runner.checkout_root())
    except GateAError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
