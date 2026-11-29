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

Later tasks extend this module: T010 adds the report-only reserve results and the replacement cap, whose breaches
arrive as the invalidating events below; T013 adds the gate 0 invocation tripwire.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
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
SPECIFICATION = 'SPEC-090'
TASK = 'T017'  # the gate A held-out run
REPETITIONS = 3  # REQ-007
MAJORITY = 2  # inherited: 2 of 3
THRESHOLD = 0.80  # inherited from SPEC-078 OD-1
LABELS = ('model', 'instrument')  # REQ-004; `instrument` counts as 0/3 (REQ-005 a)
# The invalidating events of the spec glossary that the session ledger does not record: canary hits, and the T010
# replacement cap and reserve pin (REQ-005 f). The blocked resume and the OD-19 invalidate action come from the ledger.
INVALIDATING_EVENTS = ('canary-hit', 'replacement-cap-exceeded', 'reserve-pin-changed')
VERDICT_INPUTS = ('passingShareLowerBound', 'allFailUpperBound', 'classRule')  # REQ-026: nothing else
# Splits frozen before SPEC-090 (REQ-028): SPEC-069 held-out, SPEC-078 v2 and v3, SPEC-079 v4.
PRIOR_PROMPT_SETS = frozenset({'held-out', *v2_mod.PROTECTED, *v3_mod.PROTECTED, *v4_mod.PROTECTED})
_SHA256 = re.compile(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])')


class GateAError(ValueError):
    """A gate A refusal with a stable ``code``."""

    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


# --- frozen protocol ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GateAProtocol:
    """The frozen gate A parameters: the OD-1 alpha, the OD-2 tau and the OD-13 split size."""
    alpha: float
    tau: float
    splitSize: int

    @classmethod
    def parse(cls, value) -> 'GateAProtocol':
        def bad(why: str):
            return GateAError(f'Invalid gate A protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', 'alpha', 'tau', 'splitSize'} \
                or value['schema'] != PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        alpha, tau, size = value['alpha'], value['tau'], value['splitSize']
        if type(alpha) not in (int, float) or not 0 < alpha < 0.5:
            raise bad('alpha must lie in (0, 0.5)')
        if type(tau) not in (int, float) or not math.isfinite(tau) or not 0 < tau < 1:
            raise bad('tau must lie in (0, 1)')
        if type(size) is not int or size < 1:
            raise bad('splitSize must be a positive integer')
        return cls(float(alpha), float(tau), size)

    @property
    def sha256(self) -> str:
        value = {'schema': PROTOCOL_SCHEMA, 'alpha': self.alpha, 'tau': self.tau, 'splitSize': self.splitSize}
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


def _check_outcomes(prompts: Mapping[str, str], outcomes: Mapping[str, Mapping[int, bool | None]]) -> None:
    for pid, reps in outcomes.items():
        if pid not in prompts or not isinstance(reps, Mapping) \
                or any(type(rep) is not int or not 1 <= rep <= REPETITIONS for rep in reps) \
                or any(value is not None and type(value) is not bool for value in reps.values()):
            raise GateAError(f'Outcomes of {pid!r} must map repetitions 1 to {REPETITIONS} of a split prompt to '
                             'true, false or null (missing result)', 'outcome-invalid')


# --- verdict (REQ-038) --------------------------------------------------------------------------------------------


def analyse(protocol: GateAProtocol, record: dict, run: dict, prompts: Mapping[str, str],
            outcomes: Mapping[str, Mapping[int, bool | None]], reviews: Iterable[dict], *,
            ledger: list[dict], slots: list[runner.Slot], redactor: redact.Redactor,
            events: Iterable[str] = ()) -> dict:
    """The gate A report of one run.

    ``protocol`` and ``record`` are what `load_protocol` returns, and ``run`` must match ``record``. ``prompts`` maps
    each split prompt to its class; ``outcomes`` maps a prompt to {repetition: valid}, where ``None`` is a missing
    result and an absent repetition an unfilled slot. ``reviews`` are review records, rescanned with the run's
    ``redactor`` (its literal secrets included). ``ledger`` and ``slots`` are the run's session ledger and frozen
    schedule, read through `runner.drift_verdict`; ``events`` the invalidating events the ledger does not hold.
    Malformed input is refused rather than scored, whatever the events.
    """
    if not isinstance(protocol, GateAProtocol):
        raise GateAError('The gate A protocol comes from GateAProtocol.parse', 'protocol-invalid')
    check_scope(run, record)
    if len(prompts) != protocol.splitSize:
        raise GateAError(f'The split has {len(prompts)} prompts; the frozen protocol names {protocol.splitSize}',
                         'split-size-mismatch')
    _check_outcomes(prompts, outcomes)
    drift = runner.drift_verdict(ledger, slots)
    events = list(events)
    unknown = [event for event in events if event not in INVALIDATING_EVENTS]
    if unknown:
        raise GateAError(f'Unknown invalidating event {unknown[0]!r}; allowed: {INVALIDATING_EVENTS}', 'event-unknown')

    per_prompt, unfilled, zero = {}, [], []
    for pid in sorted(prompts):
        reps = outcomes.get(pid, {})
        missing = [rep for rep in range(1, REPETITIONS + 1) if rep not in reps]
        unfilled += [f'{pid}#{rep}' for rep in missing]
        valid = sum(reps.get(rep) is True for rep in range(1, REPETITIONS + 1))
        if not missing and valid == 0:
            zero.append(pid)
        per_prompt[pid] = {'class': prompts[pid], 'valid': valid, 'filled': not missing, 'pass': prompt_passes(reps)}
    labels = _reviews(reviews, zero, redactor)

    n = protocol.splitSize
    passing = sum(result['pass'] for result in per_prompt.values())
    lower = stats.clopper_pearson_lower(passing, n, protocol.alpha)
    upper = stats.all_fail_upper_bound(len(zero), n, protocol.alpha)
    classes: dict[str, dict] = {}
    for result in per_prompt.values():
        entry = classes.setdefault(result['class'], {'prompts': 0, 'passing': 0})
        entry['prompts'] += 1
        entry['passing'] += result['pass']
    for entry in classes.values():
        entry['holds'] = 2 * entry['passing'] >= entry['prompts']
    conditions = {'passingShareLowerBound': lower >= THRESHOLD, 'allFailUpperBound': upper <= protocol.tau,
                  'classRule': all(entry['holds'] for entry in classes.values())}

    unreviewed = [pid for pid in zero if pid not in labels]
    held = [f'unreviewed-zero-prompt:{pid}' for pid in unreviewed] + [f'unfilled-slot:{slot}' for slot in unfilled] \
        + (['drift-held'] if drift == 'held' else [])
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
            'unfilledSlots': len(unfilled), 'invalidatingEvents': sorted(set(events), key=INVALIDATING_EVENTS.index),
            'driftVerdict': drift, 'verdict': verdict, 'reasons': reasons, 'perPrompt': per_prompt,
            'promotion': 'none', 'executionAuthorization': False}
