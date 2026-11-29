# SPDX-License-Identifier: AGPL-3.0-only
"""GEPA for Braid Lightning (SPEC-072 REQ-005).

Implemented from the description in arXiv 2507.19457 (Agrawal et al., "GEPA: Reflective Prompt Evolution Can
Outperform Reinforcement Learning"): a Pareto front over per-prompt scores, parent sampling weighted by the number
of prompts on which a front member scores best, reflective mutation on a minibatch, acceptance only when the child's
minibatch score beats the parent's, then a full development evaluation. No GEPA or DSPy code is vendored. Until BL.4
the reflection sees content-free reward vectors, `score_case` reasons, refusal codes and the parent text only.

Under SPEC-090 (``selection`` given, REQ-019, SC-024 as decided by the owner on 2026-11-29) a child is accepted
when it survives the paired elimination of `lightning_selection` against its parent on the synchronized elimination
slice, with no replacement test, instead of by minibatch acceptance; generation stops at the OD-7 maximum. The
candidate the run returns comes from one paired selection at the end (seed against every accepted child), with its
replacement test. Without ``selection`` the SPEC-072 behaviour is unchanged.
"""
from __future__ import annotations

import hashlib
import random

from . import lightning_runner as runner_mod
from . import lightning_selection as selection_mod
from .lightning_algorithm import (PROMPTS, QUOTA_STOPS, Algorithm, Session, Stagnation, _now, development_cases,
                                  experiments, rank, render, rescore, score)
from .lightning_resources import CANDIDATE_SCHEMA, MAX_TEXT, ORIGIN_PATH, Candidate, sha256_text

TEMPLATE = PROMPTS / 'gepa_reflection.md'


def template_sha256() -> str:
    return hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()


def per_case(vectors: list[dict]) -> dict[str, float]:
    """Mean first-attempt D4 per case over hosts and repetitions (the front's per-prompt score, SPEC-072 P2)."""
    totals: dict[str, list[int]] = {}
    for v in vectors:
        totals.setdefault(v['caseId'], []).append(bool(v['d4FirstAttempt']))
    return {case: sum(hits) / len(hits) for case, hits in totals.items()}


def dominates(a: dict[str, float], b: dict[str, float], cases: list[str]) -> bool:
    return all(a[c] >= b[c] for c in cases) and any(a[c] > b[c] for c in cases)


def pareto_front(scores: dict[str, dict[str, float]], cases: list[str]) -> list[str]:
    """Candidates no other candidate dominates over the per-case scores; equal score vectors keep the first."""
    front: list[str] = []
    for sha, own in scores.items():
        if any(dominates(other, own, cases) for key, other in scores.items() if key != sha):
            continue
        if any(all(scores[kept][c] == own[c] for c in cases) for kept in front):
            continue
        front.append(sha)
    return front


def weights(front: list[str], scores: dict[str, dict[str, float]], cases: list[str]) -> dict[str, int]:
    """For each front member, the number of prompts on which it reaches the best score among the front."""
    counts = {sha: 0 for sha in front}
    for case in cases:
        best = max(scores[sha][case] for sha in front)
        for sha in front:
            counts[sha] += scores[sha][case] == best
    return counts


def select_parent(front: list[str], scores: dict[str, dict[str, float]], cases: list[str],
                  rng: random.Random) -> str:
    counts = weights(front, scores, cases)
    candidates = [sha for sha in front if counts[sha] > 0]
    return rng.choices(candidates, weights=[counts[sha] for sha in candidates], k=1)[0]


def check_selection_run(selection: dict | None, config: dict) -> None:
    """A SPEC-090 selection scores one host and needs its session cap within the run's rollout budget."""
    if selection is None:
        return
    if len(config['rollout']['hosts']) != 1:
        raise runner_mod.RunnerError('A SPEC-090 selection scores one host', 'selection-hosts')
    if config['budget']['maxRollouts'] < selection['cap']:
        raise runner_mod.RunnerError('The run budget is below the selection cap', 'selection-budget')
    if selection['max_candidates'] < 2:
        raise runner_mod.RunnerError('An optimizer round compares at least two candidates (OD-7 maximum below 2)',
                                     'selection-round-size')
    rounds = config['algorithm']['rounds']
    if config['budget']['maxRollouts'] < selection['cap'] + rounds * selection_mod.round_budget(selection):
        raise runner_mod.RunnerError('The run budget cannot hold every round\'s elimination and the final selection',
                                     'selection-budget')


class GEPA(Algorithm):
    """Reflective prompt evolution with a Pareto front (see module docstring).

    ``evaluator`` and ``scorer`` as for APO; ``seed_vectors`` are the seed's full
    development vectors from the SPEC-071 baseline run (not charged to the arm). ``rng_seed`` fixes parent and
    minibatch sampling so a resumed run repeats its choices. ``selection`` (SPEC-090) holds the paired-selection
    ``configure`` arguments without ``challengers``; it is checked here, before any rollout.
    """
    name = 'gepa'

    def __init__(self, *, evaluator, optimizer: runner_mod.OptimizerChannel, seed_vectors: list[dict], scorer=rescore,
                 rng_seed: int = 0, selection: dict | None = None):
        if not isinstance(optimizer, runner_mod.OptimizerChannel):
            raise runner_mod.RunnerError('Optimizer calls must go through the runner', 'optimizer-bypass')
        self.evaluator = evaluator
        self.optimizer = optimizer
        self.seed_vectors = list(seed_vectors)
        self.scorer = scorer
        self.rng_seed = rng_seed
        if selection is not None:
            selection_mod.check_optimizer_selection(selection)
        self.selection = None if selection is None else dict(selection)

    def run(self, home, config: dict, *, run_id: str, resume: bool = False, replay: bool = False,
            **_ignored) -> dict:
        algo, rollout = config['algorithm'], config['rollout']
        check_selection_run(self.selection, config)
        cases = [c['id'] for c in development_cases()]
        store, seed_record, seed_body, front_sha = self.start(home, config, run_id, self.seed_vectors, resume=resume)
        session = Session(store, config, self.optimizer, self.evaluator, resume=resume, scorer=self.scorer,
                          replay=replay)
        stagnation = Stagnation()
        rng = random.Random(self.rng_seed)
        size = min(algo['minibatch'], len(cases))
        template = template_sha256()

        pool = {seed_record.sha256: {'body': seed_body, 'full': self.seed_vectors, 'record': seed_record.to_dict()}}
        scores = {seed_record.sha256: per_case(self.seed_vectors)}
        front = pareto_front(scores, cases)
        failed_calls = 0
        history = []

        def refresh_front() -> None:
            nonlocal front
            front = pareto_front(scores, cases)
            for sha, node in pool.items():
                record = node['record']
                member = sha in front
                if record['algorithm'] == 'gepa' and record['paretoMember'] != member:
                    record = {**record, 'paretoMember': member, 'createdAt': _now()}
                    self.record(store, Candidate.parse(record))
                    node['record'] = record

        seen = {seed_record.sha256}
        generated: list[tuple[str, str]] = []   # every recorded child (the OD-7 count)
        recorder = selection_mod.SelectionRecorder(session, resumable_stops=QUOTA_STOPS)
        survivors_kept: list[tuple[str, str]] = []   # children that won their round: the final challengers
        frozen = {'seedCandidate': f'sha256:{seed_record.sha256}', 'optimizerTemplate': f'sha256:{template}'}
        stagnation.update(rank(score(self.seed_vectors)))
        for rnd in range(1, algo['rounds'] + 1):
            parent = select_parent(front, scores, cases, rng)
            batch = sorted(rng.sample(cases, size))
            parent_vectors = [v for v in pool[parent]['full'] if v['caseId'] in batch]
            reply = session.call(render(TEMPLATE, prompt_template=pool[parent]['body'],
                                        experiments=experiments(parent_vectors)))
            if reply is None:
                break
            call_id, body, check = reply
            entry = {'round': rnd, 'parent': parent, 'minibatch': batch, 'child': None, 'accepted': False}
            history.append(entry)
            sha = sha256_text(body)
            if not body.strip() or len(body.encode('utf-8')) > MAX_TEXT or sha in seen:
                failed_calls += 1  # not a usable skill body: a failed call, no candidate
            else:
                child_vectors = session.evaluate(body, batch, 1)
                if child_vectors is None:
                    break
                seen.add(sha)
                minibatch = score(child_vectors)
                if self.selection is None:
                    accepted = rank(minibatch) > rank(score(parent_vectors))
                else:   # the round's survivor comes from the paired elimination (SC-024)
                    survivors = selection_mod.session_round(
                        session, recorder, self.selection, [(parent, pool[parent]['body']), (sha, body)],
                        seeds={'rngSeed': self.rng_seed, 'round': rnd}, frozen=frozen,
                        blocking_stops=(*QUOTA_STOPS, 'replay-diverged'))
                    if survivors is None:
                        break
                    accepted = survivors[0] == sha   # ranked first: a tie keeps the parent
                    if accepted:
                        survivors_kept.append((sha, body))
                entry.update(child=sha, accepted=accepted)
                record = {
                    'schema': CANDIDATE_SCHEMA, 'sha256': sha, 'parentSha256': parent, 'originPath': ORIGIN_PATH,
                    'frontMatterSha256': front_sha, 'algorithm': 'gepa', 'round': rnd, 'optimizerCalls': [call_id],
                    'optimizerTemplateSha256': template, 'contaminationCheck': [check],
                    'devScore': {'minibatch': minibatch, 'full': None}, 'paretoMember': False, 'createdAt': _now(),
                    'promotion': 'none', 'executionAuthorization': False}
                candidate = Candidate.parse(record)
                store.write_candidate_text(sha, body)
                self.record(store, candidate)
                generated.append((sha, body))
                if entry['accepted']:
                    full = session.evaluate(body, cases, rollout['repetitions'])
                    if full is None:
                        break  # an accepted child whose full evaluation exceeds the budget is not evaluated
                    record = {**record, 'devScore': {'minibatch': minibatch, 'full': score(full)}, 'createdAt': _now()}
                    self.record(store, Candidate.parse(record))
                    pool[sha] = {'body': body, 'full': full, 'record': record}
                    scores[sha] = per_case(full)
                    refresh_front()
            if self.selection is not None and len(generated) >= self.selection['max_candidates']:
                break   # the OD-7 maximum of candidates is generated
            best_now = max(rank(score(node['full'])) for node in pool.values())
            if stagnation.update(best_now) and rnd < algo['rounds']:
                session.stop = 'no-improvement'
                break

        extra = {}
        if self.selection is None:
            best = max(pool, key=lambda sha: rank(score(pool[sha]['full'])))
            full = score(pool[best]['full'])
        else:
            chosen = selection_mod.session_selection(
                session, recorder, self.selection, (seed_record.sha256, seed_body), survivors_kept,
                seeds={'rngSeed': self.rng_seed}, blocking_stops=(*QUOTA_STOPS, 'replay-diverged'), frozen=frozen)
            best, full, extra = chosen['selected'], None, {'selection': chosen}
        if selection_mod.replay_left_entries(session, recorder):
            session.stop = 'replay-diverged'   # the replay took other choices than the run (unused journal entries)
        return {'algorithm': self.name, 'runId': run_id, 'seedSha256': seed_record.sha256, 'bestSha256': best,
                'bestFull': full, 'seedFull': score(self.seed_vectors),
                'front': list(front), 'rounds': history, 'failedCalls': failed_calls, 'templateSha256': template,
                'rngSeed': self.rng_seed, **extra, **session.finish(run_id), 'executionAuthorization': False}
