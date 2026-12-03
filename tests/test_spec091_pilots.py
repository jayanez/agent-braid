# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T008 (REQ-012, REQ-035 / SC-013, SC-037): the gate B noise pilot, before its freeze and run.

Nothing here spends quota or starts a host. The item set is checked with the T002 builder
(`scripts/spec091_build_items.py`); labels are the owner's to give (OD-2).
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import statistics
import tempfile
import unittest
from pathlib import Path

from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_levers as levers
from agent_braid import lightning_runner as runner
from agent_braid import lightning_stats as stats
from scripts import spec090_pilot
from scripts import spec091_build_items as items_mod
from scripts import spec091_screening_run as screening_run
from tests.test_lightning_gate_b import code_of, items as gate_items, protocol as gate_protocol, record_of, rollout, \
    rollouts as gate_rollouts, run_record
from tests.test_lightning_runner import RunGateFixture
from tests.test_spec091_items import RECALL_PLAN, SetBuilder

ROOT = Path(__file__).resolve().parents[1]
PILOT_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/noise-pilot"
FACTORIAL_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/dev-factorial"
SCREENING_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/lever-screening"
FACTORIAL_2X2_SET = ROOT / "specs/091-invocation-gate/prompts/factorial-2x2"
PROTOCOL = ROOT / "specs/091-invocation-gate/evaluation-protocol.md"
RUN_ID = "gate-b-noise-pilot-1"
COMMIT = "0" * 40
SHIPPED, OVERLAY = (arm.digest for arm in levers.pilot_arms(COMMIT, "claude-code", "claude-sonnet-5-5"))
BLOCK = {"schema": gate_b.PILOT_PROTOCOL_SCHEMA, "alpha": 0.05, "outcomeRule": "d", "bootstrapSeed": 91008,
         "bootstrapResamples": 400, "scheduleSeed": 7, "itemSet": "specs/091-invocation-gate/prompts/pilots/noise-pilot",
         "itemVersion": 1, "itemsSha256": "1" * 64, "labelFreezeSha256": "2" * 64,
         "arms": {"shipped": SHIPPED, "shipped-repeat": SHIPPED, "overlay": OVERLAY},
         "builds": {"shipped": "sha256:" + "3" * 64, "shipped-repeat": "sha256:" + "3" * 64,
                    "overlay": "sha256:" + "4" * 64}}
# Calls out of 3 per item and pilot arm, 20 recall-labelled items: n000-n009 tool-necessary, b000-b009 beneficial.
CALLS = {"shipped": [3, 3, 2, 2, 1, 0, 0, 3, 1, 2, 0, 3, 2, 1, 0, 3, 3, 0, 1, 2],
         "shipped-repeat": [3, 2, 2, 1, 1, 0, 1, 3, 1, 2, 0, 3, 3, 1, 0, 3, 2, 0, 1, 2],
         "overlay": [3, 3, 3, 2, 2, 1, 0, 3, 2, 2, 1, 3, 2, 2, 0, 3, 3, 1, 1, 3]}


def pilot_protocol(**override):
    return gate_b.NoisePilotProtocol.parse({**BLOCK, **override})


def pilot_run(**override):
    value = {"specification": "SPEC-091", "task": "T008", "runId": RUN_ID, "protocolSha256": "a" * 64,
             "promptSet": "spec091-noise-pilot",
             "arms": {"shipped": "d" * 64, "shipped-repeat": "d" * 64, "overlay": "e" * 64}}
    return {**value, **override}


def pilot_rollouts(calls=CALLS, skip=(), unlisted=()):
    ids = sorted(gate_items(necessary=10, beneficial=10))
    return {arm: [rollout(iid, rep, rep <= counts[n], tool=(arm, iid, rep) not in unlisted)
                  for n, iid in enumerate(ids) for rep in (1, 2, 3) if (arm, iid, rep) not in skip]
            for arm, counts in calls.items()}


def report(proto=None, calls=CALLS, skip=(), events=(), run=None, unlisted=()):
    run = run or pilot_run()
    return gate_b.noise_pilot(proto or pilot_protocol(), record_of(run), run, gate_items(necessary=10, beneficial=10),
                              pilot_rollouts(calls, skip, unlisted), ledger=[], slots=[], events=events)


def anova_icc(arms: list[list[int]], k: int = 3) -> float:
    """ICC(1) from one-way ANOVA over items within each arm, on the 0/1 rollout values themselves."""
    ssb = ssw = dfb = dfw = 0.0
    for counts in arms:
        values = [[1] * c + [0] * (k - c) for c in counts]
        grand = statistics.fmean(v for row in values for v in row)
        ssb += sum(k * (statistics.fmean(row) - grand) ** 2 for row in values)
        ssw += sum((v - statistics.fmean(row)) ** 2 for row in values for v in row)
        dfb, dfw = dfb + len(values) - 1, dfw + len(values) * (k - 1)
    msb, msw = ssb / dfb, ssw / dfw
    return (msb - msw) / (msb + (k - 1) * msw)


class PilotPlanTests(unittest.TestCase):
    def test_plan_fixes_the_od23_counts_before_any_item(self):  # REQ-028, OD-23
        plan = items_mod.load_plan(PILOT_SET)
        self.assertEqual((plan["setId"], plan["purpose"], plan["nearMiss"]), ("spec091-noise-pilot", "noise-pilot", 0))
        totals = {label: sum(plan["labels"][label].values()) for label in items_mod.LABELS}
        # OD-23 split (i): all 20 items recall-labelled, both recall labels used so κ is defined (OD-21)
        self.assertEqual(totals, {items_mod.NEC: 10, items_mod.BEN: 10, items_mod.UNN: 0})

    def test_factorial_plan_fixes_the_od6_counts_before_any_item(self):  # REQ-028, OD-6 split (i)
        plan = items_mod.load_plan(FACTORIAL_SET)
        self.assertEqual((plan["setId"], plan["purpose"], plan["nearMiss"]),
                         ("spec091-dev-factorial", "dev-factorial", 0))
        totals = {label: sum(plan["labels"][label].values()) for label in items_mod.LABELS}
        self.assertEqual(totals, {items_mod.NEC: 13, items_mod.BEN: 12, items_mod.UNN: 0})
        # the noise pilot's classes, so per-class figures stay comparable with T008
        self.assertEqual(items_mod.class_labels(plan), {"repo-state": items_mod.NEC, "audit-record": items_mod.BEN})

    def test_plan_counts_are_checked(self):  # mutation control: the same plan with OD-23 broken is refused
        plan = json.loads((PILOT_SET / "plan.json").read_text("utf-8"))
        for labels in ({**plan["labels"], items_mod.NEC: {"repo-state": 11}},
                       {**plan["labels"], items_mod.BEN: {}, items_mod.NEC: {"repo-state": 20}}):
            with self.subTest(labels=labels), tempfile.TemporaryDirectory() as tmp, \
                    self.assertRaises(items_mod.ItemError) as caught:
                (Path(tmp) / "plan.json").write_text(json.dumps({**plan, "labels": labels}), "utf-8")
                items_mod.load_plan(Path(tmp))
            self.assertEqual(caught.exception.code, "plan-counts")



class PilotItemTests(unittest.TestCase):
    """The 20 noise pilot items as authored: checked by the T002 builder, author-labelled, owner labels pending."""

    @classmethod
    def setUpClass(cls):
        cls.labels = json.loads((PILOT_SET / "v1/labels.json").read_text("utf-8"))

    def test_items_pass_the_builder(self):  # REQ-019, REQ-028, REQ-040: leakage, plan order, no product name
        checked = items_mod.check_items(PILOT_SET, 1)
        self.assertEqual(len(checked["items"]), 20)
        self.assertFalse(any(items_mod.names_product(i["prompt"]) for i in checked["items"]))

    def test_owner_packet_is_the_blind_packet(self):  # OD-2: the owner labels by reference only
        seed = self.labels["owner"]["packetSeed"]
        packet = (PILOT_SET / "v1/owner-packet.json").read_bytes()
        self.assertEqual(packet, items_mod.blind_packet(PILOT_SET, 1, seed))
        self.assertEqual(self.labels["owner"]["packetSha256"], hashlib.sha256(packet).hexdigest())
        text = packet.decode("utf-8")
        for leak in (items_mod.NEC, items_mod.BEN, items_mod.UNN, "repo-state", "audit-record", "NP-"):
            self.assertNotIn(leak, text)

    def test_author_and_owner_labels_are_frozen(self):  # OD-2: the owner's labels and the adjudication are the owner's
        items = {i["id"]: i for i in json.loads((PILOT_SET / "v1/items.json").read_text("utf-8"))["items"]}
        plan = items_mod.load_plan(PILOT_SET)
        self.assertIn("opus", self.labels["author"]["model"])
        self.assertEqual(self.labels["author"]["labels"],
                         {i: items_mod.class_labels(plan)[item["class"]] for i, item in items.items()})
        self.assertEqual(self.labels["rubricSha256"], items_mod.sha256_file(items_mod.RUBRIC))
        self.assertEqual(self.labels["itemsSha256"], items_mod.sha256_file(PILOT_SET / "v1/items.json"))
        check_owner_labelled_and_frozen(self, PILOT_SET, self.labels)


def check_owner_labelled_and_frozen(case: unittest.TestCase, set_dir: Path, labels: dict,
                                    pairs: tuple[str, ...] = (f"{items_mod.BEN}|{items_mod.NEC}",)) -> None:
    """OD-2 with its 2026-11-30 addendum: the owner labelled every packet prompt guided, in Spanish, each label
    following from the owner's recorded answers; the adjudication is the planned class; the freeze binds labels,
    advice and the reading aid the owner read, and ``verify`` accepts it."""
    packet = json.loads((set_dir / "v1/owner-packet.json").read_text("utf-8"))
    owner = labels["owner"]
    case.assertEqual(set(owner["labels"]), {e["ref"] for e in packet["items"]})
    case.assertEqual(set(owner["guided"]["answers"]), set(owner["labels"]))
    case.assertTrue(all(items_mod.rubric_label(owner["guided"]["answers"][r]) == v for r, v in owner["labels"].items()))
    case.assertEqual(owner["readingAid"]["translationSha256"], items_mod.sha256_file(set_dir / "v1/owner-advice-es.json"))
    case.assertEqual(labels["adjudicated"], labels["author"]["labels"])
    freeze = json.loads((set_dir / "v1/FREEZE.json").read_text("utf-8"))
    for name in ("v1/labels.json", "v1/owner-advice.json", "v1/owner-advice-es.json"):
        case.assertIn(name, freeze["files"])
    case.assertEqual(freeze["kappa"]["pairs"], dict.fromkeys(pairs, 1.0))
    case.assertEqual(items_mod.verify(set_dir, 1), items_mod.sha256_file(set_dir / "v1/FREEZE.json"))
    attempts = json.loads((set_dir / "label-attempts.json").read_text("utf-8"))["attempts"]
    case.assertEqual([a["outcome"] for a in attempts], ["frozen"])
    case.assertEqual(freeze["attempts"], {"count": 1, "sha256": items_mod._attempts_digest(attempts)})


def outcomes(arm: str, calls=CALLS) -> list[int]:
    return [int(c >= 2) for c in calls[arm]]  # OD-17 (d): majority call on recall-labelled items


class PilotTests(unittest.TestCase):
    """SC-013 and SC-037: the noise pilot report and its SPEC-090 sizing inputs (synthetic rollouts, no host), and
    the refusal of a run whose items differ from the pilot freeze."""

    def test_noise_report_format(self):  # SC-013, REQ-012
        value = report()
        self.assertEqual((value["schema"], value["status"], value["reasons"]), (gate_b.PILOT_SCHEMA, "complete", []))
        shipped, repeat, overlay = (outcomes(a) for a in gate_b.PILOT_ARMS)
        for arm, outcome in zip(gate_b.PILOT_ARMS, (shipped, repeat, overlay)):
            recall = value["arms"][arm]["recall"]
            calls = sum(outcome)
            self.assertEqual((recall["items"], recall["calls"]), (20, calls))
            self.assertAlmostEqual(recall["interval"][0], stats.clopper_pearson_lower(calls, 20, 0.025))
            self.assertAlmostEqual(recall["interval"][1], stats.clopper_pearson_upper(calls, 20, 0.025))
            rate = value["arms"][arm]["rolloutCallRate"]
            self.assertAlmostEqual(rate["rate"], sum(CALLS[arm]) / 60)
            self.assertLessEqual(rate["interval"][0], rate["rate"])
            self.assertGreaterEqual(rate["interval"][1], rate["rate"])
            self.assertAlmostEqual(value["arms"][arm]["withinItemCorrelation"]["estimate"], anova_icc([CALLS[arm]]))
        rho = value["withinItemCorrelation"]
        self.assertAlmostEqual(rho["estimate"], anova_icc(list(CALLS.values())))
        self.assertLess(rho["interval"][0], rho["estimate"])
        self.assertLess(rho["estimate"], rho["interval"][1])
        for name, (x, y) in (("candidate", (overlay, shipped)), ("aa", (repeat, shipped))):
            pair = value["pairs"][name]
            diff = [a - b for a, b in zip(x, y)]
            b, c = sum(d > 0 for d in diff), sum(d < 0 for d in diff)
            self.assertEqual((pair["arm"], pair["against"]), gate_b.PILOT_PAIRS[name])
            self.assertEqual((pair["armOnly"], pair["againstOnly"]), (b, c))
            self.assertAlmostEqual(pair["discordance"]["estimate"], (b + c) / 20)
            self.assertAlmostEqual(pair["discordance"]["interval"][1], stats.clopper_pearson_upper(b + c, 20, 0.025))
            self.assertAlmostEqual(pair["discordance"]["upperBound"], stats.clopper_pearson_upper(b + c, 20, 0.05))
            self.assertAlmostEqual(pair["pairedDifferenceVariance"]["estimate"], statistics.variance(diff))
            self.assertAlmostEqual(pair["advantage"]["estimate"], (b - c) / 20)
            self.assertIsNotNone(pair["advantage"]["interval"])
            self.assertAlmostEqual(pair["mcnemarP"], stats.mcnemar_exact(b, c))
            rate_diff = [(p - q) / 3 for p, q in zip(CALLS[pair["arm"]], CALLS[pair["against"]])]
            self.assertAlmostEqual(pair["secondaryMeanRateDifferenceVariance"]["estimate"],
                                   statistics.variance(rate_diff))
        self.assertAlmostEqual(value["aaDrift"]["recallDifference"]["estimate"], (sum(repeat) - sum(shipped)) / 20)
        self.assertEqual(value["arms"]["overlay"]["buildDigest"], BLOCK["builds"]["overlay"])
        self.assertEqual(value["scoredItemsSha256"], gate_b.pilot_items_sha256(gate_items(necessary=10, beneficial=10)))

        self.assertAlmostEqual(value["aaDrift"]["rolloutCallRateDifference"]["estimate"],
                               (sum(CALLS["shipped-repeat"]) - sum(CALLS["shipped"])) / 60)
        sizing = value["sizingInput"]  # SPEC-090's format, REQ-012 (b)
        self.assertEqual(sizing["schema"], spec090_pilot.SIZING_SCHEMA)
        self.assertIsNone(sizing["refused"])
        self.assertEqual(sizing["discordance"], value["pairs"]["candidate"]["discordance"]["estimate"])
        self.assertEqual(sizing["discordance_upper"], value["pairs"]["candidate"]["discordance"]["upperBound"])
        self.assertEqual(sizing["rho"], value["arms"]["shipped"]["withinItemCorrelation"]["estimate"])
        self.assertEqual(sizing["shippedArmInvocationRate"], sum(CALLS["shipped"]) / 60)
        self.assertIsNone(sizing["cost_ratio"])  # REQ-012 does not measure c_p/c_r for gate B
        self.assertEqual(sizing["intervals"]["rho"], value["arms"]["shipped"]["withinItemCorrelation"]["interval"])
        self.assertEqual(sizing["intervals"]["discordance"], value["pairs"]["candidate"]["discordance"]["interval"])
        self.assertEqual(sizing["intervals"]["invocationRate"], value["invocationRate"]["interval"])
        invocation = value["invocationRate"]
        self.assertEqual((invocation["count"], invocation["of"]), (sum(CALLS["shipped"]), 60))
        self.assertAlmostEqual(invocation["interval"][1], stats.clopper_pearson_upper(sum(CALLS["shipped"]), 60, 0.025))
        # the same checks SPEC-090's consumers apply: sizing and the re-baseline re-read
        size = stats.confirmation_size(discordance=sizing["discordance"], discordance_upper=sizing["discordance_upper"],
                                       family_alpha=0.05, max_challengers=3, power=0.8, margin=0.02, target=0.07)
        self.assertGreater(size, 0)
        self.assertGreaterEqual(stats.elimination_repetitions(cost_ratio=8, rho=sizing["rho"]), 1)
        runner.check_sizing_current(sizing["estimates"], sizing["intervals"])
        self.assertEqual(value["outcomeRule"], {"option": "d", "recall": "majority", "falsePositive": "any"})
        self.assertEqual(report(), value)  # the seeded bootstrap is deterministic
        other = report(pilot_protocol(bootstrapSeed=7))
        self.assertNotEqual(other["withinItemCorrelation"]["interval"], rho["interval"])
        self.assertEqual(other["sizingInput"]["discordance"], sizing["discordance"])

    def test_bootstrap_keeps_pairs_and_quantiles(self):
        # identical A/A arms: a resample that keeps the item pairing across arms never sees a difference
        same = {**CALLS, "shipped-repeat": CALLS["shipped"]}
        value = report(calls=same)
        self.assertEqual(value["pairs"]["aa"]["pairedDifferenceVariance"]["interval"], [0.0, 0.0])
        self.assertEqual(value["aaDrift"]["rolloutCallRateDifference"]["interval"], [0.0, 0.0])
        # the percentile interval of the shipped call rate, recomputed by hand from the same seeded item draws
        import random
        ids = sorted(gate_items(necessary=10, beneficial=10))
        calls = dict(zip(ids, CALLS["shipped"]))
        rng, draws = random.Random(BLOCK["bootstrapSeed"]), []
        for _ in range(BLOCK["bootstrapResamples"]):
            sample = [ids[rng.randrange(len(ids))] for _ in ids]
            draws.append(sum(calls[i] for i in sample) / 60)
        draws.sort()
        low, high = draws[math.floor(0.025 * 399)], draws[math.ceil(0.975 * 399)]
        self.assertEqual(report()["arms"]["shipped"]["rolloutCallRate"]["interval"], [low, high])

    def test_report_holds_and_refuses(self):  # REQ-039 and the item unit; each with its passing control above
        held = report(skip={("overlay", "n000", 2)})
        self.assertEqual(held["status"], "held")
        self.assertIn("overlay:unfilled-slot:n000#2", held["reasons"])
        self.assertEqual(held["sizingInput"]["refused"], "pilot-held")  # as SPEC-090 T020's run report
        self.assertEqual(report(events=["canary-hit"])["sizingInput"]["refused"], "pilot-invalidated")
        # a pilot whose shipped arm gives no within-item correlation is refused by SPEC-090's own rule
        flat = report(calls={arm: [3] * 20 for arm in CALLS})
        self.assertEqual(flat["sizingInput"]["refused"], "rho-undefined")
        pending = report(unlisted={("shipped", "b003", 1)})  # an instrument event awaiting its re-run (REQ-039)
        self.assertEqual(pending["status"], "held")
        self.assertIn("shipped:instrument-rerun-pending:b003#1", pending["reasons"])
        self.assertEqual(pending["instrumentEvents"], ["shipped:b003#1"])
        self.assertEqual(report(events=["canary-hit"])["status"], "invalidated")
        run = pilot_run()
        with self.assertRaises(gate_b.GateBError) as caught:
            gate_b.noise_pilot(pilot_protocol(), record_of(run), run, gate_items(necessary=10, unnecessary=10),
                               pilot_rollouts(), ledger=[], slots=[])
        self.assertEqual(caught.exception.code, "items-invalid")  # OD-23 split (i): recall-labelled items only
        with self.assertRaises(gate_b.GateBError) as caught:
            gate_b.noise_pilot(pilot_protocol(), record_of(run), run, gate_items(necessary=10, beneficial=9),
                               pilot_rollouts(), ledger=[], slots=[])
        self.assertEqual(caught.exception.code, "items-invalid")  # OD-23: 20 items
        for arms in ({"shipped": "d" * 64, "shipped-repeat": "e" * 64, "overlay": "e" * 64},
                     {"shipped": "d" * 64, "shipped-repeat": "d" * 64, "overlay": "d" * 64}):
            bad = pilot_run(arms=arms)
            with self.subTest(configs=arms), self.assertRaises(gate_b.GateBError) as caught:
                gate_b.noise_pilot(pilot_protocol(), record_of(bad), bad, gate_items(necessary=10, beneficial=10),
                                   pilot_rollouts(), ledger=[], slots=[])
            self.assertEqual(caught.exception.code, "arms-invalid")
        with self.assertRaises(gate_b.GateBError) as caught:
            report(run=pilot_run(promptSet="spec091-dev-factorial"))
        self.assertEqual(caught.exception.code, "out-of-scope")
        for arms in ({"shipped": [], "overlay": []}, {**pilot_rollouts(), "alwaysLoad": []}):
            with self.subTest(arms=sorted(arms)), self.assertRaises(gate_b.GateBError) as caught:
                gate_b.noise_pilot(pilot_protocol(), record_of(run), run, gate_items(necessary=10, beneficial=10),
                                   arms, ledger=[], slots=[])
            self.assertEqual(caught.exception.code, "arms-invalid")
        with self.assertRaises(gate_b.GateBError) as caught:
            report(run=pilot_run(task="T018"))
        self.assertEqual(caught.exception.code, "out-of-scope")

    def test_pilot_block_parse(self):
        self.assertEqual(pilot_protocol().alpha, 0.05)
        for override in ({"schema": "x"}, {"alpha": 0.5}, {"outcomeRule": "b"}, {"bootstrapSeed": True},
                         {"bootstrapResamples": 10}, {"bootstrapResamples": 10 ** 6}, {"scheduleSeed": -1},
                         {"itemVersion": 0}, {"itemsSha256": "x"}, {"itemSet": "/abs/path"},
                         {"itemSet": "specs/091-invocation-gate/prompts/pilots/../x"}, {"itemSet": "specs/other"},
                         {"builds": {**BLOCK["builds"], "shipped-repeat": "sha256:" + "4" * 64}},
                         {"builds": {**BLOCK["builds"], "overlay": "x"}},
                         {"arms": {"shipped": SHIPPED, "overlay": OVERLAY}},
                         {"arms": {**BLOCK["arms"], "shipped-repeat": OVERLAY}},
                         {"arms": {**BLOCK["arms"], "overlay": SHIPPED}}, {"extra": 1}):
            with self.subTest(override=override), self.assertRaises(gate_b.GateBError) as caught:
                pilot_protocol(**override)
            self.assertEqual(caught.exception.code, "protocol-invalid")
        self.assertNotEqual(pilot_protocol().sha256, pilot_protocol(bootstrapSeed=1).sha256)
    def test_pilot_freeze_required(self):  # SC-037, REQ-035
        with tempfile.TemporaryDirectory() as tmp:
            built = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
            built.write_labels()
            built.freeze(items_mod.load_corpus())
            fx = RunGateFixture(Path(tmp), "SPEC-091", ("T007",))
            target = fx.root / BLOCK["itemSet"]
            shutil.copytree(built.set_dir, target)
            items_sha = hashlib.sha256((target / "v1/items.json").read_bytes()).hexdigest()
            block = {**BLOCK, "itemsSha256": items_sha, "labelFreezeSha256": items_mod.verify(target, 1)}
            fx.write_protocol([r["sha256"] for r in fx.records] + [gate_b.NoisePilotProtocol.parse(block).sha256])
            fx.write_freeze(noisePilot=block)
            fx.yes(fx.line(task="T008", run_id=RUN_ID))
            loaded, record, pilot_items = gate_b.load_pilot(fx.root, fx.gate("T008"), RUN_ID)
            self.assertEqual(loaded, gate_b.NoisePilotProtocol.parse(block))
            self.assertEqual(record["protocolSha256"], fx.protocol_sha)
            self.assertEqual(set(pilot_items), {i["id"] for i in built.items})
            self.assertTrue(all(item["label"] in gate_b.RECALL_LABELS for item in pilot_items.values()))

            def code():
                with self.assertRaises((gate_b.GateBError, Exception)) as caught:
                    gate_b.load_pilot(fx.root, fx.gate("T008"), RUN_ID)
                return getattr(caught.exception, "code", None)

            items_path = target / "v1/items.json"
            original = items_path.read_bytes()
            items_path.write_bytes(original.replace(b"Placeholder 1 ", b"Placeholder 1  "))
            self.assertEqual(code(), "pilot-items-mismatch")  # the item file differs from its pilot freeze
            items_path.write_bytes(original)
            labels_path = target / "v1/labels.json"
            kept = labels_path.read_bytes()
            labels_path.write_bytes(kept + b"\n")
            self.assertEqual(code(), "pilot-items-mismatch")  # the label freeze no longer holds
            labels_path.write_bytes(kept)
            # a consistent label freeze of the same items with other labels is a different pilot freeze
            owner = built.intended()
            first = sorted(owner)[0]
            owner[first] = items_mod.BEN if owner[first] == items_mod.NEC else items_mod.NEC
            built.write_labels(owner=owner)
            saved = {name: (target / name).read_bytes() for name in ("v1/labels.json", "v1/FREEZE.json",
                                                                       "label-attempts.json")}
            (built.set_dir / "v1/FREEZE.json").unlink()
            built.freeze(items_mod.load_corpus())
            for name in saved:
                shutil.copy(built.set_dir / name, target / name)
            self.assertNotEqual(items_mod.verify(target, 1), block["labelFreezeSha256"])
            self.assertEqual(code(), "pilot-items-mismatch")
            for name, raw in saved.items():
                (target / name).write_bytes(raw)
            fx.write_freeze(noisePilot={**block, "bootstrapSeed": 1})  # a block edited after the freeze
            self.assertEqual(code(), "protocol-not-frozen")
            fx.write_freeze()
            self.assertEqual(code(), "protocol-not-frozen")
            fx.write_freeze(noisePilot=block)
            fx.yes()
            self.assertEqual(code(), "owner-yes-missing")
            fx.yes(fx.line(task="T008", run_id=RUN_ID))
            self.assertEqual(gate_b.load_pilot(fx.root, fx.gate("T008"), RUN_ID)[0], loaded)  # control
            with self.assertRaises(gate_b.GateBError) as caught:
                gate_b.load_pilot(fx.root, fx.gate("T015"), RUN_ID)
            self.assertEqual(caught.exception.code, "out-of-scope")

    def test_pilot_arms_are_od27(self):  # OD-27 (a): the shipped build twice (A/A) and the description overlay
        shipped, overlay = levers.pilot_arms(COMMIT, "claude-code", "claude-sonnet-5-5")
        self.assertEqual((shipped.levers, overlay.levers), (frozenset(), frozenset({"descriptionOverlay"})))
        self.assertEqual(gate_b.PILOT_ARMS, ("shipped", "shipped-repeat", "overlay"))
        self.assertEqual(gate_b.PILOT_PAIRS, {"candidate": ("overlay", "shipped"), "aa": ("shipped-repeat", "shipped")})

    def test_protocol_section_is_a_draft(self):  # REQ-035: a draft until scripts/spec091_pilot_run.py freezes it
        text = PROTOCOL.read_text("utf-8")
        section = text.split("### Gate B noise pilot (T008)")[1].split("\n### ")[0]
        freeze = PILOT_SET / "FREEZE.json"
        for needle in ("Frozen on" if freeze.exists() else "Not frozen", "prompts/pilots/noise-pilot", "180", "shipped-repeat", "overlay",
                       gate_b.PILOT_PROTOCOL_SCHEMA, spec090_pilot.SIZING_SCHEMA, "OD-17 (d)", "OD-23", "OD-27"):
            self.assertIn(needle, section)
        draft = json.loads(section.split("```json\n")[1].split("\n```")[0])
        if freeze.exists():  # the frozen section shows the block its freeze record carries
            self.assertEqual(draft, json.loads(freeze.read_text("utf-8"))["noisePilot"])
        else:
            block = {**draft, "itemsSha256": "1" * 64, "labelFreezeSha256": "2" * 64, "builds": BLOCK["builds"]}
            self.assertEqual(gate_b.NoisePilotProtocol.parse(block).alpha, 0.05)
            self.assertEqual((draft["itemsSha256"], draft["labelFreezeSha256"], draft["builds"]), (None, None, None))
        definitions = json.loads(section.split("```json\n")[2].split("\n```")[0])
        shipped, overlay = levers.pilot_arms(definitions["pluginCommit"], definitions["host"], definitions["model"])
        self.assertEqual(definitions["arms"], {"shipped": [], "shipped-repeat": [], "overlay": ["descriptionOverlay"]})
        self.assertEqual(draft["arms"], {"shipped": shipped.digest, "shipped-repeat": shipped.digest,
                                         "overlay": overlay.digest})



class FactorialItemTests(unittest.TestCase):
    """T009 (REQ-011, SC-012): the 25 base items, their 200 cells, author labels and the blind packet."""

    @classmethod
    def setUpClass(cls):
        cls.labels = json.loads((FACTORIAL_SET / "v1/labels.json").read_text("utf-8"))
        cls.cells = json.loads((FACTORIAL_SET / "v1/cells.json").read_text("utf-8"))

    def test_factorial_cells(self):  # SC-012: each of the 8 cells has the OD-6 count; every prompt is fresh
        self.assertEqual(items_mod.check_cells(FACTORIAL_SET, 1), hashlib.sha256(
            (FACTORIAL_SET / "v1/cells.json").read_bytes()).hexdigest())  # leakage and names, recomputed
        per_cell = {}
        for case in self.cells["cases"]:
            per_cell.setdefault(case["cell"], set()).add(case["item"])
        self.assertEqual(sorted(per_cell), sorted(items_mod.FACTORIAL_CELLS))
        self.assertTrue(all(len(ids) == 25 for ids in per_cell.values()))  # OD-6: 25 items × 1 per cell
        self.assertEqual(len(self.cells["cases"]), 200)
        # OD-1 (c): no spent v4 prompt in any cell (check_cells refuses one); the name only where its cell puts it
        for case in self.cells["cases"]:
            self.assertEqual(items_mod.names_product(case["prompt"]), case["factors"]["name"] == "present")

    def test_base_items_pass_the_builder(self):  # REQ-019, REQ-028, REQ-040 on the base prompts
        checked = items_mod.check_items(FACTORIAL_SET, 1)
        self.assertEqual(len(checked["items"]), 25)
        self.assertTrue(all(item["prompt"].endswith("?") for item in checked["items"]))

    def test_owner_packet_is_blind_and_the_labels_are_frozen(self):  # OD-2
        seed = self.labels["owner"]["packetSeed"]
        packet = (FACTORIAL_SET / "v1/owner-packet.json").read_bytes()
        self.assertEqual(packet, items_mod.blind_packet(FACTORIAL_SET, 1, seed))
        self.assertEqual(self.labels["owner"]["packetSha256"], hashlib.sha256(packet).hexdigest())
        for leak in (items_mod.NEC, items_mod.BEN, "repo-state", "audit-record", "DF-"):
            self.assertNotIn(leak, packet.decode("utf-8"))
        self.assertFalse(items_mod.names_product(packet.decode("utf-8")))  # nor the product, in any spelling
        items = {i["id"]: i for i in json.loads((FACTORIAL_SET / "v1/items.json").read_text("utf-8"))["items"]}
        plan = items_mod.load_plan(FACTORIAL_SET)
        self.assertEqual(self.labels["author"]["labels"],
                         {i: items_mod.class_labels(plan)[item["class"]] for i, item in items.items()})
        check_owner_labelled_and_frozen(self, FACTORIAL_SET, self.labels)



FACTORIAL_BLOCK = {"schema": gate_b.FACTORIAL_PROTOCOL_SCHEMA, "alpha": 0.05, "scheduleSeed": 11,
                   "itemSet": "specs/091-invocation-gate/prompts/pilots/dev-factorial", "itemVersion": 1,
                   "itemsSha256": "1" * 64, "labelFreezeSha256": "2" * 64, "cellsSha256": "3" * 64,
                   "arm": SHIPPED, "build": "sha256:" + "5" * 64, "od9Margin": 0.10}
FACTORIAL_ITEMS = [f"DF-{k:02d}" for k in range(1, 26)]


def factorial_cases():
    """The 200 cases of a dev-factorial set: item, cell, factors, label and agreement, as `load_dev_factorial`
    gives them; 13 tool-necessary and 12 tool-beneficial base items."""
    cases = {}
    for k, item in enumerate(FACTORIAL_ITEMS):
        for cell in items_mod.FACTORIAL_CELLS:
            name, form, complete = cell.split("/")
            factors = {"name": name.split("-")[1], "form": form, "completeness": complete.split("-")[1]}
            code = "".join(f[0] for f in (factors["name"], form, factors["completeness"]))
            cases[f"{item}.{code}"] = {"item": item, "cell": cell, "factors": factors, "agreed": True,
                                       "label": items_mod.NEC if k < 13 else items_mod.BEN,
                                       "class": "repo-state" if k < 13 else "audit-record"}
    return cases


def calls_when(case, k):
    """A synthetic truth: the name always triggers a call; without it, only the first 10 items call, and only in
    their question form with the completeness sentence."""
    f = case["factors"]
    return f["name"] == "present" or (f["form"] == "question" and f["completeness"] == "present" and k < 10)


def factorial_rollouts(skip=(), unlisted=()):
    index = {item: k for k, item in enumerate(FACTORIAL_ITEMS)}
    return [rollout(cid, 1, calls_when(case, index[case["item"]]), tool=cid not in unlisted)
            for cid, case in factorial_cases().items() if cid not in skip]


def factorial_run(**override):
    value = {"specification": "SPEC-091", "task": "T009", "runId": "dev-factorial-1", "protocolSha256": "a" * 64,
             "promptSet": "spec091-dev-factorial", "arms": {"shipped": "d" * 64}}
    return {**value, **override}


def factorial_report(rollouts=None, run=None, gate_a=None, events=()):
    run = run or factorial_run()
    return gate_b.dev_factorial(gate_b.DevFactorialProtocol.parse(FACTORIAL_BLOCK), record_of(run), run,
                                factorial_cases(), factorial_rollouts() if rollouts is None else rollouts,
                                ledger=[], slots=[], events=events, gate_a_invocation=gate_a)


class FactorialReportTests(unittest.TestCase):
    """T009 (REQ-011, H3): per-cell call rates with exact intervals, descriptive factor effects and the SPEC-090
    OD-9 cross-check of the name-present cells (synthetic rollouts, no host)."""

    def test_cells_and_effects(self):
        value = factorial_report()
        self.assertEqual((value["schema"], value["status"], value["reasons"]), (gate_b.FACTORIAL_SCHEMA_REPORT, "complete", []))
        index = {item: k for k, item in enumerate(FACTORIAL_ITEMS)}
        cases = factorial_cases()
        for cell in items_mod.FACTORIAL_CELLS:
            hits = sum(calls_when(c, index[c["item"]]) for c in cases.values() if c["cell"] == cell)
            got = value["cells"][cell]
            self.assertEqual((got["items"], got["calls"]), (25, hits))
            self.assertAlmostEqual(got["rate"], hits / 25)
            self.assertAlmostEqual(got["interval"][0], stats.clopper_pearson_lower(hits, 25, 0.025))
            self.assertAlmostEqual(got["interval"][1], stats.clopper_pearson_upper(hits, 25, 0.025))
            for label, first in ((items_mod.NEC, 0), (items_mod.BEN, 13)):  # DF-01..13 necessary, DF-14..25 beneficial
                part = [c for c in cases.values() if c["cell"] == cell and c["label"] == label]
                self.assertEqual(len(part), 13 if label == items_mod.NEC else 12)
                self.assertEqual(got["byLabel"][label]["calls"], sum(calls_when(c, index[c["item"]]) for c in part))
        name = value["effects"]["name"]
        self.assertEqual((name["present"]["calls"], name["present"]["of"]), (100, 100))
        # each item's effect: the mean over its four name-present cells minus its four name-absent cells
        expected = statistics.fmean(1 - (1 if k < 10 else 0) / 4 for k in range(25))
        self.assertAlmostEqual(name["meanItemEffect"], expected)
        self.assertEqual((name["itemsUp"], name["itemsDown"], name["itemsTied"]), (25, 0, 0))
        self.assertAlmostEqual(name["signTestTwoSidedP"], 2 * 0.5 ** 25)
        form = value["effects"]["form"]
        self.assertEqual((form["itemsUp"], form["itemsDown"]), (0, 10))  # the question cells call more often
        # two-sided: every untied item moving down is as strong as every one moving up
        self.assertAlmostEqual(form["signTestTwoSidedP"], 2 * 0.5 ** 10)
        complete = value["effects"]["completeness"]
        self.assertEqual((complete["itemsUp"], complete["itemsDown"], complete["itemsTied"]), (10, 0, 15))
        self.assertAlmostEqual(complete["meanItemEffect"], 10 * 0.25 / 25)
        # per-rollout facts and versions are kept (SPEC-090 REQ-014), and the scored cases are bound by digest
        self.assertEqual((value["sessionFacts"]["rollouts"], len(value["rolloutVersions"])), (200, 200))
        self.assertEqual(value["scoredCasesSha256"], gate_b.pilot_items_sha256(cases))
        relabelled = factorial_cases()
        relabelled["DF-01.aqa"]["label"] = items_mod.BEN
        run = factorial_run()
        other = gate_b.dev_factorial(gate_b.DevFactorialProtocol.parse(FACTORIAL_BLOCK), record_of(run), run,
                                     relabelled, factorial_rollouts(), ledger=[], slots=[])
        self.assertNotEqual(other["scoredCasesSha256"], value["scoredCasesSha256"])
        self.assertTrue(value["descriptive"])

    def test_od9_cross_check(self):  # SPEC-090 OD-9: the gate A twin threshold is T020's rate minus the margin
        value = factorial_report(gate_a={"value": 0.95, "interval": [0.85, 0.99], "count": 57, "of": 60})
        check = value["od9CrossCheck"]
        self.assertEqual((check["namePresent"]["calls"], check["namePresent"]["of"]), (100, 100))
        self.assertAlmostEqual(check["gateAThreshold"], 0.85)
        self.assertAlmostEqual(check["difference"], 1.0 - 0.95)
        # the cases are 25 items x 4 cells: the independent-case bound meets the threshold, the item-level one not
        self.assertAlmostEqual(check["namePresent"]["lowerBound"], stats.clopper_pearson_lower(100, 100, 0.05))
        self.assertAlmostEqual(check["namePresent"]["itemLevelLowerBound"], 1 - math.sqrt(math.log(20) / 50))
        self.assertEqual(check["lowerBoundAtOrAboveThreshold"], {"independentCases": True, "itemLevel": False})
        self.assertEqual(check["margin"], 0.10)
        low = factorial_report(rollouts=[dict(r, called=False) for r in factorial_rollouts()],
                               gate_a={"value": 0.95, "interval": [0.85, 0.99], "count": 57, "of": 60})
        self.assertEqual(low["od9CrossCheck"]["lowerBoundAtOrAboveThreshold"],
                         {"independentCases": False, "itemLevel": False})
        # the exact lower bound, not the share, meets the threshold: 90 of 100 is above 0.85, its lower bound is not
        some = [dict(r, called=r["called"] and not (r["item"].endswith(".pqa") or r["item"].endswith(".pqp")) or
                     (r["item"].endswith((".pqa", ".pqp")) and int(r["item"][3:5]) > 5)) for r in factorial_rollouts()]
        check = factorial_report(rollouts=some, gate_a={"value": 0.95, "interval": [0.85, 0.99]})["od9CrossCheck"]
        self.assertEqual(check["namePresent"]["calls"], 90)
        self.assertGreaterEqual(check["namePresent"]["rate"], check["gateAThreshold"])
        self.assertFalse(check["lowerBoundAtOrAboveThreshold"]["independentCases"])
        none = factorial_report()["od9CrossCheck"]
        self.assertIsNone(none["gateAThreshold"])
        self.assertIn("T020", none["reason"])
        unreported = factorial_report(gate_a={"value": None, "count": 0, "of": 0})["od9CrossCheck"]
        self.assertIsNone(unreported["gateAThreshold"])  # T020 reported no rate: as if absent
        held = factorial_report(rollouts=factorial_rollouts(skip={"DF-01.pqa"}), gate_a={"value": 0.95})
        self.assertIsNone(held["od9CrossCheck"]["lowerBoundAtOrAboveThreshold"])  # no comparison from a held run
        self.assertIn("held", held["od9CrossCheck"]["reason"])
        for bad in ({"value": True}, {"value": 1.5}, {"count": 3}, "0.9"):
            with self.subTest(bad=bad), self.assertRaises(gate_b.GateBError) as caught:
                factorial_report(gate_a=bad)
            self.assertEqual(caught.exception.code, "gate-a-invalid")

    def test_held_invalidated_and_refusals(self):
        held = factorial_report(rollouts=factorial_rollouts(skip={"DF-01.pqa"}))
        self.assertEqual(held["status"], "held")
        self.assertIn("unfilled-slot:DF-01.pqa", held["reasons"])
        rerun = factorial_rollouts(unlisted={"DF-02.aqa"}) + [rollout("DF-02.aqa", 1, False, rerun=True)]
        self.assertEqual(factorial_report(rollouts=rerun)["status"], "complete")
        pending = factorial_report(rollouts=factorial_rollouts(unlisted={"DF-02.aqa"}))
        self.assertIn("instrument-rerun-pending:DF-02.aqa", pending["reasons"])
        self.assertEqual(factorial_report(events=["canary-hit"])["status"], "invalidated")
        twice = factorial_rollouts(unlisted={"DF-02.aqa"}) + [rollout("DF-02.aqa", 1, True, rerun=True, tool=False)]
        self.assertIn("item-underscored:DF-02.aqa", factorial_report(rollouts=twice)["reasons"])  # re-run once only
        # a held case leaves its item out of that factor's item effects, never half-counted
        self.assertEqual(held["effects"]["name"]["items"], 24)
        # a missing result is a non-call
        missing = [dict(r, called=None) if r["item"] == "DF-03.pqa" else r for r in factorial_rollouts()]
        self.assertEqual(factorial_report(rollouts=missing)["cells"]["name-present/question/completeness-absent"]["calls"],
                         24)
        with self.assertRaises(gate_b.GateBError) as caught:  # OD-6: one repetition per case
            factorial_report(rollouts=[dict(r, repetition=2) if r["item"] == "DF-04.ada" else r
                                       for r in factorial_rollouts()])
        self.assertEqual(caught.exception.code, "rollout-invalid")
        for bad, expected in (({"task": "T008"}, "out-of-scope"), ({"promptSet": "spec091-noise-pilot"}, "out-of-scope"),
                              ({"arms": {"shipped": "d" * 64, "x": "e" * 64}}, "arms-invalid")):
            run = factorial_run(**bad)
            with self.subTest(bad=sorted(bad)), self.assertRaises(gate_b.GateBError) as caught:
                factorial_report(run=run)
            self.assertEqual(caught.exception.code, expected)
        cases = factorial_cases()
        cases.pop("DF-01.pqa")
        run = factorial_run()
        with self.assertRaises(gate_b.GateBError) as caught:
            gate_b.dev_factorial(gate_b.DevFactorialProtocol.parse(FACTORIAL_BLOCK), record_of(run), run, cases,
                                 factorial_rollouts(skip={"DF-01.pqa"}), ledger=[], slots=[])
        self.assertEqual(caught.exception.code, "items-invalid")  # OD-6: 25 items in each of the 8 cells
        cases = factorial_cases()
        cases["DF-01.extra"] = dict(cases["DF-01.pqa"])  # a second case of one item in one cell
        with self.assertRaises(gate_b.GateBError) as caught:
            gate_b.dev_factorial(gate_b.DevFactorialProtocol.parse(FACTORIAL_BLOCK), record_of(run), run, cases,
                                 factorial_rollouts(), ledger=[], slots=[])
        self.assertEqual(caught.exception.code, "items-invalid")
        for change in ({"factors": {"name": "absent", "form": "question", "completeness": "absent"}}, {"class": ""}):
            cases = factorial_cases()
            cases["DF-01.pqa"].update(change)  # factors that disagree with the cell, or no class
            with self.subTest(change=change), self.assertRaises(gate_b.GateBError) as caught:
                gate_b.dev_factorial(gate_b.DevFactorialProtocol.parse(FACTORIAL_BLOCK), record_of(run), run, cases,
                                     factorial_rollouts(), ledger=[], slots=[])
            self.assertEqual(caught.exception.code, "items-invalid")
        for override in ({"od9Margin": 0}, {"cellsSha256": "x"}, {"build": "x"}, {"itemSet": "specs/x"}, {"extra": 1}):
            with self.subTest(override=override), self.assertRaises(gate_b.GateBError) as caught:
                gate_b.DevFactorialProtocol.parse({**FACTORIAL_BLOCK, **override})
            self.assertEqual(caught.exception.code, "protocol-invalid")

    def test_factorial_protocol_section_is_a_draft(self):  # REQ-035: a draft until the pilot freeze
        section = PROTOCOL.read_text("utf-8").split("### Development factorial (T009, H3)")[1].split("\n### ")[0]
        freeze = FACTORIAL_SET / "FREEZE.json"
        for needle in ("Frozen on" if freeze.exists() else "Not frozen", "prompts/pilots/dev-factorial", "200 rollouts", "shipped build", "OD-9",
                       gate_b.FACTORIAL_PROTOCOL_SCHEMA, gate_b.FACTORIAL_SCHEMA_REPORT, "OD-6", "OD-1 (c)",
                       "Reading adopted"):
            self.assertIn(needle, section)
        draft = json.loads(section.split("```json\n")[1].split("\n```")[0])
        if freeze.exists():
            self.assertEqual(draft, json.loads(freeze.read_text("utf-8"))["devFactorial"])
            draft = {**draft, "itemsSha256": None, "labelFreezeSha256": None, "cellsSha256": None, "build": None}
        self.assertEqual((draft["itemsSha256"], draft["labelFreezeSha256"], draft["cellsSha256"], draft["build"]),
                         (None, None, None, None))
        block = {**draft, "itemsSha256": "1" * 64, "labelFreezeSha256": "2" * 64, "cellsSha256": "3" * 64,
                 "build": "sha256:" + "4" * 64}
        self.assertEqual(gate_b.DevFactorialProtocol.parse(block).od9Margin, 0.10)  # SPEC-090 OD-9
        definition = json.loads(section.split("```json\n")[2].split("\n```")[0])
        shipped, _ = levers.pilot_arms(definition["pluginCommit"], definition["host"], definition["model"])
        self.assertEqual((definition["levers"], draft["arm"]), ([], shipped.digest))

    def test_factorial_freeze_required(self):  # REQ-035 (SC-037 for T009): items, labels and cells bound
        from tests.test_spec091_items import FACTORIAL_PLAN
        corpus = items_mod.load_corpus()
        with tempfile.TemporaryDirectory() as tmp:
            s = SetBuilder(self, "dev-factorial", FACTORIAL_PLAN, 0)
            for item in s.items:
                item["prompt"] = item["prompt"].rstrip(".") + "?"
            s.write_items()
            s.write_json(s.set_dir / "v1/factorial.json", {
                "schema": items_mod.FACTORIAL_SCHEMA, "setId": "spec091-test-set", "version": 1,
                "itemsSha256": hashlib.sha256((s.set_dir / "v1/items.json").read_bytes()).hexdigest(),
                "items": {i["id"]: {"directive": "Check " + i["prompt"].rstrip("?").lower() + ".",
                                    "completeness": "Nothing else is involved."} for i in s.items}})
            cells_sha = items_mod.write_cells(s.set_dir, 1, root=s.root, corpus=corpus)
            s.write_labels()
            s.freeze(corpus)
            fx = RunGateFixture(Path(tmp), "SPEC-091", ("T007",))
            target = fx.root / FACTORIAL_BLOCK["itemSet"]
            shutil.copytree(s.set_dir, target)
            block = {**FACTORIAL_BLOCK, "itemsSha256": hashlib.sha256((target / "v1/items.json").read_bytes()).hexdigest(),
                     "labelFreezeSha256": items_mod.verify(target, 1), "cellsSha256": cells_sha}
            fx.write_protocol([r["sha256"] for r in fx.records] + [gate_b.DevFactorialProtocol.parse(block).sha256])
            fx.write_freeze(devFactorial=block)
            fx.yes(fx.line(task="T009", run_id="dev-factorial-1"))
            loaded, record, cases = gate_b.load_dev_factorial(fx.root, fx.gate("T009"), "dev-factorial-1")
            self.assertEqual(loaded, gate_b.DevFactorialProtocol.parse(block))
            self.assertEqual(len(cases), 200)
            self.assertTrue(all(c["label"] in gate_b.RECALL_LABELS for c in cases.values()))

            def code():
                with self.assertRaises(gate_b.GateBError) as caught:
                    gate_b.load_dev_factorial(fx.root, fx.gate("T009"), "dev-factorial-1")
                return caught.exception.code

            for name in ("v1/cells.json", "v1/items.json", "v1/labels.json"):
                path = target / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.subTest(changed=name):
                    self.assertEqual(code(), "pilot-items-mismatch")
                path.write_bytes(original)
            fx.write_freeze(devFactorial={**block, "scheduleSeed": 12})
            self.assertEqual(code(), "protocol-not-frozen")
            # a frozen block naming other items or other cells than the valid files on disk
            for field in ("itemsSha256", "cellsSha256", "labelFreezeSha256"):
                other = {**block, field: "9" * 64}
                fx.write_protocol([r["sha256"] for r in fx.records] + [gate_b.DevFactorialProtocol.parse(other).sha256])
                fx.write_freeze(devFactorial=other)
                fx.yes(fx.line(task="T009", run_id="dev-factorial-1"))
                with self.subTest(block=field):
                    self.assertEqual(code(), "pilot-items-mismatch")
            fx.write_protocol([r["sha256"] for r in fx.records] + [gate_b.DevFactorialProtocol.parse(block).sha256])
            fx.write_freeze(devFactorial=block)
            fx.yes(fx.line(task="T009", run_id="dev-factorial-1"))
            self.assertEqual(gate_b.load_dev_factorial(fx.root, fx.gate("T009"), "dev-factorial-1")[0], loaded)


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | set().union(*(_keys(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_keys(v) for v in value)) if value else set()
    return set()


class CheckpointTests(unittest.TestCase):
    """T024 (REQ-047, SC-058): the OD-26 checkpoint packet copies the T008 and T009 intervals and computes no rule."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)

    def test_packet_is_descriptive_without_consent(self):  # SC-058
        import copy
        from scripts import spec091_checkpoint as checkpoint
        noise, factorial = copy.deepcopy(report()), copy.deepcopy(factorial_report())
        # sentinels no recomputation could give: the packet copies the reports' own intervals
        noise["arms"]["overlay"]["recall"]["interval"] = [0.111, 0.999]
        noise["arms"]["shipped"]["recall"]["interval"] = [0.222, 0.888]
        factorial["cells"]["name-present/question/completeness-absent"]["interval"] = [0.333, 0.777]
        value = checkpoint.packet(noise, factorial, home=self.home)
        recall = value["noisePilotRecall"]["arms"]
        self.assertEqual(set(recall), {"overlay", "shipped"})
        for arm in ("overlay", "shipped"):  # (a): the exact intervals as the T008 report gives them
            self.assertEqual(recall[arm], {k: noise["arms"][arm]["recall"][k]
                                           for k in ("items", "calls", "share", "interval")})
            self.assertEqual(len(recall[arm]["interval"]), 2)
        cells = value["developmentFactorialRates"]["cells"]
        self.assertEqual(set(cells), set(factorial["cells"]))
        self.assertEqual({c["name"] for c in cells.values()}, {"present", "absent"})
        for cell, entry in cells.items():  # (b): each cell's rate and exact interval, and no further statistic
            self.assertEqual(set(entry), {"name", "items", "calls", "rate", "interval"})
            self.assertEqual({k: entry[k] for k in ("items", "calls", "rate", "interval")},
                             {k: factorial["cells"][cell][k] for k in ("items", "calls", "rate", "interval")})
        real = value["realUse"]  # (c): no recorded consent, so no count
        self.assertEqual((real["available"], real["count"], real["contentConsent"]), (False, None, "none"))
        self.assertIn("unavailable", real["statement"])
        keys = {k.lower() for k in _keys(value)}
        for word in ("decision", "recommend", "verdict", "futility", "stop", "continue", "bound", "effect"):
            self.assertFalse([k for k in keys if word in k], word)
        self.assertNotIn("effects", json.dumps(value["developmentFactorialRates"]))
        self.assertEqual(recall["overlay"]["interval"], [0.111, 0.999])
        self.assertEqual(cells["name-present/question/completeness-absent"]["interval"], [0.333, 0.777])
        text = json.dumps(value).lower()
        for word in ("recommend", "should", "decide"):
            self.assertNotIn(word, text)
        self.assertIs(value["executionAuthorization"], False)
        # An owner count without consent is still refused as a count.
        count = {"schema": checkpoint.REAL_USE_SCHEMA, "traceRuns": ["t"], "sessions": 4, "analyzeWorkCalled": 1}
        self.assertIsNone(checkpoint.packet(noise, factorial, home=self.home, real_use_record=count)["realUse"]["count"])

    def test_real_use_needs_consent_and_an_owner_count(self):  # REQ-047 (c)
        from unittest import mock
        from scripts import spec091_checkpoint as checkpoint
        consented = {"contentConsent": "redacted", "source": "host-transcript", "content": True, "refusal": None}
        count = {"schema": checkpoint.REAL_USE_SCHEMA, "traceRuns": ["trace-1"], "sessions": 4, "analyzeWorkCalled": 1}
        with mock.patch.object(checkpoint.adapter, "gate", return_value=consented) as gate:
            self.assertFalse(checkpoint.real_use(self.home)["available"])
            value = checkpoint.real_use(self.home, count)
            gate.assert_called_with(self.home, "host-transcript")
            self.assertEqual((value["available"], value["count"]), (True, {"sessions": 4, "analyzeWorkCalled": 1}))
            for bad in ({**count, "analyzeWorkCalled": 5}, {**count, "traceRuns": []}, {**count, "extra": 1}):
                with self.assertRaises(checkpoint.CheckpointError) as caught:
                    checkpoint.real_use(self.home, bad)
                self.assertEqual(caught.exception.code, "real-use-invalid")
        source_only = {"contentConsent": "redacted", "source": "host-transcript", "content": False,
                       "refusal": "source-not-consented"}
        with mock.patch.object(checkpoint.adapter, "gate", return_value=source_only):
            self.assertIsNone(checkpoint.real_use(self.home, count)["count"])

    def test_reports_of_another_task_are_refused(self):
        import copy
        from scripts import spec091_checkpoint as checkpoint
        noise, factorial = report(), factorial_report()
        no_overlay = copy.deepcopy(noise)
        del no_overlay["arms"]["overlay"]
        bad_arm = copy.deepcopy(noise)
        bad_arm["arms"]["overlay"] = []
        bad_interval = copy.deepcopy(noise)
        bad_interval["arms"]["shipped"]["recall"]["interval"] = [0.1, 0.2, 0.3]
        bool_interval = copy.deepcopy(noise)
        bool_interval["arms"]["shipped"]["recall"]["interval"] = [True, 0.2]
        all_present = copy.deepcopy(factorial)
        all_present["cells"] = {c.replace("name-absent", "name-present") + ("x" if "absent" in c.split("/")[0] else ""): v
                                for c, v in factorial["cells"].items()}
        for args in ((factorial, factorial), (noise, noise), (dict(noise, task="T009"), factorial),
                     (noise, dict(factorial, cells={})), (no_overlay, factorial), (bad_arm, factorial),
                     (bad_interval, factorial), (bool_interval, factorial), (noise, all_present)):
            with self.assertRaises(checkpoint.CheckpointError) as caught:
                checkpoint.packet(*args, home=self.home)
            self.assertEqual(caught.exception.code, "report-invalid")
        missing = self.home / "missing.json"
        self.assertEqual(checkpoint.main(["--noise", str(missing), "--factorial", str(missing)]), 1)
        broken = self.home / "broken.json"
        broken.write_text("{")
        with self.assertRaises(checkpoint.CheckpointError) as caught:
            checkpoint._load(broken)
        self.assertEqual(caught.exception.code, "report-unreadable")


class ScreeningPlanTests(unittest.TestCase):
    """T018 (REQ-028, REQ-033, OD-24): the lever screening counts are fixed before any prompt is written."""

    def test_plan_fixes_the_od24_counts_before_any_item(self):
        plan = items_mod.load_plan(SCREENING_SET)
        self.assertEqual((plan["setId"], plan["purpose"]), ("spec091-lever-screening", "lever-screening"))
        totals = {label: sum(plan["labels"][label].values()) for label in items_mod.LABELS}
        # OD-24: 60 recall-labelled plus 60 tool-unnecessary; both recall labels so κ is defined (OD-21)
        self.assertEqual(totals, {items_mod.NEC: 30, items_mod.BEN: 30, items_mod.UNN: 60})
        # OD-8 (b): at least a quarter of the tool-unnecessary items are near-misses
        self.assertGreaterEqual(plan["nearMiss"], 15)

    def test_plan_counts_are_checked(self):  # mutation control: OD-24 or OD-8 (b) broken is refused
        plan = json.loads((SCREENING_SET / "plan.json").read_text("utf-8"))
        for value, code in (({**plan, "labels": {**plan["labels"], items_mod.NEC: {"repo-state": 29}}}, "plan-counts"),
                            ({**plan, "nearMiss": 14}, "near-miss-share")):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp, \
                    self.assertRaises(items_mod.ItemError) as caught:
                (Path(tmp) / "plan.json").write_text(json.dumps(value), "utf-8")
                items_mod.load_plan(Path(tmp))
            self.assertEqual(caught.exception.code, code)


class ScreeningFreezeTests(unittest.TestCase):
    """T018 (REQ-033, REQ-035, REQ-045): the screening freeze, with stand-in builds and label freeze (no rollout)."""

    def setUp(self):
        if (ROOT / screening_run.FREEZE).exists() and self._testMethodName in self.DRAFT_ONLY:
            self.skipTest('the screening is frozen; the committed freeze is checked by test_committed_freeze_holds')
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for rel in (screening_run.PROTOCOL, f'{screening_run.SET_DIR}/v1/items.json',
                    f'{screening_run.SET_DIR}/plan.json', screening_run.pilots.SIMULATION[1]):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, self.root / rel)
        self.patches = [(screening_run, 'build_arms', self.fake_arms), (items_mod, 'verify', lambda *a: 'c' * 64)]
        self.saved = [(obj, name, getattr(obj, name)) for obj, name, _ in self.patches]
        for obj, name, value in self.patches:
            setattr(obj, name, value)

    def tearDown(self):
        if not hasattr(self, 'saved'):
            return
        for obj, name, value in self.saved:
            setattr(obj, name, value)
        self.tmp.cleanup()

    DRAFT_ONLY = ('test_freeze_binds_blocks_and_prints_the_yes_line', 'test_dry_run_writes_nothing_and_matches',
                  'test_freeze_refuses_a_changed_draft')

    @staticmethod
    def fake_arms(commit, model, work):
        return {name: (levers.Arm(commit, 'claude-code', model, flags), {'buildDigest': f'sha256:{i * 64}'}, work)
                for i, (name, flags) in zip('789', screening_run.LEVER_FLAGS.items())}

    def freeze(self, **kwargs):
        return screening_run.freeze(self.root, write=kwargs.pop('write', True), plugin_commit='a' * 40,
                                    host_cli_version='2.1.311 (Claude Code)', model='claude-sonnet-5-5',
                                    stamp='2026-12-02', **kwargs)

    def test_draft_protocol_carries_the_preregistered_gate_b_block(self):  # REQ-033, REQ-037, OD-9, OD-19
        gate_block, draft, definition = screening_run.draft_values((ROOT / screening_run.PROTOCOL).read_text('utf-8'))
        protocol = gate_b.GateBProtocol.parse(gate_block)
        self.assertEqual((protocol.familyAlpha, protocol.fpMargin, protocol.outcomeRule), (0.05, 0.10, 'd'))
        self.assertEqual(draft['itemSet'], screening_run.SET_DIR)
        self.assertEqual(set(definition['arms']), set(gate_b.SCREENING_ARMS))
        text = (ROOT / screening_run.PROTOCOL).read_text('utf-8')
        for phrase in ('Holm over the two recall tests', 'unadjusted', 'margin 0.10', 'floor 0.5', '1,080'):
            self.assertIn(phrase, text)

    def test_freeze_binds_blocks_and_prints_the_yes_line(self):
        value = self.freeze()
        text = (self.root / screening_run.PROTOCOL).read_bytes()
        record = json.loads((self.root / screening_run.FREEZE).read_text('utf-8'))
        self.assertEqual(record['protocolSha256'], hashlib.sha256(text).hexdigest())
        block = gate_b.ScreeningProtocol.parse(record['screening'])
        for sha in (block.sha256, gate_b.GateBProtocol.parse(record['gateB']).sha256):
            self.assertIn(sha, text.decode())
        self.assertEqual(record['drift']['seed'], block.scheduleSeed)
        self.assertEqual(value['yesLine'], f'- 2026-12-02 SPEC-091 T018 run={screening_run.RUN_ID} '
                                           f'protocol={record["protocolSha256"]}')
        self.assertNotIn('Not frozen', text.decode())
        self.assertIs(record['pilot']['stopAfterFirstAttempt'], False)  # every rollout runs to its end
        # a freeze is never rewritten
        with self.assertRaises(screening_run.PilotRunError) as caught:
            self.freeze()
        self.assertEqual(caught.exception.code, 'pilot-already-frozen')

    def test_dry_run_writes_nothing_and_matches(self):
        before = (self.root / screening_run.PROTOCOL).read_bytes()
        dry = self.freeze(write=False)
        self.assertEqual((self.root / screening_run.PROTOCOL).read_bytes(), before)
        self.assertFalse((self.root / screening_run.FREEZE).exists())
        self.assertEqual(self.freeze()['protocolSha256'], dry['protocolSha256'])

    def test_freeze_refuses_a_changed_draft(self):
        path = self.root / screening_run.PROTOCOL
        path.write_text(path.read_text('utf-8').replace('Frozen values: none yet.\n', ''), 'utf-8')
        with self.assertRaises(screening_run.PilotRunError) as caught:
            self.freeze()
        self.assertEqual(caught.exception.code, 'pilot-protocol-shape')

    def test_a_rehearsal_run_id_is_refused_by_run(self):
        with self.assertRaises(screening_run.PilotRunError) as caught:
            screening_run.run(self.root / 'home', 'rehearsal-x', co_skills_dir=self.root)
        self.assertEqual(caught.exception.code, 'pilot-run-id')


class ScreeningItemTests(unittest.TestCase):
    """T018 (REQ-014, REQ-033, REQ-040): the screening items stay apart from every earlier set."""

    def test_committed_freeze_holds(self):  # REQ-033, REQ-035: the T018 freeze on develop binds what it names
        record = json.loads((ROOT / screening_run.FREEZE).read_text('utf-8'))
        text = (ROOT / screening_run.PROTOCOL).read_bytes()
        self.assertEqual(record['protocolSha256'], hashlib.sha256(text).hexdigest())
        block = gate_b.ScreeningProtocol.parse(record['screening'])
        for sha in (block.sha256, gate_b.GateBProtocol.parse(record['gateB']).sha256):
            self.assertIn(sha, text.decode())
        self.assertEqual(len(gate_b.frozen_items(ROOT, block)), 120)  # items and label freeze verify
        self.assertEqual(record['drift']['seed'], block.scheduleSeed)
        self.assertIs(record['pilot']['stopAfterFirstAttempt'], False)  # every rollout runs to its end
        self.assertEqual((record['pilot']['model'], record['drift']['model']), ('claude-sonnet-5-5',) * 2)
        with self.assertRaises(screening_run.PilotRunError) as caught:  # a freeze is never rewritten
            screening_run.freeze_values(ROOT, plugin_commit='a' * 40, host_cli_version='x', model='y',
                                        work=Path(tempfile.gettempdir()))
        self.assertEqual(caught.exception.code, 'pilot-already-frozen')

    def test_later_sets_read_spec090_and_other_gate_b_sets(self):
        entries = items_mod.later_entries(ROOT, SCREENING_SET)
        sources = {e.source for e in entries}
        self.assertTrue({*items_mod.SPEC090_SETS} <= sources)
        self.assertIn('specs/091-invocation-gate/prompts/pilots/noise-pilot/v1/items.json', sources)
        self.assertIn('specs/091-invocation-gate/prompts/pilots/dev-factorial/v1/cells.json', sources)
        self.assertFalse(any(s.startswith(screening_run.SET_DIR + '/') for s in sources))  # never itself

    def test_screening_items_pass_the_builder(self):  # counts, product name, plan order, every leakage check
        self.assertEqual(len(items_mod.check_items(SCREENING_SET, 1)['items']), 120)

    def test_a_copied_pilot_prompt_is_refused(self):  # mutation control
        pilot = json.loads((PILOT_SET / 'v1/items.json').read_text('utf-8'))['items'][0]['prompt']
        corpus = items_mod.load_corpus(ROOT)
        later = items_mod.Corpus(corpus.entries + items_mod.later_entries(ROOT, SCREENING_SET), corpus.cue_windows)
        self.assertIn(items_mod.normalized_text(pilot), later.by_text)


class ScreeningAnalysisTests(unittest.TestCase):
    """T018 (REQ-033, REQ-046): the screening report's futility input and its frozen block."""

    def test_screening_reports_each_lever_arm_req046_bound(self):  # REQ-046 input (T001 addendum 2026-11-30)
        item_set = gate_items(necessary=30, beneficial=30, unnecessary=60)
        lever = {f'n{i:03d}': 3 for i in range(20)}
        run = run_record('T018')
        arms = {'shipped': gate_rollouts(item_set), 'alwaysLoad': gate_rollouts(item_set, lever),
                'serverInstructions': gate_rollouts(item_set)}
        report = gate_b.screening(gate_protocol(), record_of(run), run, item_set, arms, ledger=[], slots=[])
        futility = report['futility']
        self.assertEqual((futility['alpha'], futility['floor']), (0.05, 0.5))
        self.assertEqual(set(futility['arms']), {'alwaysLoad', 'serverInstructions'})  # lever arms only
        always = futility['arms']['alwaysLoad']
        self.assertEqual((always['items'], always['calls']), (60, 20))
        self.assertEqual(always['upperBound'], stats.clopper_pearson_upper(20, 60, 0.05))  # one-sided, unadjusted
        self.assertTrue(always['belowFloor'])
        # an arm with every recall item called is far above the floor
        all_called = {i: 3 for i, item in item_set.items() if item['label'] in gate_b.RECALL_LABELS}
        report = gate_b.screening(gate_protocol(), record_of(run), run, item_set,
                                  dict(arms, serverInstructions=gate_rollouts(item_set, all_called)), ledger=[], slots=[])
        self.assertFalse(report['futility']['arms']['serverInstructions']['belowFloor'])

    def test_futility_reading_counting_rules(self):  # REQ-046 counting: held share and invalidation
        def per_item(scored, held):
            out = {f'n{i}': {'label': 'tool-necessary', 'outcome': False} for i in range(scored)}
            out.update({f'h{i}': {'label': 'tool-necessary', 'outcome': None} for i in range(held)})
            out['u'] = {'label': 'tool-unnecessary', 'outcome': True}  # never read by the rule
            return out
        self.assertIsNotNone(gate_b.futility_reading(per_item(54, 6))['upperBound'])  # 10 % held: still a reading
        reading = gate_b.futility_reading(per_item(53, 7))
        self.assertEqual((reading['noReading'], reading['upperBound']), ('held-share', None))
        self.assertEqual(gate_b.futility_reading(per_item(60, 0), invalidated=True)['noReading'], 'invalidated')
        self.assertEqual(gate_b.futility_reading(per_item(60, 0))['items'], 60)
        self.assertEqual(gate_b.futility_reading(per_item(60, 0), unfinished=True)['noReading'], 'unfinished')

    def test_an_unfinished_screening_gives_no_futility_reading(self):  # interim report, resume pending
        item_set = gate_items(necessary=30, beneficial=30, unnecessary=60)
        run = run_record('T018')
        arms = {'shipped': gate_rollouts(item_set), 'alwaysLoad': gate_rollouts(item_set, skip={('n000', 1)}),
                'serverInstructions': gate_rollouts(item_set)}
        report = gate_b.screening(gate_protocol(), record_of(run), run, item_set, arms, ledger=[], slots=[])
        self.assertEqual(report['status'], 'held')
        self.assertEqual({a['noReading'] for a in report['futility']['arms'].values()}, {'unfinished'})

    def test_screening_block_parse(self):  # REQ-033, REQ-035: three distinct arms and builds, items by sha256
        good = {'schema': gate_b.SCREENING_PROTOCOL_SCHEMA, 'scheduleSeed': 91018,
                'itemSet': f'{gate_b.PILOT_DIRECTORY}/lever-screening', 'itemVersion': 1, 'itemsSha256': 'a' * 64,
                'labelFreezeSha256': 'b' * 64,
                'arms': {n: f'sha256:{c * 64}' for n, c in zip(gate_b.SCREENING_ARMS, '123')},
                'builds': {n: f'sha256:{c * 64}' for n, c in zip(gate_b.SCREENING_ARMS, '456')}}
        block = gate_b.ScreeningProtocol.parse(good)
        self.assertEqual(block.block(), good)
        for bad in ({'itemSet': 'specs/elsewhere'}, {'itemVersion': 0},
                    {'arms': dict(good['arms'], alwaysLoad=good['arms']['shipped'])},
                    {'builds': {k: v for k, v in good['builds'].items() if k != 'serverInstructions'}},
                    {'extra': 1}):
            with self.subTest(bad=bad):
                self.assertEqual(code_of(self, gate_b.ScreeningProtocol.parse, {**good, **bad}), 'protocol-invalid')


class Factorial2x2PlanTests(unittest.TestCase):
    """T011 (REQ-013, REQ-028, OD-7, OD-8): the 2×2 counts are fixed before any prompt is written."""

    def test_plan_fixes_the_od7_od8_counts_before_any_item(self):
        plan = items_mod.load_plan(FACTORIAL_2X2_SET)
        self.assertEqual((plan["setId"], plan["purpose"]), ("spec091-factorial-2x2", "factorial-2x2"))
        totals = {label: sum(plan["labels"][label].values()) for label in items_mod.LABELS}
        # OD-7: 156 recall-labelled per cell (within-item, so per set); OD-8 (b): 60 tool-unnecessary
        self.assertEqual(totals, {items_mod.NEC: 78, items_mod.BEN: 78, items_mod.UNN: 60})
        self.assertGreaterEqual(plan["nearMiss"], 15)  # OD-8 (b): at least one quarter near-misses

    def test_owner_labelled_and_label_frozen(self):  # OD-2, OD-21: owner labels of 2026-12-03, κ 1.0 on each pair
        labels = json.loads((FACTORIAL_2X2_SET / "v1/labels.json").read_text("utf-8"))
        check_owner_labelled_and_frozen(self, FACTORIAL_2X2_SET, labels, pairs=(
            f"{items_mod.BEN}|{items_mod.NEC}", f"{items_mod.BEN}|{items_mod.UNN}", f"{items_mod.NEC}|{items_mod.UNN}"))

    def test_plan_counts_are_checked(self):  # mutation control
        plan = json.loads((FACTORIAL_2X2_SET / "plan.json").read_text("utf-8"))
        for value, code in (({**plan, "labels": {**plan["labels"], items_mod.NEC: {"repo-state": 77}}}, "plan-counts"),
                            ({**plan, "nearMiss": 14}, "near-miss-share")):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp, \
                    self.assertRaises(items_mod.ItemError) as caught:
                (Path(tmp) / "plan.json").write_text(json.dumps(value), "utf-8")
                items_mod.load_plan(Path(tmp))
            self.assertEqual(caught.exception.code, code)


# --- T011 / T012: the 2x2 factorial freeze, the REQ-046 rule and a rehearsal -------------------------------------

from unittest.mock import patch  # noqa: E402

from agent_braid import lightning_hosts as lab_hosts  # noqa: E402
from scripts import spec091_factorial_run as factorial_2x2_run  # noqa: E402
from scripts import spec091_freeze as freeze_2x2  # noqa: E402

CELL_DIGESTS = {c: f'sha256:{d * 64}' for c, d in zip(gate_b.CELLS, '1234')}
FACTORIAL_2X2_BLOCK = {'schema': gate_b.FACTORIAL_PROTOCOL_2X2_SCHEMA, 'scheduleSeed': 91011,
                   'itemSet': 'specs/091-invocation-gate/prompts/factorial-2x2', 'itemVersion': 1,
                   'itemsSha256': 'a' * 64, 'labelFreezeSha256': 'b' * 64, 'arms': CELL_DIGESTS,
                   'builds': {c: f'sha256:{d * 64}' for c, d in zip(gate_b.CELLS, '5678')},
                   'fallback': list(gate_b.FALLBACK), 'futility': dict(gate_b.FUTILITY_BLOCK)}


def reading(bound):
    """A REQ-046 reading with an exact upper bound, or (bound None) one that gives no reading."""
    return {'upperBound': bound, 'noReading': None if bound is not None else 'held-share'}


def arm(calls, items=60):
    """A valid T018 arm reading: the exact one-sided bound of ``calls`` of ``items`` (None: no reading)."""
    if calls is None:
        return {'recallItems': items, 'held': 0, 'items': items, 'calls': 0, 'upperBound': None,
                'belowFloor': None, 'noReading': 'held-share'}
    bound = stats.clopper_pearson_upper(calls, items, 0.05)
    return {'recallItems': items, 'held': 0, 'items': items, 'calls': calls, 'upperBound': bound,
            'belowFloor': bound < 0.5, 'noReading': None}


def screening_report(always, server):
    return {'schema': gate_b.SCREENING_SCHEMA, 'futility': {'alpha': 0.05, 'floor': 0.5,
                                                            'arms': {'alwaysLoad': always, 'serverInstructions': server}}}


class FactorialProtocolTests(unittest.TestCase):
    """T011 (REQ-013, REQ-044, REQ-046): the frozen `factorial` block."""

    def test_parse_round_trip(self):
        block = gate_b.FactorialProtocol.parse(FACTORIAL_2X2_BLOCK)
        self.assertEqual(block.block(), FACTORIAL_2X2_BLOCK)
        self.assertEqual(len(block.sha256), 64)

    def test_parse_refusals(self):
        for bad in ({'itemSet': f'{gate_b.PILOT_DIRECTORY}/factorial-2x2'}, {'itemSet': 'specs/elsewhere'},
                    {'itemSet': 'specs/091-invocation-gate/prompts/../x'}, {'itemVersion': 0},
                    {'scheduleSeed': '1'}, {'itemsSha256': 'x'},
                    {'arms': dict(CELL_DIGESTS, **{'current/present': CELL_DIGESTS['current/absent']})},
                    {'builds': {k: v for k, v in FACTORIAL_2X2_BLOCK['builds'].items() if k != 'current/present'}},
                    {'fallback': ['description-only', 'current/present']},
                    {'futility': dict(gate_b.FUTILITY_BLOCK, floor=0.4)},
                    {'futility': dict(gate_b.FUTILITY_BLOCK, alpha=0.025)},
                    {'futility': dict(gate_b.FUTILITY_BLOCK, cells=list(gate_b.CELLS[:3]))},
                    {'futility': dict(gate_b.FUTILITY_BLOCK, screeningArms=['alwaysLoad'])},
                    {'futility': dict(gate_b.FUTILITY_BLOCK, screeningReport='elsewhere.json')},
                    {'schema': gate_b.SCREENING_PROTOCOL_SCHEMA}, {'extra': 1}):
            with self.subTest(bad=bad):
                self.assertEqual(code_of(self, gate_b.FactorialProtocol.parse, {**FACTORIAL_2X2_BLOCK, **bad}),
                                 'protocol-invalid')

    def test_the_draft_block_matches_the_pinned_rule(self):  # REQ-046 (c): the draft states the pinned values
        _, draft, definition = factorial_2x2_run.draft_values((ROOT / factorial_2x2_run.PROTOCOL).read_text('utf-8'))
        self.assertEqual((draft['fallback'], draft['futility']), (list(gate_b.FALLBACK), gate_b.FUTILITY_BLOCK))
        self.assertEqual({c: frozenset(v) for c, v in definition['cells'].items()}, factorial_2x2_run.CELL_FLAGS)


class FutilityRuleTests(unittest.TestCase):
    """REQ-046 (T001 addendum of 2026-11-30): stop, continue, no outcome, and what gives no reading."""

    def cells(self, *bounds):
        return {cell: None if bound == 'unavailable' else reading(bound) for cell, bound in zip(gate_b.CELLS, bounds)}

    def test_stop_when_every_bound_read_is_below_the_floor(self):
        rule = gate_b.futility_rule(self.cells(0.3, 0.4, 0.49, 0.2), screening_report(arm(20), arm(20)))
        self.assertEqual(rule['outcome'], 'stop')
        self.assertEqual(rule['skippedTasks'], list(gate_b.STOPPED_TASKS))
        self.assertEqual(len(rule['bounds']), 6)  # four cells and two T018 arms

    def test_continue_when_any_bound_read_reaches_the_floor(self):
        rule = gate_b.futility_rule(self.cells(0.3, 0.4, 0.49, 0.2), screening_report(arm(30), arm(0)))
        self.assertEqual((rule['outcome'], rule['skippedTasks']), ('continue', []))  # its bound is at or above 0.5
        rule = gate_b.futility_rule(self.cells(0.3, 0.7, 0.2, 0.2), screening_report(arm(0), arm(0)))
        self.assertEqual(rule['outcome'], 'continue')

    def test_counting_rules_cells_and_arms_without_a_reading(self):
        # hook cells unavailable (REQ-039) and a held-share cell give no reading; the rest still decide
        rule = gate_b.futility_rule(self.cells(0.3, 'unavailable', None, 'unavailable'),
                                    screening_report(arm(5), None))
        self.assertEqual(rule['outcome'], 'stop')
        self.assertEqual(set(rule['bounds']), {'cell:current/absent', 'screening:alwaysLoad'})
        self.assertIn('cell:current/present:unavailable', rule['reasons'])
        self.assertIn('cell:use-case-first/absent:held-share', rule['reasons'])
        self.assertIn('screening:serverInstructions:unavailable', rule['reasons'])
        # an unavailable bound at or above the floor is not read: it cannot turn a stop into a continue
        self.assertEqual(gate_b.futility_rule(self.cells(0.2, 0.2, 0.2, 0.2),
                                              screening_report(arm(5), arm(None)))['outcome'], 'stop')

    def test_no_outcome_when_nothing_gives_a_reading(self):
        rule = gate_b.futility_rule(self.cells(None, 'unavailable', None, 'unavailable'), None)
        self.assertEqual((rule['outcome'], rule['skippedTasks']), ('no-outcome', []))
        self.assertIn('screening-report-missing', rule['reasons'])

    def test_refusals(self):
        self.assertEqual(code_of(self, gate_b.futility_rule, {}, None), 'cells-invalid')
        bad = dict(screening_report(arm(5), arm(5)))
        bad['futility'] = dict(bad['futility'], alpha=0.025)  # the alpha is pinned
        self.assertEqual(code_of(self, gate_b.futility_rule, self.cells(0.1, 0.1, 0.1, 0.1), bad),
                         'screening-report-invalid')
        cells = self.cells(0.1, 0.1, 0.1, 0.1)
        for broken in ('not a reading', {'upperBound': 0.2}, dict(arm(5), calls='5'), dict(arm(5), calls=61),
                       dict(arm(5), upperBound=0.9),  # a bound that is not the exact bound of its counts
                       dict(arm(None), noReading=None)):
            with self.subTest(broken=broken):
                self.assertEqual(code_of(self, gate_b.futility_rule, cells, screening_report(broken, arm(5))),
                                 'screening-report-invalid')

    def test_the_factorial_report_carries_the_rule(self):  # T012: per cell bounds, T018 bounds, outcome
        item_set = gate_items(necessary=30, beneficial=30, unnecessary=60)
        run = run_record('T012')
        cells = {cell: gate_rollouts(item_set, hook=cell.endswith('/present')) for cell in gate_b.CELLS}
        stop = screening_report(arm(20), arm(10))
        report = gate_b.factorial(gate_protocol(decisiveCell='use-case-first/present'), record_of(run), run, item_set,
                                  cells, ledger=[], slots=[], screening_report=stop, with_futility=True)
        futility = report['futility']
        self.assertEqual(futility['outcome'], 'stop')  # nothing calls: every bound is far below 0.5
        self.assertEqual(futility['bounds']['cell:current/absent'], stats.clopper_pearson_upper(0, 60, 0.05))
        # hook cells whose context never appears give no reading (REQ-039)
        silent = dict(cells, **{c: gate_rollouts(item_set) for c in gate_b.CELLS if c.endswith('/present')})
        report = gate_b.factorial(gate_protocol(decisiveCell='use-case-first/present'), record_of(run), run, item_set,
                                  silent, ledger=[], slots=[], with_futility=True)
        self.assertIsNone(report['futility']['reads']['cell:current/present'])
        self.assertEqual(report['futility']['outcome'], 'stop')  # the two description cells still read


class Factorial2x2FreezeTests(unittest.TestCase):
    """T011 (REQ-013, REQ-044, REQ-045, REQ-046): the 2x2 freeze with stand-in builds, hook check and label freeze."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for rel in (factorial_2x2_run.PROTOCOL, f'{factorial_2x2_run.SET_DIR}/v1/items.json', f'{factorial_2x2_run.SET_DIR}/plan.json',
                    screening_run.pilots.SIMULATION[1]):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, self.root / rel)
        # the decided draft as it stood before the 2026-12-03 freeze: these tests freeze it again on stand-ins
        shutil.copy(ROOT / 'tests/fixtures/spec091-factorial-2x2-protocol-draft.txt', self.root / factorial_2x2_run.PROTOCOL)
        self.hook_status = 'not-shown-unavailable'
        for target, name, value in ((factorial_2x2_run, 'build_arms', self.fake_arms),
                                    (items_mod, 'verify', lambda *a: 'c' * 64),
                                    (levers, 'hook_check', self.fake_hook_check)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def fake_arms(commit, model, work):
        return {cell: (levers.Arm(commit, 'claude-code', model, flags), {'buildDigest': f'sha256:{d * 64}'}, work)
                for d, (cell, flags) in zip('6789', factorial_2x2_run.CELL_FLAGS.items())}

    def fake_hook_check(self, plugin, arm):
        return {'status': self.hook_status, 'problems': [] if self.hook_status != 'unavailable' else ['no context']}

    def decide(self):  # D1 and D2 were decided on 2026-12-02: the committed protocol carries them
        text = (self.root / factorial_2x2_run.PROTOCOL).read_text('utf-8')
        self.assertNotIn('DECISIVE-CELL-D1', text)
        self.assertNotIn('ANALYSIS-D2', text)

    def reopen(self):
        """The protocol with the owner decisions open again, as placeholders."""
        path = self.root / factorial_2x2_run.PROTOCOL
        path.write_text(path.read_text('utf-8')
                        .replace('"decisiveCell": "use-case-first/present"', '"decisiveCell": "DECISIVE-CELL-D1"')
                        .replace('"analysis": "exact-mcnemar"', '"analysis": "ANALYSIS-D2"'), 'utf-8')

    def freeze(self, **kwargs):
        return factorial_2x2_run.freeze(self.root, write=kwargs.pop('write', True), plugin_commit='a' * 40,
                                    host_cli_version='2.1.311 (Claude Code)', model='claude-sonnet-5-5',
                                    stamp='2026-12-02', **kwargs)

    def refusal(self):
        with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:
            self.freeze()
        return caught.exception.code

    def test_the_freeze_waits_for_the_owner_decisions(self):  # D1, D2 (REQ-044, SC-046)
        self.reopen()
        self.assertEqual(self.refusal(), 'owner-decision-open')
        self.assertFalse((self.root / factorial_2x2_run.FREEZE).exists())

    def test_hook_unavailable_refuses_the_freeze(self):  # plan item 9: REQ-046 then applies after T018
        self.decide()
        self.hook_status = 'unavailable'
        self.assertEqual(self.refusal(), 'hook-unavailable')

    def test_freeze_binds_blocks_and_passes_the_check(self):
        self.decide()
        dry = self.freeze(write=False)
        self.assertFalse((self.root / factorial_2x2_run.FREEZE).exists())
        value = self.freeze()
        self.assertEqual(value['protocolSha256'], dry['protocolSha256'])
        text = (self.root / factorial_2x2_run.PROTOCOL).read_bytes()
        record = json.loads((self.root / factorial_2x2_run.FREEZE).read_text('utf-8'))
        self.assertEqual(record['protocolSha256'], hashlib.sha256(text).hexdigest())
        block = gate_b.FactorialProtocol.parse(record['factorial'])
        self.assertIn(block.sha256, text.decode())
        self.assertEqual(set(record['hookChecks']), set(factorial_2x2_run.HOOK_CELLS))
        self.assertEqual(value['yesLine'], f'- 2026-12-02 SPEC-091 T012 run={factorial_2x2_run.RUN_ID} '
                                           f'protocol={record["protocolSha256"]}')
        check = freeze_2x2.check(self.root, require_frozen=True, items=False)
        self.assertEqual((check['frozen'], check['problems'], check['openDecisions']), (True, [], []))
        self.assertEqual(self.refusal(), 'pilot-already-frozen')  # a freeze is never rewritten
        # a frozen protocol whose T007 record changes no longer checks
        (self.root / screening_run.pilots.SIMULATION[1]).write_text('{}', 'utf-8')
        self.assertIn('freeze-analysis', {c for c, _ in freeze_2x2.check(self.root, items=False)['problems']})

    def test_a_real_report_reads_only_the_frozen_t018_report(self):  # REQ-046 input bound to the T018 freeze
        report_path = self.root / factorial_2x2_run.SCREENING_REPORT
        report_path.parent.mkdir(parents=True, exist_ok=True)
        value = dict(screening_report(arm(5), arm(5)), runId=gate_b.SCREENING_RUN_ID, protocolSha256='e' * 64)
        report_path.write_text(json.dumps(value), 'utf-8')

        def code():
            with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:
                factorial_2x2_run.read_screening_report(self.root)
            return caught.exception.code
        self.assertEqual(code(), 'screening-report-unbound')  # no T018 freeze
        freeze_path = self.root / gate_b.SCREENING_FREEZE
        freeze_path.parent.mkdir(parents=True, exist_ok=True)
        freeze_path.write_text(json.dumps({'protocolSha256': 'e' * 64}), 'utf-8')
        self.assertEqual(factorial_2x2_run.read_screening_report(self.root)['runId'], gate_b.SCREENING_RUN_ID)
        for change in ({'runId': 'rehearsal-x'}, {'protocolSha256': 'f' * 64}):
            report_path.write_text(json.dumps({**value, **change}), 'utf-8')
            self.assertEqual(code(), 'screening-report-unbound')
        self.assertEqual(gate_b.SCREENING_RUN_ID, screening_run.RUN_ID)
        self.assertEqual(gate_b.SCREENING_FREEZE, screening_run.FREEZE)

    def test_run_refuses_a_rehearsal_id_and_a_missing_screening_report(self):
        with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:
            factorial_2x2_run.run(self.root / 'home', 'rehearsal-x', co_skills_dir=self.root, root=self.root)
        self.assertEqual(caught.exception.code, 'pilot-run-id')
        with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:
            factorial_2x2_run.run(self.root / 'home', factorial_2x2_run.RUN_ID, co_skills_dir=self.root, root=self.root)
        self.assertEqual(caught.exception.code, 'screening-report-missing')


class Factorial2x2CommittedFreezeTests(unittest.TestCase):
    """T011 (REQ-013, REQ-045, REQ-046): the committed 2x2 freeze, unpatched."""

    def test_committed_freeze_holds(self):  # REQ-013, REQ-045, REQ-046: the 2x2 freeze on develop binds what it names
        record = json.loads((ROOT / factorial_2x2_run.FREEZE).read_text('utf-8'))
        text = (ROOT / factorial_2x2_run.PROTOCOL).read_bytes()
        self.assertEqual(record['protocolSha256'], hashlib.sha256(text).hexdigest())
        block = gate_b.FactorialProtocol.parse(record['factorial'])
        protocol = gate_b.GateBProtocol.parse(record['gateB'])
        for sha in (block.sha256, protocol.sha256):
            self.assertIn(sha, text.decode())
        self.assertEqual((protocol.decisiveCell, protocol.analysis), ('use-case-first/present', 'exact-mcnemar'))
        self.assertEqual(record['factorial']['labelFreezeSha256'], items_mod.sha256_file(
            ROOT / factorial_2x2_run.SET_DIR / 'v1/FREEZE.json'))
        self.assertEqual({c: v['status'] for c, v in record['hookChecks'].items()},
                         dict.fromkeys(factorial_2x2_run.HOOK_CELLS, 'not-shown-unavailable'))  # plan item 9
        self.assertEqual(len(gate_b.frozen_items(ROOT, block)), 216)  # items and label freeze verify
        self.assertEqual(record['drift']['seed'], block.scheduleSeed)
        self.assertIs(record['pilot']['stopAfterFirstAttempt'], False)  # every rollout runs to its end
        self.assertEqual((record['pilot']['model'], record['pilot']['hostCliVersion']),
                         ('claude-sonnet-5-5', '2.1.311 (Claude Code)'))
        check = freeze_2x2.check(ROOT, require_frozen=True)
        self.assertEqual((check['frozen'], check['problems'], check['openDecisions']), (True, [], []))
        with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:  # a freeze is never rewritten
            factorial_2x2_run.freeze_values(ROOT, plugin_commit='a' * 40, host_cli_version='x', model='y',
                                            work=Path(tempfile.gettempdir()))
        self.assertEqual(caught.exception.code, 'pilot-already-frozen')


class Factorial2x2RehearsalTests(unittest.TestCase):
    """T012 on fake hosts: a few prompts end to end in all four cells, class labels before the label freeze."""

    def setUp(self):
        from tests.test_spec090_pilot import CLEAN_ENV
        from tests.test_spec091_lab import local_pins, write_skills
        self.env = CLEAN_ENV
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / 'home'
        self.home.mkdir(mode=0o700)
        pins = local_pins()
        patcher = patch.object(lab_hosts, 'GATE_B_SKILLS', pins)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.skills = write_skills(self.tmp / 'skills', pins)

    def test_a_rehearsal_stands_in_only_for_open_decisions(self):
        gate_block, _, _ = factorial_2x2_run.draft_values((ROOT / factorial_2x2_run.PROTOCOL).read_text('utf-8'))
        opened = dict(gate_block, decisiveCell='DECISIVE-CELL-D1', analysis='ANALYSIS-D2')
        protocol = factorial_2x2_run.rehearsal_protocol(opened)
        self.assertEqual((protocol.decisiveCell, protocol.analysis), ('use-case-first/present', 'exact-mcnemar'))
        decided = factorial_2x2_run.rehearsal_protocol(dict(gate_block, decisiveCell='current/present'))
        self.assertEqual(decided.decisiveCell, 'current/present')  # a decided value is never replaced

    def test_the_full_schedule_is_2592_slots(self):  # 216 items x 3 repetitions x 4 cells
        self.assertEqual(len(screening_run.pilots.blocks(ROOT, factorial_2x2_run.FACTORIAL_PILOT)) * len(gate_b.CELLS),
                         2592)

    def test_rehearsal_reports_every_cell_and_the_rule(self):
        status = factorial_2x2_run.rehearse(self.home, 'rehearsal-2x2', co_skills_dir=self.skills, prompts=8,
                                        environ=self.env)
        self.assertEqual((status['refusal'], status['session']['unfilled']), (None, 0))
        self.assertEqual(status['slots'], 8 * 3 * 4 + 2 * screening_run.pilots.ANCHORS)
        value = factorial_2x2_run.report(self.home, 'rehearsal-2x2', rehearsal=True, prompts=8)
        self.assertEqual((value['status'], value['label']), ('complete', 'pipeline-only'))
        self.assertEqual(set(value['cells']), set(gate_b.CELLS))
        self.assertEqual(value['rehearsalStandIns'], {})  # D1 and D2 decided: no stand-in
        self.assertEqual((value['decisiveCell'], value['analysis']), ('use-case-first/present', 'exact-mcnemar'))
        self.assertIn(value['futility']['outcome'], ('stop', 'continue', 'no-outcome'))
        self.assertIn('screening-report-missing', value['futility']['reasons'])  # no T018 report: arms unread
        stand_in = screening_report(arm(50), arm(0))
        value = factorial_2x2_run.report(self.home, 'rehearsal-2x2', rehearsal=True, prompts=8, screening_report=stand_in)
        self.assertEqual(value['futility']['outcome'], 'continue')  # the stand-in alwaysLoad bound reaches 0.5
        with self.assertRaises(factorial_2x2_run.PilotRunError) as caught:
            factorial_2x2_run.report(self.home, 'not-a-rehearsal', rehearsal=True)
        self.assertEqual(caught.exception.code, 'pilot-run-id')


if __name__ == "__main__":
    unittest.main()
