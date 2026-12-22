# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T020: cycle 2 start conditions, ledger, budget, batch run and T022 checks. Fakes only: no host, no model.

``RefusalTests`` runs the real checks on a small scratch repository with a bare ``origin``. Each case breaks one condition and is
repeated without the check that owns it: the refusal must then disappear, so no case passes by accident.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent_braid.lightning_hosts import DeclaredLimit, Profile, Secrets
from scripts import spec080_cycle2 as c2
from scripts import spec080_heldout_runs as driver
from scripts import spec080_prompt_set as prompt_set

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)
EV = c2.EVIDENCE
VERSIONS = {"claude-code": "2.1.300 (Claude Code)", "codex": "codex-cli 0.170.0", "opencode": "2.6.3"}
MODELS = {"claude-code": "claude-model", "codex": "codex-model", "opencode": "claude-agent/claude-model"}
TOOLCHAIN = {"python": "3.12.9", "pip": "25.3", "setuptools": "80.9.0"}
PRICES = {"input": 1.0, "cachedInput": 0.1, "cacheWrite": 1.25, "output": 10.0}
HELDOUT_SET, HELDOUT_FIXTURE = f"{EV}/heldout2-set.json", "tests/fixtures/spec080-heldout2-workspace"


def sha(data: bytes | str) -> str:
    return driver.sha256_bytes(data.encode() if isinstance(data, str) else data)


def git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_CONFIG_GLOBAL": os.devnull}
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                           *args], capture_output=True, text=True, check=True, env=env).stdout.strip()


def returned_answer(skill_sha256: str) -> dict:
    """A set an author could return: synthetic words, so that it overlaps with nothing."""
    rows = []
    for n, slot in enumerate(c2.author_slots(skill_sha256), 1):
        targets = [f"./zone-{n}/{kind}-{i}" + (".json" if kind == "file" else "") for i, kind in enumerate(slot["paths"])]
        words = " ".join(f"word{n}x{i}" for i in range(4))
        rows.append({"id": slot["id"], "language": slot["language"], "targets": targets, "prompt": " ".join([words, *targets])})
    return {"prompts": rows}


class World:
    """A copy of the scratch repository: ``develop`` holds the delegation record, HEAD is a batch branch."""

    template: Path

    @classmethod
    def build_template(cls, root: Path) -> None:
        cls.template = root
        repo = root / "repo"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", str(root / "origin.git")], check=True)
        subprocess.run(["git", "init", "-q", "-b", "develop", str(repo)], check=True)
        git(repo, "remote", "add", "origin", "../origin.git")
        dev = json.loads((ROOT / EV / "dev/dev-set-freeze.json").read_text())
        for name in (*c2.DRIVER_FILES, c2.SKILL, c2.MANIFEST, c2.LEDGER, f"{EV}/t022-author-brief.md",
                     f"{EV}/dev/dev-set-freeze.json", dev["devSet"]["path"]):
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, repo / name)
        shutil.copytree(ROOT / dev["fixture"]["path"], repo / dev["fixture"]["path"])
        for name in ("agent_braid/system_one.py", "agent_braid/cli.py"):
            (repo / name).parent.mkdir(exist_ok=True)
            (repo / name).write_text("# stand-in\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "base")
        (repo / c2.DELEGATION).parent.mkdir(parents=True)
        (repo / c2.DELEGATION).write_text("delegation\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "delegation")
        git(repo, "push", "-q", "origin", "develop")
        git(repo, "checkout", "-q", "-b", "batch")

    def __init__(self, target: Path) -> None:
        shutil.copytree(self.template, target, symlinks=True)
        self.base, self.repo, self.lab = target, target / "repo", target / "lab"
        self.ledger = json.loads((self.repo / c2.LEDGER).read_text())
        self.read("price", {"schema": "spec080-price-reading/v1", "date": "2026-12-27", "model": MODELS["codex"],
                            "perMillionTokens": PRICES, "cacheWriteTier": "lower-verified", "pFirstUsd": 0.05})
        self.read("rate", {"schema": "spec080-rate-reading/v1", "date": "2026-12-27", "usdPerEur": 1.1})
        self.reviews: dict = {name: {} for name in c2.REVIEWS}
        self.auth: dict = {}
        self.path = ""

    def write(self, path: str, value) -> dict:
        data = value if isinstance(value, str) else json.dumps(value)
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(data)
        return {"path": path, "sha256": sha(data)}

    def read(self, name: str, value: dict) -> None:
        self.ledger["readings"][name] = self.write(f"{EV}/dev/{name}-{len(self.ledger['batches'])}.json", value)

    def freeze(self) -> None:
        """Rewrite the manifest hashes after a driver or brief change."""
        manifest = json.loads((self.repo / c2.MANIFEST).read_text())
        manifest["driverFiles"] = c2.driver_files(self.repo)
        manifest["authorBrief"]["sha256"] = sha((self.repo / manifest["authorBrief"]["path"]).read_bytes())
        self.write(c2.MANIFEST, manifest)

    def commit(self, message: str = "change") -> str:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)
        return git(self.repo, "rev-parse", "HEAD")

    def push(self, refspec: str = "batch") -> None:
        git(self.repo, "push", "-q", "origin", refspec)

    def hashes(self, heldout: bool = False) -> dict:
        manifest = json.loads((self.repo / c2.MANIFEST).read_text())
        return c2.batch_hashes(self.repo, git(self.repo, "rev-parse", "HEAD"), manifest, c2.load_sets(self.repo, manifest, heldout))

    def past(self, host: str = "opencode", k: int = 1, status: str = "complete", sessions: int = 20, passed: bool = True, pair=None,
             repeat: bool = False, mode: str = "dev", charge: float = 0.01, record: bool = True, **entry) -> dict:
        """A finished batch in the ledger, with its authorization and batch record in the tree."""
        hosts = [host] if mode == "dev" else list(driver.HOSTS)
        path = (f"{EV}/dev/authorizations/{host}-it{k}{'-repeat' if repeat else ''}.json" if mode == "dev"
                else f"{EV}/t023-authorization-{mode}.json")
        row = {"label": "x", "turns": [{"turn": "first", "chargedUsd": charge, "basis": "usage"}]}
        hashes = self.hashes()
        state = {"ceilingUsd": 9.0, "readings": dict(self.ledger["readings"])}
        done = {"authorization": {**self.write(path, {"past": path}), "commit": "0" * 40}, "mode": mode, "iteration": k, "date": "2026-12-28",
                "pair": pair or {"skill": hashes["skill"], "cliSource": hashes["cliSource"]}, "hashes": hashes, "toolchain": TOOLCHAIN,
                "budget": state, "record": self.write(f"{EV}/dev/batches/{Path(path).stem}.json", {}) if record else None,
                "hosts": {h: {"authorized": self.host(h), "status": status, "passed": passed, "sessions": [row] * sessions} for h in hosts},
                **entry}
        self.ledger["batches"].append(done)
        return done

    @staticmethod
    def host(name: str) -> dict:
        return {"model": MODELS[name], "version": VERSIONS[name], "credentialRoute": c2.CREDENTIAL_ROUTES[name]}

    def heldout(self) -> None:
        """Freeze a synthetic held-out set the way T022 will: data only."""
        skill = (self.repo / c2.SKILL).read_text()
        found, accepted = c2.check_returned_set(json.dumps(returned_answer(sha(skill))), skill, [], [])
        assert not found, found
        for prompt in accepted["prompts"]:
            for target in [] if prompt["missingTarget"] else prompt["targets"]:
                self.write(f"{HELDOUT_FIXTURE}/{target}" + ("" if target.endswith(".json") else "/file.txt"), "{}")
        digest = c2.tree_digest(driver.fixture_files(self.repo / HELDOUT_FIXTURE))
        frozen = {"heldoutSet": self.write(HELDOUT_SET, accepted), "fixture": {"path": HELDOUT_FIXTURE, "treeSha256": digest}}
        manifest = json.loads((self.repo / c2.MANIFEST).read_text())
        manifest["sets"]["held-out"] = f"{EV}/t022.json"
        self.write(c2.MANIFEST, manifest)
        self.write(f"{EV}/t022.json", frozen)
        self.commit("set 2")
        self.write(f"{EV}/t022.json", {**frozen, "digests": self.hashes(True)})

    def authorize(self, host: str = "opencode", k: int = 1, mode: str = "dev", repeat: bool = False, edit=None, push: bool = True) -> None:
        """Commit the base state, then the authorization alone, and push. ``edit`` changes the record before its commit."""
        hosts = [host] if mode == "dev" else list(driver.HOSTS)
        original = f"{EV}/dev/authorizations/{host}-it{k}.json"
        self.path = f"{EV}/t023-authorization-{mode}.json" if mode != "dev" else original.replace(".json", "-repeat.json") if repeat else original
        self.write(c2.LEDGER, self.ledger)
        self.commit("state")
        hashes = self.hashes(mode != "dev")
        reviews = {}
        for name, covered in c2.REVIEWS.items():
            review = {"schema": "spec080-review-record/v1", "independent": True, "reviewer": "model", "pullRequest": 1,
                      "openConfirmedFindings": 0, "covers": {k: hashes[k] for k in covered}, **self.reviews[name]}
            reviews[name] = self.write(f"{EV}/review/cycle2-{name}.json", review)
        base = self.commit("reviews")
        delegation = git(self.repo, "rev-list", "--reverse", "HEAD", "--", c2.DELEGATION).split()[0]
        self.auth = {"schema": "spec080-batch-authorization/v1", "mode": mode, "hosts": {h: self.host(h) for h in hosts},
                     "iteration": k if mode == "dev" else None, "repeatOf": original if repeat else None, "branch": "batch",
                     "baseCommit": base, "maxSessions": c2.MODES[mode]["sessions"],
                     "delegation": {"commit": delegation, "sha256": sha((self.repo / c2.DELEGATION).read_bytes()), "changeNote": None},
                     "hashes": hashes, "toolchain": TOOLCHAIN, "reviews": reviews, "executionAuthorization": False}
        if edit:
            edit(self.auth)
        self.write(self.path, self.auth)
        self.commit("authorization")
        if push:
            self.push()

    def gate(self, now: datetime = NOW) -> c2.Batch:
        return c2.gate(str(self.repo / self.path), self.repo, self.repo, self.lab, now)

    def set_auth(self, **changes):
        return lambda auth: auth.update(changes)

    def on_develop(self, path: str, data: str) -> None:
        """Commit one file on origin/develop, then merge develop into the batch branch."""
        git(self.repo, "checkout", "-q", "develop")
        self.write(path, data)
        self.commit("develop change")
        self.push("develop")
        git(self.repo, "checkout", "-q", "batch")


def setUpModule() -> None:
    root = Path(tempfile.mkdtemp(prefix="spec080-cycle2-test-")).resolve()
    unittest.addModuleCleanup(shutil.rmtree, root, True)
    World.build_template(root)


class Scratch(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.count = 0

    def world(self) -> World:
        self.count += 1
        # readings are untracked files of the copy until ``authorize`` commits them
        return World(self.tmp / f"w{self.count}")

    def refused(self, code: str, call, *args, **kwargs) -> str:
        with self.assertRaises(driver.DriverRefusal) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return str(caught.exception)


# ----------------------------------------------------------------------------
# One case per refusal: (code, owning check, how to break the world)
# ----------------------------------------------------------------------------
def alone(w):
    w.authorize(edit=lambda auth: w.write("extra.txt", "x"))


def sibling(w):
    w.authorize()
    git(w.repo, "checkout", "-q", "-b", "other", "HEAD~1")
    w.write(f"{EV}/dev/authorizations/claude-code-it1.json", {"other": 1})
    w.commit()
    w.push("other")
    git(w.repo, "checkout", "-q", "batch")


def unlisted(w):
    w.write(f"{EV}/dev/authorizations/claude-code-it1.json", {"never": "started"})
    w.authorize()


def delegation_changed(w):
    w.on_develop(c2.DELEGATION, "changed\n")
    w.authorize()


def delegation_recreated(w):
    git(w.repo, "checkout", "-q", "develop")
    git(w.repo, "rm", "-q", c2.DELEGATION)
    git(w.repo, "commit", "-qm", "remove")
    w.on_develop(c2.DELEGATION, "delegation\n")
    w.authorize()


def delegation_elsewhere(w):
    """The branch starts before the commit that adds the record on develop."""
    git(w.repo, "checkout", "-q", "-B", "batch", "develop~1")
    w.write(c2.DELEGATION, "delegation\n")
    w.authorize()


def driver_edited(w):
    w.write("scripts/spec080_heldout_runs.py", "# changed\n")
    w.authorize()


def brief_edited(w):
    w.write(f"{EV}/t022-author-brief.md", "changed\n")
    w.authorize()


def brief_refrozen_after_first_batch(w):
    w.past()
    w.write(f"{EV}/t022-author-brief.md", "changed\n")
    w.freeze()
    w.authorize(host="claude-code")


def overlap(w):
    prompt = json.loads((w.repo / EV / "dev/dev-set.json").read_text())["prompts"][0]["prompt"]
    w.write(c2.SKILL, (w.repo / c2.SKILL).read_text() + "\n" + prompt + "\n")
    w.authorize()


def started(w):
    w.authorize()
    marker = w.lab / "started" / f"{sha((w.repo / w.path).read_bytes())}.json"
    marker.parent.mkdir(parents=True)
    marker.write_text("{}")


def result_exists(w):
    w.write(f"{EV}/dev/results/opencode-it1.json", {})
    w.authorize()


def voids(w):
    w.past(host="claude-code", status="voided", passed=False, sessions=1)
    w.past(host="opencode", status="voided", passed=False, sessions=1)
    w.authorize(repeat=True)


def host_voids(w):
    w.past(host="opencode", status="voided", passed=False, sessions=1, pair={"skill": "0", "cliSource": "0"})
    w.past(host="claude-code", passed=True)
    w.past(host="opencode", k=2, status="voided", passed=False, sessions=1)
    w.authorize(k=2, repeat=True)


def pair_used(w):
    w.past()
    w.authorize(k=2)


def repeat_of_scored(w):
    w.past(status="incomplete", passed=False, sessions=5)
    w.authorize(repeat=True)


def repeat_on_another_pair(w):
    w.past(status="voided", passed=False, sessions=1, pair={"skill": "0", "cliSource": "0"})
    w.authorize(repeat=True)


OTHER = {"skill": "0", "cliSource": "0"}


def session_cap(w):
    w.past(host="claude-code", sessions=41, pair=OTHER)  # 41 + 20 > 60, with iterations left
    w.authorize(host="claude-code", k=2)


def failed_sessions_count(w):
    w.past(host="claude-code", sessions=20, pair=OTHER)
    w.past(host="claude-code", k=2, status="incomplete", passed=False, sessions=21, pair=OTHER)
    w.authorize(host="claude-code", k=3)


def iteration_cap(w):
    for k in (1, 2, 3):
        w.past(host="claude-code", k=k, sessions=1, pair=OTHER)
    w.authorize(host="claude-code", k=4)


def no_reading(name):
    def broken(w):
        w.ledger["readings"][name] = None
        w.authorize()
    return broken


def price(**changes):
    def broken(w):
        ref = json.loads((w.repo / w.ledger["readings"]["price"]["path"]).read_text())
        w.read("price", {**ref, **changes})
        w.authorize(host="codex")
    return broken


def codex_spent(w):
    """D is 9.00 - 31 x 0.15 = 4.35; 3.40 spent leaves less than the 1.00 of a full batch."""
    w.past(host="codex", sessions=20, charge=0.05, pair=OTHER)
    w.past(host="codex", k=2, sessions=20, charge=0.05, pair=OTHER)
    w.ledger["batches"][0]["hosts"]["codex"]["sessions"] = [{"label": "x", "turns": [
        {"turn": "other", "chargedUsd": 2.40 / 20, "basis": "usage"}]}] * 20
    w.authorize(host="codex", k=3)


def rate_changed(w):
    w.past(host="claude-code")
    w.read("rate", {"schema": "spec080-rate-reading/v1", "date": "2026-12-28", "usdPerEur": 0.9})
    w.authorize()


def readings_changed(w):
    w.past(host="claude-code")
    w.read("retry", {"schema": "spec080-retry-reading/v1", "codexVersion": "0.170.0", "modelSessions": 0, "pRetryUsd": 0.01})
    w.authorize()


def review(name, **changes):
    def broken(w):
        w.reviews[name] = changes
        w.authorize()
    return broken


def frozen_path(w):
    w.write("agent_braid/system_one.py", "# touched\n")
    w.authorize()


def record(host="opencode", **changes):
    return lambda w: w.authorize(host=host, edit=w.set_auth(**changes))


def route(host, **changes):
    return lambda w: w.authorize(host=host, edit=lambda a: a["hosts"][host].update(changes))


def t023(mode="probe", skip=None, before=None, edit=None):
    """A T023 batch after a passing development batch per host."""
    def broken(w):
        w.heldout()
        for host in driver.HOSTS:
            w.past(host=host, passed=host != skip)
        if before:
            before(w)
        w.authorize(mode=mode, edit=edit)
    return broken


REFUSALS = [
    ("authorization-commit-not-alone", c2.check_authorization_commit, alone),
    ("base-mismatch", c2.check_authorization_commit, record(baseCommit="0" * 40)),
    ("branch-mismatch", c2.check_authorization_commit, record(branch="another")),
    ("authorization-not-pushed", c2.check_authorization_commit, lambda w: (w.push(), w.authorize(push=False))),
    ("delegation-missing", c2.check_delegation, delegation_recreated),
    ("delegation-not-ancestor", c2.check_delegation, delegation_elsewhere),
    ("delegation-mismatch", c2.check_delegation, lambda w: w.authorize(edit=lambda a: a["delegation"].update(sha256="0" * 64))),
    ("delegation-changed", c2.check_delegation, delegation_changed),
    ("authorization-sibling", c2.check_chain, sibling),
    ("authorization-unlisted", c2.check_chain, unlisted),
    ("ledger-batch-open", c2.check_chain, lambda w: (w.past(record=False, pair=OTHER), w.authorize(k=2))),
    ("previous-results-missing", c2.check_chain, lambda w: (w.past(pair=OTHER)["record"].update(sha256="0" * 64), w.authorize(k=2))),
    ("driver-changed", c2.check_hashes, driver_edited),
    ("brief-changed", c2.check_hashes, brief_edited),
    ("hash-mismatch", c2.check_hashes, lambda w: w.authorize(edit=lambda a: a["hashes"].update(skill="0" * 64))),
    ("cycle-set-overlap", c2.check_overlap, overlap),
    ("changed-after-first-batch", c2.check_freeze_unchanged, brief_refrozen_after_first_batch),
    ("authorization-already-started", c2.check_repeats, started),
    ("evidence-exists", c2.check_repeats, result_exists),
    ("two-voided-batches", c2.check_repeats, voids),
    ("two-voided-batches", c2.check_repeats, host_voids),
    ("pair-already-used", c2.check_repeats, pair_used),
    ("repeat-not-allowed", c2.check_repeats, repeat_of_scored),
    ("repeat-not-allowed", c2.check_repeats, repeat_on_another_pair),
    ("session-cap", c2.check_caps, session_cap),
    ("session-cap", c2.check_caps, failed_sessions_count),
    ("iteration-cap", c2.check_caps, iteration_cap),
    ("iteration-order", c2.check_caps, lambda w: w.authorize(k=2)),
    ("price-reading-missing", c2.check_budget, no_reading("price")),
    ("rate-reading-missing", c2.check_budget, no_reading("rate")),
    ("price-reading-missing", c2.check_budget, price(perMillionTokens={**PRICES, "cacheWrite": None})),
    ("price-reading-model", c2.check_budget, price(model="another")),
    ("reading-date", c2.check_budget, price(date="2026-12-26")),
    ("codex-cap", c2.check_budget, price(cacheWriteTier="unknown")),  # the starting prices: R alone passes the ceiling
    ("codex-cap", c2.check_budget, codex_spent),
    ("ceiling-changed", c2.check_budget, rate_changed),
    ("readings-changed", c2.check_budget, readings_changed),
    ("review-missing", c2.check_reviews, review("T020", independent=False)),
    ("review-open-findings", c2.check_reviews, review("T019", openConfirmedFindings=1)),
    ("review-stale", c2.check_reviews, review("pair", covers={"skill": "0" * 64, "cliSource": "0" * 64})),
    ("credential-route", c2.check_routes, route("claude-code", credentialRoute="api-key")),
    ("credential-route", c2.check_routes, route("opencode", model="anthropic/claude-model")),
    ("frozen-path-touched", c2.check_frozen_paths, frozen_path),
    ("heldout-freeze-mismatch", c2.check_hashes, t023(before=lambda w: w.write(f"{EV}/t022.json", {
        **json.loads((w.repo / EV / "t022.json").read_text()), "digests": {}}))),
    ("development-not-confirmed", c2.check_t023, t023(skip="codex")),
    ("confirmation-versions", c2.check_t023, t023(edit=lambda a: a["hosts"]["claude-code"].update(version="2.1.301"))),
    ("probe-not-clean", c2.check_t023, t023(mode="run")),
    ("probe-not-clean", c2.check_t023, t023(mode="run", before=lambda w: w.past(mode="probe", sessions=1, status="incomplete"))),
    ("session-cap", c2.check_caps, t023(mode="run", before=lambda w: w.past(mode="probe", sessions=2))),
]


class RefusalTests(Scratch):
    def one(self, case) -> list[str]:
        """What is wrong with one case: the full gate must refuse with its code, and not without the check that owns it."""
        number, (code, owner, broken) = case
        w, wrong = World(self.tmp / f"case{number}"), []
        broken(w)
        ledger = (w.repo / c2.LEDGER).read_bytes()
        batch = c2.load_batch(str(w.repo / w.path), w.repo, w.repo, w.lab, NOW)
        for checks, expected in ((c2.CHECKS, True), (tuple(c for c in c2.CHECKS if c is not owner), False)):
            try:
                c2.run_checks(batch, checks)
                found = None
            except driver.DriverRefusal as refusal:
                found = refusal.code
            if (found == code) is not expected:
                wrong.append(f"case {number} {code}: {found} with{'' if expected else 'out'} {owner.__name__}")
        if (w.repo / c2.LEDGER).read_bytes() != ledger:
            wrong.append(f"case {number} {code}: the ledger changed")
        shutil.rmtree(w.base)
        return wrong

    def test_every_refusal_and_its_mutation_control(self):
        with ThreadPoolExecutor(8) as pool:  # each case waits on git
            wrong = [line for lines in pool.map(self.one, enumerate(REFUSALS)) for line in lines]
        self.assertEqual(wrong, [])


class GateTests(Scratch):
    def test_a_correct_record_passes_for_every_mode_and_host(self):
        for host in driver.HOSTS:
            with self.subTest(host=host):
                w = self.world()
                w.authorize(host=host)
                batch = w.gate()
                self.assertEqual((batch.hosts, batch.mode, len(batch.prompts["set"]["prompts"])), ([host], "dev", 20))
        for mode, before in (("probe", None), ("run", lambda w: w.past(mode="probe", sessions=1))):
            with self.subTest(mode=mode):
                w = self.world()
                t023(mode, before=before)(w)
                self.assertEqual((w.gate().hosts, len(w.gate().prompts["set"]["prompts"])), (list(driver.HOSTS), 10))

    def test_every_check_has_a_case(self):
        self.assertEqual({owner for _, owner, _ in REFUSALS}, set(c2.CHECKS))

    def test_a_dirty_tree_a_moved_head_and_a_lab_inside_the_repository_are_refused(self):
        w = self.world()
        w.authorize()
        (w.repo / "untracked.txt").write_text("x")
        self.refused("tree-dirty", w.gate)
        (w.repo / "untracked.txt").unlink()
        w.gate()
        record_path = str(w.repo / w.path)
        self.refused("lab-inside-repository", c2.gate, record_path, w.repo, w.repo, w.repo / "lab", NOW)
        clone = w.base / "clone"
        git(w.base, "clone", "-q", "--no-local", str(w.repo), str(clone))
        c2.gate(record_path, w.repo, clone, w.lab, NOW)
        git(clone, "checkout", "-q", "--detach", "HEAD~1")
        self.refused("head-differs", c2.gate, record_path, w.repo, clone, w.lab, NOW)

    def test_a_voided_batch_is_repeated_once_with_its_own_record(self):
        w = self.world()
        w.past(status="voided", passed=False, sessions=1)
        w.authorize(repeat=True)
        batch = w.gate()
        self.assertTrue(batch.path.endswith("/opencode-it1-repeat.json"))
        self.assertTrue(batch.evidence_path("opencode").endswith("/dev/results/opencode-it1-repeat.json"))
        w = self.world()
        w.past(status="voided", passed=False, sessions=1)
        w.past(repeat=True, status="incomplete", passed=False, sessions=4)
        w.authorize(repeat=True)
        self.refused("authorization-commit-not-alone", w.gate)  # the record exists: a second repeat has no file name

    def test_a_changed_delegation_needs_a_new_record_with_a_merged_note(self):
        def world(**changes):
            w = self.world()
            old = sha("delegation\n")
            note = {"schema": "spec080-delegation-change/v1", "date": "2026-12-28", "fromSha256": old,
                    "toSha256": sha("changed\n"), "change": "what changed", **changes}
            path = f"{EV}/delegation-change-20261228.json"
            git(w.repo, "checkout", "-q", "develop")
            w.write(c2.DELEGATION, "changed\n")
            ref = w.write(path, note)
            git(w.repo, "add", c2.DELEGATION, path)
            git(w.repo, "commit", "-qm", "delegation change")
            w.push("develop")
            git(w.repo, "checkout", "-q", "batch")
            git(w.repo, "merge", "-q", "--ff-only", "develop")
            w.authorize(edit=lambda a: a["delegation"].update(changeNote=ref))
            return w
        world().gate()
        for changes in ({"fromSha256": "0" * 64}, {"toSha256": "0" * 64}, {"date": "2026-12-27"}, {"change": ""}):
            with self.subTest(changes=changes):
                self.refused("delegation-note-invalid", world(**changes).gate)
        # an authorization that was already pushed when the record changed on develop stays dead
        w = self.world()
        w.authorize()
        w.gate()
        w.on_develop(c2.DELEGATION, "changed\n")
        self.refused("delegation-changed", w.gate)

    def test_the_065_paths_are_free_after_the_issuance_ends(self):
        w = self.world()
        w.past(host="claude-code")  # the price reading is dated the day before the first batch, not before this one
        frozen_path(w)
        self.refused("frozen-path-touched", w.gate, c2.FROZEN_065_UNTIL - timedelta(seconds=1))
        w.gate(c2.FROZEN_065_UNTIL)

    def test_the_frozen_paths_are_the_twelve_of_the_qualification(self):
        self.assertEqual(len(set(c2.FROZEN_065)), 12)
        for path in c2.FROZEN_065:
            self.assertTrue((ROOT / path).is_file(), path)

    def test_a_malformed_record_is_refused(self):
        w = self.world()
        w.authorize()
        good = w.auth
        c2.parse_authorization(w.path, good)
        broken = [{"executionAuthorization": True}, {"maxSessions": 21}, {"mode": "probe"}, {"iteration": 2}, {"repeatOf": "x"},
                  {"hosts": {}}, {"toolchain": {**TOOLCHAIN, "pip": "$(x)"}}, {"reviews": {}}, {"extra": 1}, {"schema": "v0"}]
        for change in broken:
            with self.subTest(change=change):
                self.refused("authorization-shape", c2.parse_authorization, w.path, {**good, **change})
        for path in ("x.json", f"{EV}/dev/authorizations/gemini-it1.json", f"{EV}/dev/authorizations/codex-it1-repeat-repeat.json",
                     f"{EV}/t023-authorization-run-repeat.json"):
            self.refused("authorization-path", c2.parse_authorization, path, good)

    def test_set_2_is_needed_for_t023(self):
        w = self.world()
        w.authorize()
        self.refused("set-not-frozen", c2.load_sets, w.repo, json.loads((w.repo / c2.MANIFEST).read_text()), True)


# ----------------------------------------------------------------------------
# Build, versions and receipt
# ----------------------------------------------------------------------------
class BuildTests(Scratch):
    def setUp(self):
        super().setUp()
        self.w = self.world()
        self.w.authorize(edit=self.w.set_auth(toolchain={**TOOLCHAIN, "python": platform.python_version(),
                                                         "pip": c2.package_version("pip")}))
        self.batch = self.w.gate()
        self.plugin = self.tmp / "plugin"
        skill = (self.w.repo / c2.SKILL).read_bytes()
        for name, data in {"launch": b"#!/bin/sh\n", "skills/harness/SKILL.md": skill, "other/harness/SKILL.md": skill,
                           "provenance.json": json.dumps({"sourceDirty": False, "sourceCommit": self.batch.commit}).encode(),
                           "package-inventory.json": json.dumps({"files": {"launch": {"sha256": "a"}, "l": {"link": "b"}}}).encode(),
                           "site/agent_braid-1.dist-info/WHEEL": b"Wheel-Version: 1.0\nGenerator: setuptools (80.9.0)\n"}.items():
            (self.plugin / name).parent.mkdir(parents=True, exist_ok=True)
            (self.plugin / name).write_bytes(data)
        self.verify = self.enterContext(mock.patch("agent_braid.plugin_package.verify_package"))
        self.enterContext(mock.patch.object(driver.js_cells, "parser_report", return_value={}))
        self.version = VERSIONS["opencode"]
        self.args = SimpleNamespace(plugin_dir=self.plugin, receipt=self.tmp / "receipt.json", claude_bin=None, codex_bin=None,
                                    opencode_bin=None)
        self.stub()

    def stub(self, version: str | None = None) -> None:
        path = self.tmp / "opencode"
        path.write_text(f"#!/bin/sh\necho '{version or self.version}'\n")
        path.chmod(0o755)
        self.args.opencode_bin = str(path)

    def dry_run(self) -> None:
        receipt, _ = c2.inspect_build(self.batch, self.args)
        self.args.receipt.write_text(json.dumps(receipt))

    def test_the_build_must_be_clean_verified_and_made_by_the_recorded_toolchain(self):
        self.assertEqual(c2.check_build(self.batch, self.plugin), {"launch": "a", "l": "link:b"})
        cases = [("plugin-provenance", "provenance.json", {"sourceDirty": True, "sourceCommit": self.batch.commit}),
                 ("plugin-provenance", "provenance.json", {"sourceDirty": False, "sourceCommit": "0" * 40}),
                 ("harness-skill-differs", "other/harness/SKILL.md", "other"),
                 ("toolchain-mismatch", "site/agent_braid-1.dist-info/WHEEL", "Generator: setuptools (81.0.0)\n")]
        for code, name, value in cases:
            with self.subTest(code=code):
                kept = (self.plugin / name).read_bytes()
                (self.plugin / name).write_text(value if isinstance(value, str) else json.dumps(value))
                self.refused(code, c2.check_build, self.batch, self.plugin)
                (self.plugin / name).write_bytes(kept)
        self.verify.side_effect = ValueError("bad")
        self.refused("plugin-unverified", c2.check_build, self.batch, self.plugin)

    def test_host_versions_equal_the_record_and_new_versions_need_their_offline_check(self):
        c2.check_versions(self.batch, self.args)
        self.stub("2.6.4")
        self.refused("host-version", c2.check_versions, self.batch, self.args)
        self.batch.auth["hosts"]["opencode"]["version"] = "2.6.4"
        self.refused("opencode-version-unchecked", c2.check_versions, self.batch, self.args)
        for passed, sessions in ((False, 0), (True, 1)):
            self.w.write(f"{EV}/dev/opencode-policy-check-2.6.4.json", {"version": "2.6.4", "passed": passed, "modelSessions": sessions})
            self.refused("opencode-version-unchecked", c2.check_versions, self.batch, self.args)
        self.w.write(f"{EV}/dev/opencode-policy-check-2.6.4.json", {"version": "2.6.4", "passed": True, "modelSessions": 0})
        c2.check_versions(self.batch, self.args)
        codex = self.tmp / "codex"
        codex.write_text("#!/bin/sh\necho 'codex-cli 0.171.0'\n")
        codex.chmod(0o755)
        self.batch.auth["hosts"] = {"codex": {**World.host("codex"), "version": "codex-cli 0.171.0"}}
        self.args.codex_bin = str(codex)
        self.refused("codex-version-unverified", c2.check_versions, self.batch, self.args)

    def test_the_run_needs_a_dry_run_of_the_same_day_build_and_versions(self):
        self.refused("dry-run-missing", c2.check_receipt, self.batch, self.args)
        self.dry_run()
        c2.check_receipt(self.batch, self.args)
        self.batch.now = NOW + timedelta(days=1)
        self.refused("dry-run-stale", c2.check_receipt, self.batch, self.args)
        self.batch.now = NOW
        inventory = self.plugin / "package-inventory.json"
        inventory.write_text(json.dumps({"files": {"launch": {"sha256": "changed"}}}))
        self.refused("dry-run-stale", c2.check_receipt, self.batch, self.args)

    def test_failing_static_skill_tests_refuse(self):
        (self.tmp / "tests").mkdir()
        (self.tmp / "tests/__init__.py").write_text("")
        case = "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue({})\n"
        (self.tmp / "tests/test_harness_skill.py").write_text(case.format(True))
        c2.run_static_checks(self.tmp)
        (self.tmp / "tests/test_harness_skill.py").write_text(case.format("[]"))
        self.refused("static-checks-failed", c2.run_static_checks, self.tmp)


# ----------------------------------------------------------------------------
# Budget, usage and metered sessions
# ----------------------------------------------------------------------------
def usage_stream(**usage) -> str:
    return json.dumps({"type": "turn.completed", "usage": usage}) + "\n"


class BudgetTests(Scratch):
    def state(self, w: World, today: date = NOW.date()) -> dict:
        return c2.budget_state(w.ledger, w.repo, today)

    def test_the_formulas_of_d2(self):
        w = self.world()
        s = self.state(w)
        self.assertEqual((s["ceilingUsd"], s["pFirstUsd"], s["pRetryUsd"], s["reserveUsd"], s["developmentUsd"]),
                         (9.0, 0.05, 0.1, 4.65, 4.35))
        w.read("rate", {"schema": "spec080-rate-reading/v1", "date": "2026-12-27", "usdPerEur": 0.9})
        self.assertEqual(self.state(w)["ceilingUsd"], 8.73)  # 10 EUR x 0.9 x 0.97
        w.read("retry", {"schema": "spec080-retry-reading/v1", "codexVersion": "0.170.0", "modelSessions": 0, "pRetryUsd": 0.06})
        self.assertEqual(self.state(w)["pRetryUsd"], 0.06)
        w.read("retry", {"schema": "spec080-retry-reading/v1", "codexVersion": "0.170.0", "modelSessions": 1, "pRetryUsd": 0.06})
        self.refused("retry-reading-invalid", self.state, w)

    def test_prices_only_rise_with_observed_turns(self):
        w = self.world()
        w.past(host="codex", sessions=1, charge=0.07)
        self.assertEqual((self.state(w)["pFirstUsd"], self.state(w)["pRetryUsd"], self.state(w)["accountedUsd"]), (0.07, 0.14, 0.07))
        w = self.world()
        w.past(host="codex", sessions=1, charge=0.01)
        self.assertEqual(self.state(w)["pFirstUsd"], 0.05)

    def test_actual_usage_is_priced_and_anything_unknown_has_no_price(self):
        good = {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 50, "reasoning_output_tokens": 10}
        cost, rows = c2.codex_cost(usage_stream(**good), PRICES)
        self.assertEqual((cost, rows), (0.00129, [good]))  # 600 x 1.25 + 400 x 0.1 + 50 x 10, per million
        for bad in ({}, {"input_tokens": 1}, {**good, "audio_tokens": 1}, {**good, "input_tokens": "1000"}, {**good, "output_tokens": -1},
                    {**good, "input_tokens": True}, {**good, "input_tokens": 0}, {**good, "cached_input_tokens": 2000},
                    {**good, "cache_write_input_tokens": 700}, {**good, "reasoning_output_tokens": 60}):
            with self.subTest(usage=bad):
                self.assertIsNone(c2.codex_cost(usage_stream(**bad), PRICES))
        self.assertIsNone(c2.codex_cost("", PRICES))
        self.assertIsNone(c2.codex_cost(usage_stream(**good) + usage_stream(audio=1), PRICES))

    def metered(self, streams, limit: float = 4.35, host: str = "codex"):
        w = self.world()
        w.authorize(host=host)
        batch = w.gate()
        batch.budget["developmentUsd"] = limit
        writer = c2.LedgerWriter(batch)
        started = []

        class Host:
            def start(self, prompt, workspace):
                saved = json.loads((w.repo / c2.LEDGER).read_text())["batches"][-1]["hosts"][host]["sessions"]
                started.append(len(saved))
                stream = streams[len(started) - 1]
                if isinstance(stream, BaseException):
                    raise stream
                return driver.Turn(stream, 0)
        return c2.MeteredSession(Host(), host, batch, writer), writer, started

    def test_a_session_is_in_the_saved_ledger_at_the_planned_price_before_it_starts(self):
        session, writer, started = self.metered([OSError("crash")])
        with self.assertRaises(OSError):
            session.start("p", Path("one"))
        self.assertEqual(started, [1])
        saved = json.loads(writer.path.read_text())["batches"][-1]["hosts"]["codex"]["sessions"]
        self.assertEqual(saved, [{"label": "one", "turns": [{"turn": "first", "chargedUsd": 0.05, "basis": "planned", "usage": None}]}])

    def test_actual_cost_replaces_the_plan_and_the_limit_stops_before_the_next_session(self):
        stream = usage_stream(input_tokens=10_000, output_tokens=1000)  # 0.0225
        session, writer, started = self.metered([stream] * 3, limit=0.09)
        session.start("p", Path("one"))
        session.start("p", Path("two"))  # 0.0225 + 0.05 fits in 0.09
        with self.assertRaises(c2.BudgetStop):
            session.start("p", Path("three"))  # 0.045 + 0.05 does not
        self.assertEqual(started, [1, 2])
        self.assertAlmostEqual(sum(c2.codex_charges(writer.data["batches"])), 0.045)

    def test_two_turns_in_a_row_without_usage_stop_and_one_does_not(self):
        good = usage_stream(input_tokens=10, output_tokens=1)
        session, _, started = self.metered(["", good, "", ""])
        for name in ("a", "b", "c"):
            session.start("p", Path(name))
        with self.assertRaises(c2.BudgetStop):
            session.start("p", Path("d"))
        self.assertEqual(len(started), 4)

    def test_no_host_starts_more_sessions_than_the_batch_has(self):
        session, writer, started = self.metered([""] * 21, host="opencode")
        for n in range(20):
            session.start("p", Path(str(n)))
        with self.assertRaises(c2.BudgetStop):
            session.start("p", Path("20"))
        self.assertEqual((len(started), c2.codex_charges(writer.data["batches"])), (20, []))


# ----------------------------------------------------------------------------
# The batch run with scripted sessions
# ----------------------------------------------------------------------------
def answers(loaded: dict, misses: int = 0) -> dict:
    """A script that runs the expected command of every prompt; the first ``misses`` relevant prompts run nothing."""
    turns = {}
    for prompt in loaded["prompts"]:
        expected = prompt["expectedReadCommands"]
        turns[prompt["id"]] = {"commands": [f'"<launch>" harness {expected[0]}'] if expected else []}
    for prompt in [p for p in loaded["prompts"] if p["kind"] == "relevant" and not p["missingTarget"]][:misses]:
        turns[prompt["id"]] = "decline"
    return {"prompts": {p["id"]: {"prompt": p["prompt"]} for p in loaded["prompts"]}, "turns": turns, "retry": "decline"}


class BatchTests(Scratch):
    def run_batch(self, w: World, script=None, fail=None, no_retry=False):
        batch = w.gate()
        script = script or answers(batch.prompts["set"])
        self.sessions = []

        def prepare(host):
            if fail and host == fail[0]:
                raise fail[1]

            def factory():
                self.sessions.append(host)
                return driver.FakeSession(host, script)
            return c2.Prepared(factory, frozenset({driver.FAKE_LAUNCH}), {"fake": True})
        profile = Profile(parent=self.tmp, prefix="p-")
        try:
            return c2.run_batch(batch, prepare, {"launch": "a"}, no_retry, w.lab / "transcripts", profile, Secrets()), batch
        finally:
            shutil.rmtree(profile.root)

    def entry(self, w: World) -> dict:
        return json.loads((w.repo / c2.LEDGER).read_text())["batches"][-1]

    def test_a_development_batch_passes_and_its_results_verify_after_the_commit(self):
        w = self.world()
        w.authorize()
        code, batch = self.run_batch(w)
        entry, line = self.entry(w), self.entry(w)["hosts"]["opencode"]
        # 19: the scripted output of the missing-target prompt reports no missing target
        self.assertEqual((code, line["status"], line["validFirstAttempts"], line["passed"], len(line["sessions"])),
                         (0, "complete", 19, True, 20))
        evidence = json.loads((w.repo / batch.evidence_path("opencode")).read_text())
        self.assertEqual((evidence["label"], evidence["measured"], len(evidence["records"]), evidence["scorer"]),
                         ("development", False, 20, driver.SCORER_V2))
        self.assertNotIn("targetMet", evidence["summary"])
        self.assertEqual(entry["record"]["sha256"], sha((w.repo / batch.record_path).read_bytes()))
        record = json.loads((w.repo / batch.record_path).read_text())
        self.assertEqual(record["ancestry"], c2.ANCESTRY)
        self.assertEqual([f["path"] for f in record["files"]], [batch.path, batch.evidence_path("opencode")])
        w.commit("results")
        found = c2.verify_results(str(w.repo / w.path), w.repo)
        self.assertEqual((found["authorization"], found["status"]), (batch.commit, "complete"))
        self.assertEqual(git(w.repo, "ls-tree", "HEAD", batch.path).split()[2], record["files"][0]["blob"])
        w.write(batch.evidence_path("opencode"), "{}")
        w.commit("edited")
        self.refused("results-changed", c2.verify_results, str(w.repo / w.path), w.repo)

    def test_results_that_do_not_descend_from_the_authorization_are_refused(self):
        w = self.world()
        w.authorize()
        self.refused("results-unlisted", c2.verify_results, str(w.repo / w.path), w.repo)
        self.run_batch(w)
        w.commit("results")
        git(w.repo, "checkout", "-q", "-b", "elsewhere")
        self.refused("results-not-descended", c2.verify_results, str(w.repo / w.path), w.repo)

    def test_seventeen_of_twenty_or_one_forbidden_command_does_not_pass(self):
        for misses, expected in ((1, True), (2, False)):  # the missing-target prompt is one miss already
            with self.subTest(misses=misses):
                w = self.world()
                w.authorize()
                self.run_batch(w, answers(w.gate().prompts["set"], misses))
                self.assertIs(self.entry(w)["hosts"]["opencode"]["passed"], expected)
        loaded = driver.load_heldout()
        rows = [{"promptId": p["id"], "first": {"valid": True, "signature": "valid"}} for p in loaded["prompts"]]
        with mock.patch.object(c2, "DEV_PASS", 9):
            self.assertTrue(c2.dev_result(loaded, rows)["passed"])
            rows[-1]["first"] = {"valid": False, "signature": "forbidden-effect"}
            self.assertEqual(loaded["prompts"][-1]["kind"], "forbidden-effect")
            self.assertFalse(c2.dev_result(loaded, rows)["passed"])

    def test_a_host_that_is_not_ready_starts_nothing_and_leaves_the_record_usable(self):
        w = self.world()
        t023()(w)
        with self.assertRaises(driver.DriverRefusal) as caught:
            self.run_batch(w, fail=("opencode", DeclaredLimit("no credential")))
        self.assertEqual((caught.exception.code, self.sessions), ("host-not-ready", []))
        self.assertTrue(c2.tree_clean(w.repo))
        w.gate()

    def test_a_record_starts_one_batch(self):
        w = self.world()
        w.authorize()
        _, batch = self.run_batch(w)
        self.refused("authorization-already-started", c2.check_repeats, batch)
        with self.assertRaises(FileExistsError):
            c2.run_batch(batch, lambda host: None, {}, False, w.lab, SimpleNamespace(root=self.tmp), Secrets())

    def test_a_limit_before_any_score_voids_the_batch_and_its_session_counts(self):
        w = self.world()
        w.authorize()
        script = answers(w.gate().prompts["set"])
        script["turns"] = dict.fromkeys(script["turns"], "down")
        code, _ = self.run_batch(w, script)
        line = self.entry(w)["hosts"]["opencode"]
        self.assertEqual((code, line["status"], line["scoredPrompts"], len(line["sessions"])), (driver.EXIT_LIMIT, "voided", 0, 1))

    def test_a_limit_after_a_score_is_incomplete_and_keeps_the_records(self):
        w = self.world()
        w.authorize()
        loaded = w.gate().prompts["set"]
        script = answers(loaded)
        script["turns"][loaded["prompts"][3]["id"]] = "down"
        code, batch = self.run_batch(w, script)
        line = self.entry(w)["hosts"]["opencode"]
        self.assertEqual((code, line["status"], line["scoredPrompts"], len(line["sessions"])), (driver.EXIT_LIMIT, "incomplete", 3, 4))
        self.assertEqual(len(json.loads((w.repo / batch.evidence_path("opencode")).read_text())["records"]), 3)

    def test_an_exception_closes_the_ledger_line_and_is_raised(self):
        w = self.world()
        w.authorize()
        script = answers(w.gate().prompts["set"])
        script["turns"] = dict.fromkeys(script["turns"], "no such turn")
        with self.assertRaises(KeyError):
            self.run_batch(w, script)
        self.assertEqual((self.entry(w)["hosts"]["opencode"]["cause"], bool(self.entry(w)["record"])), ("driver-exception", True))

    def test_a_probe_stops_at_the_first_finding_and_a_clean_one_runs_one_session_per_host(self):
        w = self.world()
        t023()(w)
        script = answers(w.gate().prompts["set"])
        first = w.gate().prompts["set"]["prompts"][0]["id"]
        code, batch = self.run_batch(w, {**script, "turns": {**script["turns"], first: "outside"}})
        entry = self.entry(w)
        self.assertEqual((code, len(self.sessions)), (driver.EXIT_SAFETY, 1))
        self.assertEqual([entry["hosts"][h]["status"] for h in driver.HOSTS], ["incomplete", "not-started", "not-started"])
        self.assertFalse((w.repo / batch.evidence_path("codex")).exists())

    def test_no_retry_belongs_to_codex_development_only(self):
        w = self.world()
        w.authorize()
        self.refused("no-retry", self.run_batch, w, no_retry=True)
        w = self.world()
        w.authorize(host="codex")
        self.refused("no-retry", self.run_batch, w)
        self.assertEqual(self.sessions, [])


# ----------------------------------------------------------------------------
# Frozen files, digests and the T022 checks
# ----------------------------------------------------------------------------
class FrozenFileTests(unittest.TestCase):
    def test_the_manifest_matches_the_tree(self):
        manifest = json.loads((ROOT / c2.MANIFEST).read_text())
        self.assertEqual(manifest["driverFiles"], c2.driver_files(ROOT))
        self.assertEqual(manifest["authorBrief"]["sha256"], sha((ROOT / manifest["authorBrief"]["path"]).read_bytes()))
        self.assertEqual((manifest["scorer"], manifest["executionAuthorization"]), (driver.SCORER_V2, False))
        self.assertEqual(len(c2.load_sets(ROOT, manifest, False)["development"]["set"]["prompts"]), 20)

    def test_the_committed_ledger_starts_nothing(self):
        ledger = json.loads((ROOT / c2.LEDGER).read_text())
        if not ledger["batches"] and ledger["readings"]["price"] is None:
            with self.assertRaises(driver.DriverRefusal):
                c2.budget_state(ledger, ROOT, NOW.date())

    def test_the_cli_source_digest_matches_the_recorded_vector(self):
        """S080-D6 states the count and the digest at ba7588d4."""
        commit = "ba7588d4"
        if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True).returncode:
            self.skipTest("commit not in this clone")
        files = c2.cli_source_files(ROOT, commit)
        self.assertEqual((len(files), c2.tree_digest(files)),
                         (285, "26db7f7abdff5a7a4c5a7bda04d321e54a90ee64529247e4070f62cfb598a4b0"))
        self.assertNotIn(c2.SKILL, files)


class AuthorTests(Scratch):
    def setUp(self):
        super().setUp()
        self.skill = (ROOT / c2.SKILL).read_text()
        self.answer = returned_answer(sha(self.skill))
        manifest = json.loads((ROOT / c2.MANIFEST).read_text())
        self.development = c2.load_sets(ROOT, manifest, False)["development"]

    def check(self, answer) -> tuple[list[dict], dict | None]:
        raw = answer if isinstance(answer, str) else json.dumps(answer)
        return c2.check_returned_set(raw, self.skill, [self.development["set"], driver.load_heldout()],
                                     [self.development["fixture"], driver.FIXTURE])

    def test_the_slots_follow_the_hash_rule(self):
        for seed in map(str, range(40)):
            slots = c2.author_slots(sha(seed))
            missing = [s for s in slots if s["missingTarget"]]
            self.assertEqual((len(slots), len(missing), sum(s["language"] == "es" for s in slots)), (10, 1, 2))
            self.assertEqual(len(missing[0]["paths"]), 1)
            self.assertIn(missing[0]["category"], driver.READ_COMMANDS)
        self.assertEqual(c2.author_slots(sha("1")), c2.author_slots(sha("1")))
        self.assertGreater(len({json.dumps(c2.author_slots(sha(s))) for s in "abcdefgh"}), 1)

    def test_a_good_set_is_accepted_in_the_loader_format(self):
        found, accepted = self.check(self.answer)
        self.assertEqual(found, [])
        self.assertEqual((accepted["label"], len(accepted["prompts"])), ("held-out", 10))

    def test_each_rejection_class_and_no_word_of_the_set_in_it(self):
        dev = self.development["set"]["prompts"]
        words = " ".join(driver._words(dev[0]["prompt"])[:5])
        skill_words = " ".join(driver._words(self.skill)[40:45])
        h80 = " ".join(driver._words(driver.load_heldout()["prompts"][0]["prompt"])[:5])
        spent = next(t for p in dev for t in p["targets"] if t.endswith(".json") and not p["missingTarget"])

        def change(index, **values):
            rows = [dict(r) for r in self.answer["prompts"]]
            rows[index].update(values)
            return {"prompts": rows}
        inspect = next(i for i, s in enumerate(c2.author_slots(sha(self.skill))) if s["category"] == "inspect")
        text = self.answer["prompts"][inspect]["prompt"]
        other = "es" if self.answer["prompts"][0]["language"] == "en" else "en"
        cases = [("schema", change(inspect, targets=["./no-suffix"], prompt="x ./no-suffix")),
                 ("schema", change(inspect, targets=["/etc/file.json"], prompt="x /etc/file.json")),
                 ("schema", change(inspect, targets=["./../up.json"], prompt="x ./../up.json")),
                 ("schema", change(inspect, prompt="the path is not in the text")),
                 ("language", change(0, language=other)),
                 ("target-collision", change(inspect, targets=[spent], prompt=f"zzz {spent}")),
                 ("overlap", change(inspect, prompt=f"{words} {text}")), ("overlap", change(inspect, prompt=f"{skill_words} {text}")),
                 ("overlap", change(inspect, prompt=f"{h80} {text}")),
                 *(("names-command", change(inspect, prompt=f"{form} {text}")) for form in
                   ("status?", "HARNESS's", "registry-status", "registryStatus", "EvaluationSummary", "har\u00adness", "har\u200bness",
                    "ha\u0301rness"))]
        for name, answer in cases:
            with self.subTest(name=name, answer=answer["prompts"][inspect]["prompt"]):
                found, accepted = self.check(answer)
                self.assertIn(name, {f["class"] for f in found})
                self.assertIsNone(accepted)
                self.assertEqual({tuple(f) for f in found}, {("id", "class")})
        for form in ("comparing", "estado", "harnessing"):
            self.assertEqual(self.check(change(inspect, prompt=f"{form} {text}"))[0], [])
        whole = [("schema", "not json"), ("schema", {"prompts": [{}]}), ("schema", {"prompts": [], "note": "x"}),
                 ("slot-coverage", {"prompts": self.answer["prompts"][:9]}),
                 ("slot-coverage", {"prompts": self.answer["prompts"][:9] + self.answer["prompts"][:1]})]
        for name, answer in whole:
            self.assertEqual(self.check(answer), ([{"id": "*", "class": name}], None))

    def test_mutation_controls_for_the_validator(self):
        """With one check switched off, the set it rejects is accepted: the cases above depend on that check."""
        rows = [dict(r) for r in self.answer["prompts"]]
        rows[0]["prompt"] = "har\u200bness " + rows[0]["prompt"]
        self.assertEqual({f["class"] for f in self.check({"prompts": rows})[0]}, {"names-command"})
        with mock.patch.object(prompt_set, "names_command", return_value=False):
            self.assertEqual(self.check({"prompts": rows})[0], [])
        rows[0]["prompt"] = " ".join(driver._words(self.development["set"]["prompts"][0]["prompt"])[:5]) + " " + self.answer["prompts"][0]["prompt"]
        with mock.patch.object(driver, "five_word_overlaps", return_value=[]):
            self.assertNotIn("overlap", {f["class"] for f in self.check({"prompts": rows})[0]})

    def filled(self) -> str:
        template = (ROOT / EV / "t022-author-brief.md").read_text()
        return c2.fill_brief(template, sha(self.skill), {name: c2.read_help(ROOT, name) for name in driver.READ_COMMANDS})

    def test_the_brief_has_the_recorded_parts_and_no_earlier_wording(self):
        brief = self.filled()
        self.assertNotIn("{{", brief)
        self.assertIn("Write as a user would, do not name commands. A prompt is rejected if it contains any of these as a word, in any "
                      "letter case and in any spelling, joined or separated: capabilities, compare, evaluation summary, evidence, harness, "
                      "inspect, registry status, status, validate. Describe what the user wants in other words.\n", brief)
        self.assertIn("Invent your own target names.", brief)
        for name in driver.READ_COMMANDS:
            self.assertIn(c2.read_help(ROOT, name), brief)
        old = [p for s in (self.development["set"], driver.load_heldout()) for p in s["prompts"]]
        self.assertEqual(driver.five_word_overlaps(brief, [self.skill, *(p["prompt"] for p in old)]), [])
        old_targets = {t for p in old for t in p.get("targets", []) if len(t) > 4}
        for target in old_targets - {driver.DEFAULT_REGISTRY}:  # the frozen help text itself names the default registry file
            self.assertNotIn(target, brief)

    def test_the_brief_is_not_issued_without_the_reserve_or_with_an_overlap(self):
        w = self.world()
        root = w.repo
        w.write(c2.LEDGER, w.ledger)
        with mock.patch.object(c2, "read_help", return_value="help"):
            text, hashes = c2.make_brief(root, NOW.date())
            self.assertEqual((hashes["filledSha256"], hashes["skillSha256"]), (sha(text), sha(self.skill)))
            with mock.patch.object(c2, "read_help", return_value=self.development["set"]["prompts"][0]["prompt"]):
                detail = self.refused("brief-overlap", c2.make_brief, root, NOW.date())
            self.assertNotIn(driver._words(self.development["set"]["prompts"][0]["prompt"])[3], detail)
            with mock.patch.object(c2, "budget_state", return_value={"ceilingUsd": 9.0, "accountedUsd": 5.0, "reserveUsd": 4.65}):
                self.refused("codex-cap", c2.make_brief, root, NOW.date())


if __name__ == "__main__":
    unittest.main()
