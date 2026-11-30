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
from tests.test_lightning_gate_b import items as gate_items, record_of, rollout
from tests.test_lightning_runner import RunGateFixture
from tests.test_spec091_items import RECALL_PLAN, SetBuilder

ROOT = Path(__file__).resolve().parents[1]
PILOT_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/noise-pilot"
FACTORIAL_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/dev-factorial"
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


def check_owner_labelled_and_frozen(case: unittest.TestCase, set_dir: Path, labels: dict) -> None:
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
    case.assertEqual(freeze["kappa"]["pairs"], {f"{items_mod.BEN}|{items_mod.NEC}": 1.0})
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

    def test_protocol_section_is_a_draft(self):  # REQ-035: nothing here is frozen
        text = PROTOCOL.read_text("utf-8")
        section = text.split("### Gate B noise pilot (T008)")[1].split("\n### ")[0]
        for needle in ("Not frozen", "prompts/pilots/noise-pilot", "180", "shipped-repeat", "overlay",
                       gate_b.PILOT_PROTOCOL_SCHEMA, spec090_pilot.SIZING_SCHEMA, "OD-17 (d)", "OD-23", "OD-27"):
            self.assertIn(needle, section)
        draft = json.loads(section.split("```json\n")[1].split("\n```")[0])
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


if __name__ == "__main__":
    unittest.main()
