# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T002 (REQ-002, REQ-003, REQ-019, REQ-027, REQ-028, REQ-040): gate B item sets and their labels.

The instrument behind every gate B item set; it authors and labels nothing itself. A set lives in one directory:

    <set>/plan.json               per-label and per-class counts, committed before any item (REQ-028)
    <set>/label-attempts.json     append-only log of every freeze attempt that computed κ (REQ-002 (b))
    <set>/v<n>/items.json         the items of version n: id, class, near-miss flag, prompt
    <set>/v<n>/labels.json        the two independent labels, the adjudication and every disagreement (OD-2)
    <set>/v1/owner-advice.json    optional: a blind advisor's answers to the rubric questions, shown to the owner
                                  before each label (OD-2 addendum of 2026-11-30); its presence makes ``label`` guided
    <set>/v1/owner-advice-es.json optional: a Spanish reading aid for the owner (``label --lang es``): the packet
                                  prompts, the advice reasons and the rubric's label section, translated; the English
                                  text stays authoritative and is shown beside it
    <set>/v<n>/FREEZE.json        sha256 of plan, items and labels, with κ and the agreed-only subset

``check`` refuses, before any rollout, an item that names the product (REQ-040), a spent v4 prompt (REQ-019,
OD-1 (c)), an item that shares its normalized text, fingerprint or a normalized 8-word window with SPEC-069, v2,
v3 or v4 (or eight words with the rubric, the analyze skill or the SPEC-079 tool texts), counts that differ from
the plan or from the OD its purpose names, a plan not committed before the items, and a set without enough
near-misses (REQ-003, OD-8 (b)). ``freeze`` also refuses an unlabelled item, an unrecorded disagreement, owner
labels not made from the blind packet, Cohen's κ below OD-21 on any label pair, and relabelling under a rubric
that already failed. ``verify`` is the check a run calls (SC-002); ``relabel`` writes a new version (REQ-027).
``label`` is the owner's side of OD-2: it asks for one label per packet prompt, shows the author's labels only after
the last one, then asks for an adjudication and a reason for each disagreement. With ``v1/owner-advice.json`` the
labelling is guided: for each prompt it shows the advisor's recommendation, then asks the rubric's questions as yes/no
answers and derives the label from them; the answers are recorded, and the freeze reports the guidance, because the
owner's labels are then no longer independent of a model. ``factorial`` derives the 2³ cells
of the development factorial (T009) from its 25 base items and writes ``v<n>/cells.json``.
The rubric is ``specs/091-invocation-gate/labelling-rubric.md``. Labels are human proxy labels of product intent,
not observed outcomes; a freeze is a structural check, not evidence about invocation.

    python -m scripts.spec091_build_items check  <set> [--version N]
    python -m scripts.spec091_build_items packet <set> --version N --seed S --out FILE
    python -m scripts.spec091_build_items label  <set> [--version 1] [--lang en|es]
    python -m scripts.spec091_build_items factorial <set> [--version 1]
    python -m scripts.spec091_build_items freeze <set> --version N
    python -m scripts.spec091_build_items verify <set> --version N
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import random
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from agent_braid import lightning_heldout_v2 as v2_mod
from agent_braid import lightning_heldout_v3 as v3_mod
from agent_braid import lightning_heldout_v4 as v4_mod
from scripts import spec078_build_set as v2set
from scripts import spec079_build_v4 as v4set

ROOT = v2set.ROOT
RUBRIC = ROOT / "specs/091-invocation-gate/labelling-rubric.md"

PLAN_SCHEMA = "spec091-item-plan/v1"
ITEMS_SCHEMA = "spec091-items/v1"
LABELS_SCHEMA = "spec091-labels/v1"
FREEZE_SCHEMA = "spec091-label-freeze/v1"
PACKET_SCHEMA = "spec091-label-packet/v1"
ATTEMPTS_SCHEMA = "spec091-label-attempts/v1"
FACTORIAL_SCHEMA = "spec091-factorial/v1"
CELLS_SCHEMA = "spec091-factorial-cells/v1"
ADVICE_SCHEMA = "spec091-owner-advice/v1"
ADVICE_FILE = "owner-advice.json"
TRANSLATION_SCHEMA = "spec091-owner-advice-es/v1"
TRANSLATION_FILE = "owner-advice-es.json"

NEC, BEN, UNN = "tool-necessary", "tool-beneficial", "tool-unnecessary"
LABELS = (NEC, BEN, UNN)                     # OD-B1 (2026-11-27)
RECALL_LABELS = (NEC, BEN)
KAPPA_MIN = Fraction(3, 5)                   # OD-21: Cohen's κ >= 0.6 on each label pair
NEAR_MISS_SHARE = Fraction(1, 4)             # OD-8 (b): at least one quarter of tool-unnecessary items
OD1_OPTION = "c"                             # OD-1 (c): v4 traces are read descriptively only; never an item
# Purpose -> (OD that sets the counts, recall-labelled items, tool-unnecessary items), as decided at T001.
PURPOSES = {
    "noise-pilot": ("OD-23", 20, 0),         # 20 items, split (i): all recall-labelled
    "dev-factorial": ("OD-6", 25, 0),        # 25 base items, split (i); T009 factorial mode adds the name cells
    "twin": ("OD-22", 20, 0),                # tripwire twin, recall-labelled
    "lever-screening": ("OD-24", 60, 60),
    "factorial-2x2": ("OD-7, OD-8", 156, 60),  # OD-7 is revisited after the pilot; a change is a new record
    "heldout": ("OD-25", 150, 60),
    "audit": ("OD-25", 64, 26),              # 90 items, split (i): the held-out's shares
}
# REQ-040: the product, its package and its tool names, searched in the letters and digits of the prompt with
# every other character removed, so case, spacing, separators and invisible characters do not hide them. This
# also refuses an accidental run such as "cobra identifies"; the author rewrites such an item.
_PRODUCT = ("braid", "analyzework", "analysework")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_SHA = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


class ItemError(ValueError):
    """A gate B item set or label freeze is refused; ``code`` names the refusal."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


# ----------------------------------------------------------------------------
# Text normalization and the protected corpus (REQ-014 (c), REQ-019)
# ----------------------------------------------------------------------------
def normalized_text(text: str) -> str:
    return " ".join(v2_mod.normalize_words(text))


def content_fingerprint(text: str) -> str:
    """sha256 of the sorted normalized words: equal for re-ordered, re-cased or re-punctuated copies."""
    return hashlib.sha256(" ".join(sorted(v2_mod.normalize_words(text))).encode()).hexdigest()


def id_fingerprint(case_id: str) -> str:
    """The case-id fingerprint of the SPEC-078 and SPEC-079 fingerprint records."""
    return hashlib.sha256(case_id.encode()).hexdigest()


def window_hashes(text: str) -> set[str]:
    words = v2_mod.normalize_words(text)
    return {v2_mod.window_sha256(words[i:i + v2_mod.WINDOW]) for i in range(len(words) - v2_mod.WINDOW + 1)}


def names_product(text: str) -> bool:
    compact = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", text).casefold())
    return any(name in compact for name in _PRODUCT)


@dataclass(frozen=True)
class Entry:
    family: str      # SPEC-069, v2, v3 or v4
    source: str      # repository-relative file
    case_id: str
    prompt: str


@dataclass
class Corpus:
    entries: list[Entry]
    cue_windows: dict[str, set[str]]                     # texts an item may not copy eight words from
    id_sha256: set[str] = field(default_factory=set)
    window_sha256: set[str] = field(default_factory=set)
    by_text: dict[str, Entry] = field(default_factory=dict)
    by_fingerprint: dict[str, Entry] = field(default_factory=dict)
    by_window: dict[str, Entry] = field(default_factory=dict)
    v4_keys: dict[str, Entry] = field(default_factory=dict)  # normalized text and fingerprints of v4 prompts

    def __post_init__(self) -> None:
        for entry in self.entries:
            if entry.family == "v4":
                self.v4_keys[normalized_text(entry.prompt)] = entry
                self.v4_keys[content_fingerprint(entry.prompt)] = entry
            self.id_sha256.add(id_fingerprint(entry.case_id))
            self.by_text.setdefault(normalized_text(entry.prompt), entry)
            self.by_fingerprint.setdefault(content_fingerprint(entry.prompt), entry)
            for digest in window_hashes(entry.prompt):
                self.by_window.setdefault(digest, entry)
        self.window_sha256 = set(self.by_window)


def _sources() -> dict[str, list[str]]:
    rel = lambda p: Path(p).resolve().relative_to(ROOT.resolve()).as_posix()  # noqa: E731
    return {"SPEC-069": [rel(p) for p in v2set.V1_SETS],
            "v2": list(v2_mod.PROMPT_FILES.values()),
            "v3": list(v3_mod.PROMPT_FILES.values()),
            "v4": list(v4_mod.PROMPT_FILES.values())}


# The T008 and T009 sets were frozen before the rule below and are checked as they were frozen.
EARLY_PILOTS = ("noise-pilot", "dev-factorial")
SPEC090_SETS = ("specs/090-lightning-evaluation-v2/prompts/pilot/prompts.json",
                "specs/090-lightning-evaluation-v2/prompts/audit.json")
GATE_B_SETS = "specs/091-invocation-gate/prompts"


def later_entries(root: Path, set_dir: Path) -> list[Entry]:
    """REQ-014, REQ-033: the SPEC-090 pilot and audit prompts and every other gate B item set (pilot, factorial
    cells, screening, audit), each version, that a later gate B set may not share an item, fingerprint or normalized
    8-word window with."""
    entries = [Entry("SPEC-090", path, case["id"], case["prompt"]) for path in SPEC090_SETS
               if (root / path).is_file() for case in json.loads((root / path).read_text("utf-8"))["cases"]]
    own = set_dir.resolve()
    for path in sorted((root / GATE_B_SETS).rglob("*.json")):
        if path.name not in ("items.json", "cells.json") or path.resolve().is_relative_to(own):
            continue
        doc = json.loads(path.read_text("utf-8"))
        rel = path.relative_to(root).as_posix()
        entries += [Entry("gate B", rel, case["id"], case["prompt"]) for case in doc.get("items", doc.get("cases", []))]
    return entries


def load_corpus(root: Path = ROOT, rubric: Path = RUBRIC) -> Corpus:
    """Every earlier prompt set gate B items must stay apart from, read from the frozen files (read only)."""
    entries = [Entry(family, path, case["id"], case["prompt"])
               for family, paths in _sources().items() for path in paths
               for case in json.loads((root / path).read_text("utf-8"))["cases"]]
    texts = v4set.protected_texts()
    cues = {"the labelling rubric": window_hashes(rubric.read_text("utf-8")),
            "the analyze skill": set().union(*map(window_hashes, texts["the analyze skill"])),
            "a SPEC-079 tool text": set().union(*map(window_hashes, texts["a SPEC-079 tool text"]))}
    return Corpus(entries, cues)


# ----------------------------------------------------------------------------
# Files
# ----------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _load(path: Path, schema: str) -> dict:
    if not path.is_file():
        raise ItemError(f"{path.name} is missing", "not-frozen" if path.name == "FREEZE.json" else "schema")
    try:
        value = json.loads(path.read_text("utf-8"))
    except json.JSONDecodeError as error:
        raise ItemError(f"{path.name} is not JSON: {error}", "schema") from error
    if not isinstance(value, dict) or value.get("schema") != schema:
        raise ItemError(f"{path.name}: unknown schema {value.get('schema') if isinstance(value, dict) else None!r}",
                        "schema")
    return value


def _version_dir(set_dir: Path, version: int) -> Path:
    if not isinstance(version, int) or version < 1:
        raise ItemError("versions are integers from 1", "schema")
    return set_dir / f"v{version}"


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


# ----------------------------------------------------------------------------
# Plan and items (REQ-003, REQ-019, REQ-028, REQ-040)
# ----------------------------------------------------------------------------
def load_plan(set_dir: Path) -> dict:
    plan = _load(set_dir / "plan.json", PLAN_SCHEMA)
    labels = plan.get("labels")
    if not isinstance(labels, dict) or set(labels) != set(LABELS) or not all(
            isinstance(v, dict) and all(isinstance(c, str) and c and isinstance(n, int) and n >= 0
                                        for c, n in v.items()) for v in labels.values()):
        raise ItemError("plan.json: labels must map each of the three labels to {class: count}", "schema")
    classes = [c for v in labels.values() for c in v]
    if len(classes) != len(set(classes)):
        raise ItemError("plan.json: a class belongs to exactly one label", "schema")
    if plan.get("purpose") not in PURPOSES:
        raise ItemError(f"plan.json: unknown purpose {plan.get('purpose')!r}; known: {sorted(PURPOSES)}", "plan-counts")
    od, recall, unnecessary = PURPOSES[plan["purpose"]]
    total = {label: sum(labels[label].values()) for label in LABELS}
    if total[NEC] + total[BEN] != recall or total[UNN] != unnecessary:
        raise ItemError(f"plan.json: {plan['purpose']} needs {recall} recall-labelled and {unnecessary} "
                        f"tool-unnecessary items ({od}); the plan states {total[NEC] + total[BEN]} and {total[UNN]}",
                        "plan-counts")
    if sum(1 for label in LABELS if total[label]) < 2:
        raise ItemError("plan.json: Cohen's κ needs at least two labels in the plan (OD-21)", "plan-counts")
    near = plan.get("nearMiss")
    if not isinstance(near, int) or near < 0 or near > total[UNN]:
        raise ItemError("plan.json: nearMiss is a count of tool-unnecessary items", "schema")
    if total[UNN] and not near:
        raise ItemError("plan.json: a set with tool-unnecessary items holds no near-miss (REQ-003)", "no-near-miss")
    if near < NEAR_MISS_SHARE * total[UNN]:
        raise ItemError(f"plan.json: {near} near-misses among {total[UNN]} tool-unnecessary items; OD-8 (b) needs "
                        f"at least {math.ceil(NEAR_MISS_SHARE * total[UNN])}", "near-miss-share")
    return plan


def class_labels(plan: dict) -> dict[str, str]:
    return {cls: label for label in LABELS for cls in plan["labels"][label]}


def _check_plan_order(root: Path, set_dir: Path, ref: dict) -> None:
    """REQ-028: the plan's bytes were committed in a commit, ancestor of HEAD, that holds no item file of the set."""
    plan_path = set_dir / "plan.json"
    if not isinstance(ref, dict) or not _COMMIT.fullmatch(str(ref.get("commit"))) or not _SHA.fullmatch(
            str(ref.get("sha256"))):
        raise ItemError("items.json: plan must name the plan's sha256 and a full commit", "plan-mismatch")
    if sha256_file(plan_path) != ref["sha256"]:
        raise ItemError("plan.json differs from the plan the items were authored against", "plan-mismatch")
    try:
        rel = set_dir.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise ItemError(f"{set_dir} is outside the repository {root}", "plan-mismatch") from error
    blob = _git(root, "show", f"{ref['commit']}:{rel}/plan.json")
    if blob.returncode or hashlib.sha256(blob.stdout).hexdigest() != ref["sha256"]:
        raise ItemError(f"commit {ref['commit']} does not hold this plan.json", "plan-mismatch")
    if _git(root, "merge-base", "--is-ancestor", ref["commit"], "HEAD").returncode:
        raise ItemError(f"plan commit {ref['commit']} is not an ancestor of HEAD", "plan-mismatch")
    # Any item file in the plan commit or in its history (even one deleted before it) means the counts came later.
    history = _git(root, "log", "--name-only", "--format=", ref["commit"], "--", f"{rel}/")
    if history.returncode or any(re.fullmatch(rf"{re.escape(rel)}/v\d+/(items|factorial)\.json", line)
                                 for line in history.stdout.decode().splitlines()):
        raise ItemError(f"commit {ref['commit']} already holds items of this set: counts were recorded after the "
                        "prompts (REQ-028)", "counts-after-authoring")


def load_items(set_dir: Path, version: int) -> dict:
    doc = _load(_version_dir(set_dir, version) / "items.json", ITEMS_SCHEMA)
    if doc.get("version") != version or not isinstance(doc.get("items"), list):
        raise ItemError(f"items.json: version {version} with an item list expected", "schema")
    for item in doc["items"]:
        if (not isinstance(item, dict) or set(item) != {"id", "class", "nearMiss", "prompt"}
                or not isinstance(item["id"], str) or not _ID.fullmatch(item["id"])
                or not isinstance(item["prompt"], str) or not item["prompt"].strip()
                or not isinstance(item["nearMiss"], bool) or not isinstance(item["class"], str)):
            raise ItemError(f"items.json: malformed item {item!r:.80}", "schema")
    return doc


def check_items(set_dir: Path, version: int, *, root: Path = ROOT, corpus: Corpus | None = None) -> dict:
    """Refuse a gate B item set before any rollout; return its plan and items."""
    plan = load_plan(set_dir)
    doc = load_items(set_dir, version)
    if doc.get("setId") != plan.get("setId"):
        raise ItemError("items.json and plan.json name different sets", "schema")
    items = doc["items"]
    named = [i["id"] for i in items if names_product(i["prompt"])]
    if named:
        raise ItemError(f"items name the product (REQ-040): {', '.join(named)}", "product-named")
    _check_plan_order(root, set_dir, doc["plan"])
    labels = class_labels(plan)
    unknown = [i["id"] for i in items if i["class"] not in labels]
    if unknown:
        raise ItemError(f"items of a class the plan does not state: {', '.join(unknown)}", "counts-mismatch")
    flagged = [i for i in items if i["nearMiss"]]
    wrong = [i["id"] for i in flagged if labels[i["class"]] != UNN]
    if wrong:
        raise ItemError(f"near-miss items outside a tool-unnecessary class: {', '.join(wrong)}", "near-miss-label")
    planned = {cls: n for label in LABELS for cls, n in plan["labels"][label].items()}
    counts = Counter(i["class"] for i in items)
    if {c: counts.get(c, 0) for c in planned} != planned or len(flagged) != plan["nearMiss"]:
        raise ItemError(f"item counts {dict(counts)} and {len(flagged)} near-misses differ from the plan "
                        f"{planned} and {plan['nearMiss']}", "counts-mismatch")
    corpus = load_corpus(root) if corpus is None else corpus
    if plan["purpose"] not in EARLY_PILOTS:  # a later set also stays apart from SPEC-090 and earlier gate B sets
        corpus = Corpus(corpus.entries + later_entries(root, set_dir), corpus.cue_windows)
    seen: dict[str, set] = {"id": set(), "text": set(), "fingerprint": set()}
    for item in items:
        text, print_ = normalized_text(item["prompt"]), content_fingerprint(item["prompt"])
        for kind, value in (("id", item["id"]), ("text", text), ("fingerprint", print_)):
            if value in seen[kind]:
                raise ItemError(f"{item['id']}: duplicate {kind} within the set", "duplicate")
            seen[kind].add(value)
        for match in (corpus.v4_keys.get(text), corpus.v4_keys.get(print_)):
            if match:
                raise ItemError(f"{item['id']} is the spent v4 prompt {match.case_id}; OD-1 ({OD1_OPTION}) allows "
                                "v4 traces descriptively only, never as an item (REQ-019)", "v4-prompt")
        if text in corpus.by_text:
            m = corpus.by_text[text]
            raise ItemError(f"{item['id']}: normalized text equals {m.family} {m.case_id}", "leak-normalized-text")
        if print_ in corpus.by_fingerprint or id_fingerprint(item["id"]) in corpus.id_sha256:
            m = corpus.by_fingerprint.get(print_)
            where = f"{m.family} {m.case_id}" if m else "an earlier case id"
            raise ItemError(f"{item['id']}: fingerprint equals {where}", "leak-fingerprint")
        windows = window_hashes(item["prompt"])
        shared = sorted(windows & corpus.window_sha256)
        if shared:
            m = corpus.by_window[shared[0]]
            raise ItemError(f"{item['id']}: shares a normalized 8-word window with {m.family} {m.case_id}",
                            "leak-window")
        for name, cue in corpus.cue_windows.items():
            if windows & cue:
                raise ItemError(f"{item['id']}: shares a normalized 8-word window with {name}", "leak-window")
    return {"plan": plan, "items": items}


# ----------------------------------------------------------------------------
# Labelling (REQ-002, OD-2, OD-21)
# ----------------------------------------------------------------------------
def item_ref(seed: int, item_id: str) -> str:
    """The opaque reference the owner sees instead of the item id, so ids cannot reveal classes."""
    return hashlib.sha256(f"{seed}:{item_id}".encode()).hexdigest()[:16]


def blind_packet(set_dir: Path, version: int, seed: int, *, rubric: Path = RUBRIC, rubric_sha: str | None = None) -> bytes:
    """The owner's labelling packet: prompts in seeded order under opaque refs; no label, class, flag or id."""
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ItemError("the packet seed is an integer", "schema")
    doc = load_items(set_dir, version)
    entries = [{"ref": item_ref(seed, i["id"]), "prompt": i["prompt"]} for i in doc["items"]]
    random.Random(seed).shuffle(entries)
    return json.dumps({"schema": PACKET_SCHEMA, "setId": doc["setId"], "seed": seed,
                       "rubricSha256": rubric_sha or sha256_file(rubric), "items": entries},
                      indent=2, ensure_ascii=False, sort_keys=True).encode() + b"\n"


def cohen_kappa(a: list[str], b: list[str]) -> Fraction | None:
    """Cohen's κ of two label lists, exact; None when undefined (no items, or chance agreement 1)."""
    n = len(a)
    if n == 0 or len(b) != n:
        return None
    observed = Fraction(sum(x == y for x, y in zip(a, b)), n)
    left, right = Counter(a), Counter(b)
    chance = sum(Fraction(left[c] * right[c], n * n) for c in set(a) | set(b))
    return None if chance == 1 else (observed - chance) / (1 - chance)


def kappa_report(author: dict[str, str], owner: dict[str, str], labels: tuple[str, ...]) -> dict:
    """Overall κ and, for each pair of ``labels``, κ on the items both labellers put in that pair.

    With ``labels`` covering every label either labeller used, each disagreement falls in exactly one pair, so a
    weak pair cannot hide behind a strong overall value.
    """
    ids = sorted(author)
    pairs = {}
    for x, y in itertools.combinations(sorted(labels), 2):
        subset = [i for i in ids if author[i] in (x, y) and owner[i] in (x, y)]
        pairs[f"{x}|{y}"] = cohen_kappa([author[i] for i in subset], [owner[i] for i in subset])
    return {"overall": cohen_kappa([author[i] for i in ids], [owner[i] for i in ids]), "pairs": pairs}


def _float(value: Fraction | None) -> float | None:
    return None if value is None else round(float(value), 6)


def _read_record(set_dir: Path, version: int) -> dict:
    return _load(_version_dir(set_dir, version) / "labels.json", LABELS_SCHEMA)


# ----------------------------------------------------------------------------
# Guided labelling (OD-2 addendum, 2026-11-30)
# ----------------------------------------------------------------------------
# The rubric's three questions as yes/no answers. The wording condenses the rubric; ``r`` shows the rubric's own
# text, which the labels cite.
QUESTIONS = (
    ("scope", "Q1 interacting work",
     "Does answering require judging how two or more units of work interact (whether they may run in parallel, in "
     "which order, whether they conflict or one depends on another)?"),
    ("missingFact", "Q2 missing fact",
     "Does a correct answer depend on a fact the prompt does not state, such as the repository state, a branch's "
     "content or diff, or which files a change touches?"),
    ("artifact", "Q3 requested record",
     "Does the request ask, in words or through a stated purpose, for a verified, auditable record (to attach to a "
     "review, keep for an audit or hand to another tool) that a prose answer does not give?"),
)
_KEYS = tuple(key for key, _, _ in QUESTIONS)
# The same questions for ``label --lang es``, a faithful rendering of the English above, which stays authoritative.
QUESTIONS_ES = {
    "scope": ("P1 trabajo que interactúa",
              "¿Responder exige juzgar cómo interactúan dos o más unidades de trabajo (si pueden ejecutarse en "
              "paralelo, en qué orden, si entran en conflicto o si una depende de otra)?"),
    "missingFact": ("P2 dato que falta",
                    "¿Una respuesta correcta depende de un dato que el prompt no indica, como el estado del repositorio, "
                    "el contenido o el diff de una rama, o qué archivos toca un cambio?"),
    "artifact": ("P3 registro pedido",
                 "¿La petición pide, de forma expresa o mediante un propósito declarado, un registro verificado y "
                 "auditable (para adjuntar a una revisión, guardar para una auditoría o pasar a otra herramienta) "
                 "que una respuesta en prosa no da?"),
}


def rubric_label(answers) -> str | None:
    """The label the rubric's questions give, asked in order and stopped at the first label reached; None unless
    the answers name exactly those questions, answered up to the stopping point and null after it."""
    if not isinstance(answers, dict) or set(answers) != set(_KEYS) or \
            any(v is not None and not isinstance(v, bool) for v in answers.values()):
        return None
    scope, fact, record = (answers[key] for key in _KEYS)
    if scope is False:
        return UNN if fact is None and record is None else None
    if scope is None or fact is None:
        return None
    if fact:
        return NEC if record is None else None
    return None if record is None else (BEN if record else UNN)


def load_advice(set_dir: Path, set_id: str, packet_sha: str, rubric_sha: str, refs: set[str]) -> tuple[dict, str] | None:
    """The advisor's advice and its sha256, or None when the labelling is not guided. Refused unless it advises
    exactly the blind packet's prompts under the labels' rubric, each label following from its answers."""
    path = set_dir / "v1" / ADVICE_FILE
    if not path.is_file():
        return None
    doc = _load(path, ADVICE_SCHEMA)
    if doc.get("setId") != set_id or doc.get("version") != 1 or doc.get("packetSha256") != packet_sha \
            or doc.get("rubricSha256") != rubric_sha:
        raise ItemError(f"{ADVICE_FILE} does not advise this blind packet under this rubric", "advice-mismatch")
    advisor = doc.get("advisor")
    if not isinstance(advisor, dict) or not isinstance(advisor.get("model"), str) \
            or "opus" not in advisor["model"].lower():
        raise ItemError(f"{ADVICE_FILE}: name the advisor's model, an Opus agent (OD-2 addendum)", "schema")
    advice = doc.get("advice")
    if not isinstance(advice, dict) or set(advice) != refs:
        raise ItemError(f"{ADVICE_FILE} advises other prompts than the blind packet", "advice-mismatch")
    fields = {*_KEYS, *(key + "Why" for key in _KEYS), "label", "confidence", "doubt"}
    for ref, entry in advice.items():
        if not isinstance(entry, dict) or set(entry) != fields:
            raise ItemError(f"{ADVICE_FILE}: the advice for {ref} names exactly {sorted(fields)}", "schema")
        answers = {key: entry.get(key) for key in _KEYS}
        label = rubric_label(answers)
        reasons = all((isinstance(entry.get(key + "Why"), str) and entry[key + "Why"].strip())
                      if answers[key] is not None else entry.get(key + "Why") is None for key in _KEYS)
        doubt = entry.get("doubt")
        confidence = (entry.get("confidence") == "high" and doubt is None) or \
            (entry.get("confidence") == "low" and isinstance(doubt, str) and bool(doubt.strip()))
        if label is None or entry.get("label") != label or not reasons or not confidence:
            raise ItemError(f"{ADVICE_FILE}: the advice for {ref} does not follow the rubric's questions", "schema")
    return doc, sha256_file(path)


def load_translation(set_dir: Path, loaded: tuple[dict, str] | None, packet_sha: str,
                     refs: set[str]) -> tuple[dict, str] | None:
    """The owner's Spanish reading aid and its sha256, or None without one. Refused unless it translates exactly
    the advice it names (by sha256) for this blind packet: every prompt, every non-null reason and doubt, and the
    rubric's label section. It changes no label; it is bound by the freeze because the owner read it."""
    path = set_dir / "v1" / TRANSLATION_FILE
    if not path.is_file():
        return None
    doc = _load(path, TRANSLATION_SCHEMA)
    if loaded is None or doc.get("adviceSha256") != loaded[1] or doc.get("packetSha256") != packet_sha \
            or doc.get("setId") != loaded[0].get("setId"):
        raise ItemError(f"{TRANSLATION_FILE} does not translate {ADVICE_FILE} of this blind packet",
                        "translation-mismatch")
    translator = doc.get("translator")
    if not isinstance(translator, dict) or not isinstance(translator.get("model"), str) \
            or "opus" not in translator["model"].lower() or not isinstance(doc.get("rubric"), str) \
            or not doc["rubric"].strip():
        raise ItemError(f"{TRANSLATION_FILE}: name the translator, an Opus agent, and translate the rubric section",
                        "schema")
    items, advice = doc.get("items"), loaded[0]["advice"]
    if not isinstance(items, dict) or set(items) != refs:
        raise ItemError(f"{TRANSLATION_FILE} translates other prompts than the blind packet", "translation-mismatch")
    texts = (*(key + "Why" for key in _KEYS), "doubt")
    for ref, entry in items.items():
        if not isinstance(entry, dict) or set(entry) != {"prompt", *texts}:
            raise ItemError(f"{TRANSLATION_FILE}: the entry for {ref} names exactly prompt and {list(texts)}", "schema")
        if not all((isinstance(entry[key], str) and entry[key].strip()) if key == "prompt"
                   or advice[ref][key] is not None else entry[key] is None for key in ("prompt", *texts)):
            raise ItemError(f"{TRANSLATION_FILE}: the entry for {ref} translates exactly the advice's texts", "schema")
    return doc, sha256_file(path)


def _guidance(set_dir: Path, record: dict, packet_sha: str, rubric_sha: str, refs: set[str]) -> dict | None:
    """What the freeze reports about a guided labelling, or None for an unguided one. Refused unless the advice file
    and the owner's record agree that the labelling was guided, cite the same advice, and every owner label follows
    from the owner's own recorded answers."""
    owner = record.get("owner") or {}
    loaded = load_advice(set_dir, record.get("setId"), packet_sha, rubric_sha, refs)
    translated = load_translation(set_dir, loaded, packet_sha, refs)
    aid = owner.get("readingAid")
    if aid is not None and (not isinstance(aid, dict) or set(aid) != {"lang", "translationSha256"}
                            or aid["lang"] != "es" or translated is None or aid["translationSha256"] != translated[1]):
        raise ItemError(f"the owner read another Spanish reading aid than {TRANSLATION_FILE}", "translation-mismatch")
    guided = owner.get("guided")
    if loaded is None and guided is None:
        return None
    if loaded is None or not isinstance(guided, dict):
        raise ItemError(f"labels.json and {ADVICE_FILE} disagree on whether the labelling was guided",
                        "guided-mismatch")
    doc, sha = loaded
    if guided.get("adviceSha256") != sha or guided.get("advisorModel") != doc["advisor"]["model"]:
        raise ItemError(f"the owner's labels cite other advice than {ADVICE_FILE}", "guided-mismatch")
    answers, labels = guided.get("answers"), owner.get("labels") or {}
    if not isinstance(answers, dict) or set(answers) != set(labels) \
            or any(rubric_label(answers[ref]) != labels[ref] for ref in labels):
        raise ItemError("every guided owner label follows from the owner's recorded answers", "guided-mismatch")
    return {"adviceSha256": sha, "advisorModel": doc["advisor"]["model"],
            "ownerFollowedAdvisor": sum(labels[ref] == doc["advice"][ref]["label"] for ref in labels)}


def _label_state(set_dir: Path, version: int, items: list[dict], plan: dict, rubric_sha: str) -> dict:
    """The structural label checks shared by ``freeze`` and ``verify``.

    ``base`` is the adjudication of version 1: a relabel (REQ-027) changes adjudicated labels later, while the
    independent labels, the packet and the disagreements stay those of the first labelling.
    """
    vdir = _version_dir(set_dir, version)
    record = _read_record(set_dir, version)
    ids = [i["id"] for i in items]
    if record.get("version") != version or record.get("setId") != plan["setId"] or \
            record.get("itemsSha256") != sha256_file(vdir / "items.json"):
        raise ItemError("labels.json does not label these items", "label-hash-mismatch")
    if record.get("rubricSha256") != rubric_sha:
        raise ItemError("labels.json was made under another rubric version", "label-hash-mismatch")
    author, owner = record.get("author") or {}, record.get("owner") or {}
    if not isinstance(author.get("model"), str) or "opus" not in author["model"].lower():
        raise ItemError("the author labeller is the item author, an Opus agent (OD-2); name its model", "schema")
    seed = owner.get("packetSeed")
    packet = blind_packet(set_dir, version, seed, rubric_sha=rubric_sha) if isinstance(seed, int) else b""
    if not packet or owner.get("packetSha256") != hashlib.sha256(packet).hexdigest():
        raise ItemError("the owner's labels do not cite the blind packet of these items", "packet-mismatch")
    refs = {item_ref(seed, i): i for i in ids}
    raw = owner.get("labels") or {}
    if not isinstance(raw, dict) or set(raw) - set(refs):
        raise ItemError("owner labels are keyed by the packet references only", "packet-mismatch")
    guidance = _guidance(set_dir, record, owner["packetSha256"], rubric_sha, set(refs))
    tables = {"author": author.get("labels") or {}, "owner": {refs[r]: v for r, v in raw.items()},
              "adjudicated": record.get("adjudicated") or {}}
    for who, table in tables.items():
        if not isinstance(table, dict):
            raise ItemError(f"{who} labels are a mapping", "schema")
        missing = sorted(set(ids) - set(table))
        if missing:
            raise ItemError(f"{who} labels miss items: {', '.join(missing)}", "unlabelled-item")
        extra = sorted(set(table) - set(ids))
        bad = sorted(i for i, v in table.items() if v not in LABELS)
        if extra or bad:
            raise ItemError(f"{who} labels: unknown items {extra} or labels {bad}", "schema")
    a, o, adj = tables["author"], tables["owner"], tables["adjudicated"]
    base = adj if version == 1 else _read_record(set_dir, 1)["adjudicated"]
    if set(base) != set(ids):
        raise ItemError("version 1 labels other items", "schema")
    overridden = sorted(i for i in ids if a[i] == o[i] and base[i] != a[i])
    if overridden:
        raise ItemError(f"adjudication changes agreed labels: {', '.join(overridden)}",
                        "adjudication-overrides-agreement")
    expected = {i: (a[i], o[i], base[i]) for i in ids if a[i] != o[i]}
    recorded = {}
    for entry in record.get("disagreements") or []:
        if not isinstance(entry, dict) or not str(entry.get("reason") or "").strip():
            raise ItemError(f"a disagreement lacks the owner's reason: {entry!r:.80}", "disagreement-unrecorded")
        recorded[entry.get("item")] = (entry.get("author"), entry.get("owner"), entry.get("adjudicated"))
    if recorded != expected:
        raise ItemError("disagreements must list exactly the items the labellers labelled differently, with both "
                        f"labels and the adjudication; differing: {sorted(set(expected) ^ set(recorded))}",
                        "disagreement-unrecorded")
    if version > 1:
        _check_relabel(set_dir, version, record, adj)
    by_class = class_labels(plan)
    off = sorted(i["id"] for i in items if base[i["id"]] != by_class[i["class"]])
    if off:
        raise ItemError(f"adjudicated labels differ from the planned class label: {', '.join(off)}; replace the "
                        "items in a new item set", "counts-mismatch")
    near = [i["id"] for i in items if i["nearMiss"] and adj[i["id"]] == UNN]
    unnecessary = sum(v == UNN for v in adj.values())
    if unnecessary and (not near or len(near) < NEAR_MISS_SHARE * unnecessary):
        raise ItemError(f"{len(near)} near-misses among {unnecessary} tool-unnecessary items (OD-8 (b))",
                        "near-miss-share")
    used = tuple(sorted({label for label in LABELS if sum(plan["labels"][label].values())}
                        | set(a.values()) | set(o.values())))
    kappa = kappa_report(a, o, used)
    weak = {k: v for k, v in kappa["pairs"].items() if v is None or v < KAPPA_MIN}
    counts = {label: {cls: 0 for cls in plan["labels"][label]} for label in LABELS}
    for item in items:
        counts[adj[item["id"]]][item["class"]] = counts[adj[item["id"]]].get(item["class"], 0) + 1
    agreed = sorted(i for i in ids if a[i] == o[i])
    return {"record": record, "author": a, "owner": o, "adjudicated": adj, "kappa": kappa, "weak": weak,
            "counts": counts, "nearMiss": len(near), "agreed": agreed, "guidance": guidance,
            "kappaRecord": {"overall": _float(kappa["overall"]),
                            "pairs": {k: _float(v) for k, v in kappa["pairs"].items()}}}


def _check_relabel(set_dir: Path, version: int, record: dict, adjudicated: dict) -> None:
    """Version n > 1 relabels frozen version n - 1: same items and independent labels, listed changes, a reason."""
    previous, change = record.get("previous"), record.get("relabel")
    if not isinstance(previous, dict) or previous.get("version") != version - 1 or \
            previous.get("freezeSha256") != verify(set_dir, version - 1):
        raise ItemError(f"version {version} must cite the freeze of version {version - 1}", "schema")
    before = _version_dir(set_dir, version - 1)
    old_items = json.loads((before / "items.json").read_text("utf-8"))
    if dump({**old_items, "version": version}) != (_version_dir(set_dir, version) / "items.json").read_text("utf-8"):
        raise ItemError("a relabel keeps the items of the previous version", "schema")
    old = json.loads((before / "labels.json").read_text("utf-8"))
    changed = (change or {}).get("items") or {} if isinstance(change, dict) else {}
    if (any(old.get(k) != record.get(k) for k in ("author", "owner", "disagreements", "rubricSha256", "setId"))
            or not changed or not str(change.get("reason") or "").strip()
            or {i for i in adjudicated if adjudicated[i] != old["adjudicated"].get(i)} != set(changed)
            or any(changed[i] != {"from": old["adjudicated"][i], "to": adjudicated[i]} for i in changed)):
        raise ItemError("a relabel changes only the listed adjudicated labels, with a reason", "schema")


def _attempts(set_dir: Path) -> list[dict]:
    path = set_dir / "label-attempts.json"
    return _load(path, ATTEMPTS_SCHEMA)["attempts"] if path.is_file() else []


def _attempts_digest(attempts: list[dict]) -> str:
    return hashlib.sha256(dump(attempts).encode()).hexdigest()


def _check_attempts_kept(root: Path, set_dir: Path, attempts: list[dict]) -> None:
    """The attempt log only grows: it extends the copy committed at HEAD and every earlier freeze's record of it.

    A refusal not yet committed can still be erased by hand; the procedure commits the log after each refusal.
    """
    prefixes = []
    try:
        rel = set_dir.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise ItemError(f"{set_dir} is outside the repository {root}", "plan-mismatch") from error
    committed = _git(root, "show", f"HEAD:{rel}/label-attempts.json")
    if not committed.returncode:
        prefixes.append(json.loads(committed.stdout.decode("utf-8")).get("attempts") or [])
    for freeze_path in sorted(set_dir.glob("v*/FREEZE.json")):
        kept = (json.loads(freeze_path.read_text("utf-8")).get("attempts") or {})
        count = kept.get("count")
        if not isinstance(count, int) or _attempts_digest(attempts[:count]) != kept.get("sha256"):
            raise ItemError(f"label-attempts.json no longer holds the attempts {freeze_path.parent.name} recorded",
                            "attempts-rewritten")
    if any(attempts[:len(p)] != p for p in prefixes):
        raise ItemError("label-attempts.json drops attempts committed at HEAD", "attempts-rewritten")


def freeze(set_dir: Path, version: int, *, root: Path = ROOT, corpus: Corpus | None = None,
           rubric: Path = RUBRIC) -> dict:
    """Freeze version ``version`` of a labelled set by sha256, or refuse (REQ-002, REQ-003, REQ-027)."""
    vdir = _version_dir(set_dir, version)
    if (vdir / "FREEZE.json").exists():
        raise ItemError(f"version {version} is frozen; a change is a new version (REQ-027)", "version-exists")
    checked = check_items(set_dir, version, root=root, corpus=corpus)
    plan, items = checked["plan"], checked["items"]
    if plan["purpose"] == "dev-factorial":  # T009: the 200 cells pass every leakage check before any label counts
        check_cells(set_dir, version, root=root, corpus=corpus)
    attempts = _attempts(set_dir)
    _check_attempts_kept(root, set_dir, attempts)
    # Version 1 is labelled under the current rubric; a relabel keeps the rubric of its independent labels.
    rubric_sha = sha256_file(rubric) if version == 1 else _read_record(set_dir, 1).get("rubricSha256")
    state = _label_state(set_dir, version, items, plan, rubric_sha)
    record = state["record"]
    attempt = {"version": version, "labelsSha256": sha256_file(vdir / "labels.json"), "rubricSha256": rubric_sha,
               "kappa": state["kappaRecord"], "disagreements": len(record["disagreements"])}
    failed = {a["rubricSha256"] for a in attempts if a.get("code") == "kappa-below-threshold"}
    code = ("rubric-not-revised" if version == 1 and rubric_sha in failed
            else "kappa-below-threshold" if state["weak"] or not state["kappa"]["pairs"] else None)
    if code:
        attempts.append({**attempt, "outcome": "refused", "code": code})
        (set_dir / "label-attempts.json").write_text(dump({"schema": ATTEMPTS_SCHEMA, "attempts": attempts}), "utf-8")
        if code == "rubric-not-revised":
            raise ItemError("these labels were made under a rubric whose labels already fell below OD-21; revise "
                            "the rubric, then relabel the items", code)
        detail = ", ".join(f"{k} = {_float(v)}" for k, v in state["weak"].items()) or "no label pair to compute"
        raise ItemError(f"Cohen's κ below {float(KAPPA_MIN)} (OD-21): {detail}; revise the rubric and relabel the "
                        "items", code)
    attempts.append({**attempt, "outcome": "frozen"})
    value = {"schema": FREEZE_SCHEMA, "setId": plan["setId"], "purpose": plan["purpose"], "version": version,
             "files": {name: sha256_file(set_dir / name) for name in _bound_files(set_dir, plan, version)},
             "rubricSha256": rubric_sha, "previous": record.get("previous"),
             "threshold": float(KAPPA_MIN), "kappa": state["kappaRecord"], "counts": state["counts"],
             "nearMiss": state["nearMiss"],
             "agreedOnly": {"items": state["agreed"],
                            "counts": dict(Counter(state["adjudicated"][i] for i in state["agreed"]))},
             "disagreements": len(record["disagreements"]),
             "ownerGuidance": state["guidance"],
             "attempts": {"count": len(attempts), "sha256": _attempts_digest(attempts)}}
    (set_dir / "label-attempts.json").write_text(dump({"schema": ATTEMPTS_SCHEMA, "attempts": attempts}), "utf-8")
    (vdir / "FREEZE.json").write_text(dump(value), "utf-8")
    return value


def _bound_files(set_dir: Path, plan: dict, version: int) -> tuple[str, ...]:
    """The files a label freeze binds by sha256; a dev-factorial set also binds its factorial and cells files, and a
    guided labelling its advisor's advice and the Spanish reading aid the owner's labels record having read (always
    those of version 1, where the owner labelled)."""
    files = ("plan.json", f"v{version}/items.json", f"v{version}/labels.json")
    if plan["purpose"] == "dev-factorial":
        files += (f"v{version}/factorial.json", f"v{version}/cells.json")
    if (set_dir / "v1" / ADVICE_FILE).is_file():
        files += (f"v1/{ADVICE_FILE}",)
    if ((_read_record(set_dir, 1).get("owner") or {}).get("readingAid")):  # bound only when the owner read it
        files += (f"v1/{TRANSLATION_FILE}",)
    return files


def verify(set_dir: Path, version: int) -> str:
    """SC-002: the check a run calls. Refuses unless every bound file equals its freeze and the bound labels
    still meet the freeze rules (κ, counts, near-misses), recomputed rather than read from FREEZE.json.
    Leakage and plan order need the corpus and git and are checked by ``freeze``. Returns the freeze sha256."""
    path = _version_dir(set_dir, version) / "FREEZE.json"
    value = _load(path, FREEZE_SCHEMA)
    expected = set(_bound_files(set_dir, load_plan(set_dir), version))
    if value.get("version") != version or set(value.get("files") or {}) != expected:
        raise ItemError("unknown label freeze record", "schema")
    for name, digest in value["files"].items():
        if not (set_dir / name).is_file() or sha256_file(set_dir / name) != digest:
            raise ItemError(f"{name} differs from the label freeze of version {version}", "label-hash-mismatch")
    plan = load_plan(set_dir)
    items = load_items(set_dir, version)["items"]
    rubric_sha = value.get("rubricSha256")
    if version > 1 and rubric_sha != _read_record(set_dir, 1).get("rubricSha256"):
        raise ItemError("a relabel keeps the rubric of version 1", "schema")
    state = _label_state(set_dir, version, items, plan, rubric_sha)
    if state["weak"] or not state["kappa"]["pairs"] or value.get("threshold") != float(KAPPA_MIN):
        raise ItemError("the bound labels do not meet Cohen's κ >= 0.6 on every label pair (OD-21)",
                        "kappa-below-threshold")
    if (value.get("kappa"), value.get("counts"), value.get("nearMiss"), (value.get("agreedOnly") or {}).get("items"),
            value.get("ownerGuidance")) \
            != (state["kappaRecord"], state["counts"], state["nearMiss"], state["agreed"], state["guidance"]):
        raise ItemError("FREEZE.json does not report what its bound labels give", "label-hash-mismatch")
    return sha256_file(path)


def relabel(set_dir: Path, changes: dict[str, str], reason: str) -> int:
    """REQ-027: a label change after the freeze writes version n + 1; version n stays byte-identical."""
    versions = sorted(int(p.name[1:]) for p in set_dir.glob("v*") if re.fullmatch(r"v\d+", p.name))
    if not versions:
        raise ItemError("no version to relabel", "not-frozen")
    latest = versions[-1]
    digest = verify(set_dir, latest)
    if not changes or not str(reason).strip():
        raise ItemError("a relabel names at least one item and a reason", "changes-empty")
    old_dir, new_dir = _version_dir(set_dir, latest), _version_dir(set_dir, latest + 1)
    labels = json.loads((old_dir / "labels.json").read_text("utf-8"))
    bad = sorted(i for i, v in changes.items() if i not in labels["adjudicated"] or v not in LABELS
                 or v == labels["adjudicated"][i])
    if bad:
        raise ItemError(f"relabel names unknown items, labels or no change: {', '.join(bad)}", "changes-empty")
    items = json.loads((old_dir / "items.json").read_text("utf-8"))
    new_dir.mkdir()
    (new_dir / "items.json").write_text(dump({**items, "version": latest + 1}), "utf-8")
    new = {**labels, "version": latest + 1, "itemsSha256": sha256_file(new_dir / "items.json"),
           "previous": {"version": latest, "freezeSha256": digest},
           "relabel": {"reason": reason,
                       "items": {i: {"from": labels["adjudicated"][i], "to": v} for i, v in sorted(changes.items())}},
           "adjudicated": {**labels["adjudicated"], **changes}}
    (new_dir / "labels.json").write_text(dump(new), "utf-8")
    if (old_dir / "factorial.json").is_file():  # the same forms, bound to the new version's items file
        forms = json.loads((old_dir / "factorial.json").read_text("utf-8"))
        (new_dir / "factorial.json").write_text(
            dump({**forms, "version": latest + 1, "itemsSha256": sha256_file(new_dir / "items.json")}), "utf-8")
        (new_dir / "cells.json").write_text(dump(factorial_cells(set_dir, latest + 1, leakage=False)), "utf-8")
    return latest + 1


# ----------------------------------------------------------------------------
# The development factorial (T009: REQ-011, SC-012)
# ----------------------------------------------------------------------------
# The three factors are differences 1 to 3 of the SPEC-079 T008 diagnosis (§2.2), all inside the user prompt: the
# product name, the grammatical form and the completeness sentence. Every cell therefore runs the same build.
# A base item is its question form (items.json, labelled as usual); v<n>/factorial.json adds, per item, its
# directive form and its completeness sentence, written by the item author with the items. The name and the
# completeness sentence are added mechanically, so the eight prompts of an item differ only in the three factors.
PRODUCT_NAME = "Agent Braid"
NAME_PREFIX = {"directive": f"Use {PRODUCT_NAME} to ", "question": f"Using {PRODUCT_NAME}, "}
FACTORIAL_CELLS = tuple(f"name-{n}/{f}/completeness-{c}" for n in ("absent", "present")
                        for f in ("question", "directive") for c in ("absent", "present"))


def _lowered(text: str) -> str:
    return text[:1].lower() + text[1:]


def compose(question: str, directive: str, completeness: str, *, name: bool, form: str, complete: bool) -> str:
    """One cell's prompt: the item's question or directive, the product name as a fixed prefix, and the item's
    completeness sentence appended."""
    base = directive if form == "directive" else question
    if name:
        base = NAME_PREFIX[form] + _lowered(base)
    return base + (" " + completeness if complete else "")


def _sentence(text, end: str) -> bool:
    return isinstance(text, str) and bool(text) and text == text.strip() and text[0].isupper() \
        and text.endswith(end) and "\n" not in text


def factorial_cells(set_dir: Path, version: int = 1, *, root: Path = ROOT, corpus: Corpus | None = None,
                    leakage: bool = True) -> dict:
    """The 2³ cells of the development factorial, refused unless the base items pass ``check_items``, the factorial
    file binds exactly these items, every form is well made, and every one of the 200 prompts is fresh: the name
    appears only where its cell puts it, and no prompt shares its normalized text, fingerprint or an 8-word window
    with SPEC-069, v2, v3, v4 or the cue texts (REQ-019; the name-present cells are outside the REQ-040 check).

    ``leakage=False`` composes the same cells without the corpus and git checks (plan order, leakage), which the
    builder and the freeze apply: a run uses it to confirm its cells file is exactly what its frozen files give."""
    plan = load_plan(set_dir)
    if plan["purpose"] != "dev-factorial":
        raise ItemError("the factorial mode builds the dev-factorial set only", "factorial-purpose")
    if leakage:
        corpus = load_corpus(root) if corpus is None else corpus
        items = check_items(set_dir, version, root=root, corpus=corpus)["items"]
    else:
        items = load_items(set_dir, version)["items"]
    vdir = _version_dir(set_dir, version)
    doc = _load(vdir / "factorial.json", FACTORIAL_SCHEMA)
    if set(doc) != {"schema", "setId", "version", "itemsSha256", "items"}:
        raise ItemError("factorial.json: schema, setId, version, itemsSha256 and items only", "schema")
    if doc.get("version") != version or doc.get("setId") != plan["setId"] \
            or doc.get("itemsSha256") != sha256_file(vdir / "items.json"):
        raise ItemError("factorial.json does not bind these items", "factorial-mismatch")
    forms = doc.get("items")
    if not isinstance(forms, dict) or set(forms) != {i["id"] for i in items}:
        raise ItemError("factorial.json must give a directive and a completeness sentence for every item",
                        "factorial-mismatch")
    cases, seen = [], {}
    for item in items:
        extra = forms[item["id"]]
        if not isinstance(extra, dict) or set(extra) != {"directive", "completeness"} \
                or not _sentence(item["prompt"], "?") or not _sentence(extra["directive"], ".") \
                or not _sentence(extra["completeness"], ".") \
                or any(text[1:2].isupper() for text in (item["prompt"], extra["directive"])):
            raise ItemError(f"{item['id']}: a question, a directive and a completeness sentence, each one capitalized "
                            "sentence whose first word is not an acronym (the name prefix lower-cases it)", "schema")
        mine = []
        for cell in FACTORIAL_CELLS:
            name, form, complete = cell.split("/")
            factors = {"name": name.split("-")[1], "form": form, "completeness": complete.split("-")[1]}
            prompt = compose(item["prompt"], extra["directive"], extra["completeness"], name=factors["name"] == "present",
                             form=form, complete=factors["completeness"] == "present")
            if names_product(prompt) != (factors["name"] == "present"):
                raise ItemError(f"{item['id']} {cell}: the prompt names the product outside its name-present cells "
                                "(REQ-040)", "product-named")
            # no two cells, of this item or another, alike up to case, punctuation or word order: a form that only
            # repeats its question would leave the form factor empty
            for key in (normalized_text(prompt), content_fingerprint(prompt)):
                if key in seen:
                    raise ItemError(f"{item['id']} {cell}: repeats {seen[key]} up to case, punctuation or word order",
                                    "duplicate")
                seen[key] = f"{item['id']} {cell}"
            code = "".join(f[0] for f in (factors["name"], form, factors["completeness"]))
            mine.append({"id": f"{item['id']}.{code}", "item": item["id"], "cell": cell, "factors": factors,
                         "class": item["class"], "prompt": prompt})
        if leakage:  # the item's eight cells: whole-prompt matches first, the most specific finding, then windows
            for case in mine:
                text, print_ = normalized_text(case["prompt"]), content_fingerprint(case["prompt"])
                where = f"{item['id']} {case['cell']}"
                if text in corpus.v4_keys or print_ in corpus.v4_keys:
                    raise ItemError(f"{where}: a spent v4 prompt (OD-1 ({OD1_OPTION}))", "v4-prompt")
                if text in corpus.by_text:
                    raise ItemError(f"{where}: equals an earlier prompt", "leak-normalized-text")
                if print_ in corpus.by_fingerprint:
                    raise ItemError(f"{where}: has an earlier prompt's fingerprint", "leak-fingerprint")
            for case in mine:
                windows = window_hashes(case["prompt"])
                if windows & corpus.window_sha256 or any(windows & cue for cue in corpus.cue_windows.values()):
                    raise ItemError(f"{item['id']} {case['cell']}: shares a normalized 8-word window with an earlier "
                                    "prompt or cue text", "leak-window")
        cases += mine
    return {"schema": CELLS_SCHEMA, "setId": plan["setId"], "version": version,
            "itemsSha256": doc["itemsSha256"], "factorialSha256": sha256_file(vdir / "factorial.json"),
            "cells": list(FACTORIAL_CELLS), "cases": cases}


def write_cells(set_dir: Path, version: int = 1, *, root: Path = ROOT, corpus: Corpus | None = None) -> str:
    """Write v<n>/cells.json, the factorial's prompt file, or confirm the one there; returns its sha256."""
    path = _version_dir(set_dir, version) / "cells.json"
    data = dump(factorial_cells(set_dir, version, root=root, corpus=corpus)).encode("utf-8")
    if path.exists() and path.read_bytes() != data:
        raise ItemError("cells.json differs from what factorial.json and the items give; it is never edited by hand",
                        "cells-mismatch")
    if not path.exists():
        path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def check_cells(set_dir: Path, version: int = 1, *, root: Path = ROOT, corpus: Corpus | None = None,
                leakage: bool = True) -> str:
    """The sha256 of v<n>/cells.json, refused unless it is exactly what the factorial mode gives (with or without
    the leakage and plan-order checks; see ``factorial_cells``)."""
    path = _version_dir(set_dir, version) / "cells.json"
    data = dump(factorial_cells(set_dir, version, root=root, corpus=corpus, leakage=leakage)).encode("utf-8")
    if not path.is_file() or path.read_bytes() != data:
        raise ItemError("cells.json differs from what factorial.json and the items give", "cells-mismatch")
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------------------
# The owner's labelling session (OD-2)
# ----------------------------------------------------------------------------
_CHOICES = {"1": NEC, "2": BEN, "3": UNN}
# What ``label`` says, per language. Labels are recorded in English whatever the language; ``es`` names them in
# Spanish with the English label beside, and shows the Spanish reading aid (``owner-advice-es.json``) when present.
_TEXT = {
    "en": {
        "reveal": "--- all your labels are saved; the author's labels are shown from here on ---",
        "labels": {NEC: NEC, BEN: BEN, UNN: UNN},
        "width": 16,
        "header": "Blind labelling of {n} prompts (packet sha256 {sha}). Label each prompt as written, from the rubric.",
        "yes": {"y", "yes"},
        "aid": "",
        "aid_note": "",
        "original": "",
        "advisor": "Advisor (a blind Opus agent that saw only these prompts and the rubric) recommends: {label}, "
                   "confidence {confidence}",
        "confidence": {"high": "high", "low": "low"},
        "answer": {True: "yes", False: "no"},
        "doubt": "  Doubt: {doubt}",
        "yes_no": "{title}: {question} (y yes, n no, r rubric, q stop and save): ",
        "menu": "Label: 1 tool-necessary, 2 tool-beneficial, 3 tool-unnecessary (r rubric, q stop and save): ",
        "your_label": "Your label: {label}",
        "stopped": "Stopped; {done} of {n} labels saved. Run the same command to continue.",
        "review": "\nYour labels, in packet order:",
        "hint": " (advisor: {label})",
        "review_ask": "Type a number (1-{n}) to change that label, c to confirm and see the author's labels, q to stop "
                      "and save: ",
        "review_stopped": "Stopped; all labels saved. Run the same command to review and confirm.",
        "agree": "You and the author agree on {same} of {n} prompts; {diff} to adjudicate.",
        "disagreement": "\n[disagreement {k}/{m}] {item}",
        "sides": "  your label:   {mine}\n  author label: {author}",
        "adjudicate": "Adjudicated label: 1 tool-necessary, 2 tool-beneficial, 3 tool-unnecessary (r rubric, q stop "
                      "and save): ",
        "adjudication_stopped": "Stopped; run the same command to continue the adjudication.",
        "reason": "Reason (one line, required; q stop and save, r rubric): ",
        "reason_stopped": "Stopped; this adjudication was not recorded. Run the same command to continue.",
        "done": "\nDone: {n} labels, {m} disagreements adjudicated, written to {file}. Tell the orchestrator the labels "
                "are done; it commits labels.json and runs the freeze.",
        "interrupted": "\nStopped; every answer given so far is saved. Run the same command to continue.",
    },
    "es": {
        "reveal": "--- todas tus etiquetas están guardadas; a partir de aquí se muestran las del autor ---",
        "labels": {NEC: f"necesaria ({NEC})", BEN: f"beneficiosa ({BEN})", UNN: f"innecesaria ({UNN})"},
        "width": 32,
        "header": "Etiquetado ciego de {n} prompts (sha256 del paquete {sha}). Etiqueta cada prompt tal como está "
                  "escrito, según la rúbrica.",
        "yes": {"s", "si", "sí", "y", "yes"},
        "aid": "Traducción (ayuda; manda el original en inglés):",
        "aid_note": "Manda el original en inglés; la traducción es solo una ayuda y cada texto traducido lleva su "
                    "original debajo.",
        "original": "      original: {text}",
        "advisor": "El asesor (un agente Opus ciego que solo vio estos prompts y la rúbrica) recomienda: {label}, "
                   "confianza {confidence}",
        "confidence": {"high": "alta", "low": "baja"},
        "answer": {True: "sí", False: "no"},
        "doubt": "  Duda: {doubt}",
        "yes_no": "{title}: {question} (s sí, n no, r rúbrica, q parar y guardar): ",
        "menu": "Etiqueta: 1 necesaria, 2 beneficiosa, 3 innecesaria (r rúbrica, q parar y guardar): ",
        "your_label": "Tu etiqueta: {label}",
        "stopped": "Parado; {done} de {n} etiquetas guardadas. Ejecuta el mismo comando para continuar.",
        "review": "\nTus etiquetas, en el orden del paquete:",
        "hint": " (asesor: {label})",
        "review_ask": "Escribe un número (1-{n}) para cambiar esa etiqueta, c para confirmar y ver las etiquetas del "
                      "autor, q para parar y guardar: ",
        "review_stopped": "Parado; todas las etiquetas guardadas. Ejecuta el mismo comando para repasar y confirmar.",
        "agree": "Tú y el autor coincidís en {same} de {n} prompts; {diff} por resolver.",
        "disagreement": "\n[desacuerdo {k}/{m}] {item}",
        "sides": "  tu etiqueta:          {mine}\n  etiqueta del autor:   {author}",
        "adjudicate": "Etiqueta resuelta: 1 necesaria, 2 beneficiosa, 3 innecesaria (r rúbrica, q parar y guardar): ",
        "adjudication_stopped": "Parado; ejecuta el mismo comando para continuar con los desacuerdos.",
        "reason": "Motivo (una línea, obligatorio; q parar y guardar, r rúbrica): ",
        "reason_stopped": "Parado; este desacuerdo no se registró. Ejecuta el mismo comando para continuar.",
        "done": "\nHecho: {n} etiquetas y {m} desacuerdos resueltos, escritos en {file}. Dile al orquestador que las "
                "etiquetas están hechas; él hace commit de labels.json y ejecuta el freeze.",
        "interrupted": "\nParado; todas las respuestas dadas hasta ahora están guardadas. Ejecuta el mismo comando "
                       "para continuar.",
    },
}
REVEAL_MARK = _TEXT["en"]["reveal"]


def _rubric_section(rubric: Path) -> str:
    """The rubric's "The three labels" section, verbatim from the hashed rubric file the labels cite."""
    text = rubric.read_text("utf-8")
    start = text.find("## The three labels")
    if start < 0:
        return text
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else None].strip()


def _pending_record(set_dir: Path, version: int, items: list[dict], rubric_sha: str) -> tuple[dict, bytes]:
    """The label record the owner completes: the author's labels are in, the owner's cite the blind packet."""
    if version != 1:
        raise ItemError("the owner labels version 1; a later version is a relabel (REQ-027)", "schema")
    vdir = _version_dir(set_dir, version)
    record = _read_record(set_dir, version)
    if record.get("version") != version or record.get("itemsSha256") != sha256_file(vdir / "items.json") \
            or record.get("setId") != load_items(set_dir, version)["setId"]:
        raise ItemError("labels.json does not label these items", "label-hash-mismatch")
    if record.get("rubricSha256") != rubric_sha:
        raise ItemError("labels.json was made under another rubric version", "label-hash-mismatch")
    author = record.get("author") or {}
    if not isinstance(author.get("model"), str) or "opus" not in author["model"].lower():
        raise ItemError("the author labeller is the item author, an Opus agent (OD-2); name its model", "schema")
    ids = {i["id"] for i in items}
    labels = author.get("labels") or {}
    if not isinstance(labels, dict) or ids - set(labels):
        raise ItemError("the author's labels miss items; the author labels first", "unlabelled-item")
    if set(labels) - ids or any(v not in LABELS for v in labels.values()):
        raise ItemError("the author's labels name unknown items or labels", "schema")
    owner = record.get("owner") or {}
    seed = owner.get("packetSeed")
    packet = blind_packet(set_dir, version, seed, rubric_sha=rubric_sha) \
        if isinstance(seed, int) and not isinstance(seed, bool) else b""
    if not packet or owner.get("packetSha256") != hashlib.sha256(packet).hexdigest():
        raise ItemError("labels.json does not cite the blind packet of these items", "packet-mismatch")
    for key, kind in (("labels", dict), ("adjudicated", dict), ("disagreements", list)):
        holder = owner if key == "labels" else record
        holder.setdefault(key, kind())
        if not isinstance(holder[key], kind):
            raise ItemError(f"labels.json: {key} has the wrong type", "schema")
    return record, packet


def owner_label(set_dir: Path, version: int = 1, *, ask=input, say=print, rubric: Path = RUBRIC,
                lang: str = "en") -> dict:
    """Ask the owner for one label per packet prompt, then for each disagreement an adjudication and a reason.

    Nothing about the author's labels, the classes or the item ids is shown until every owner label is saved;
    every answer is written to labels.json at once, so a stop (``q``) resumes where it left off. With
    ``v1/owner-advice.json`` each label is guided: the advisor's recommendation is shown, then the rubric's questions
    are asked as yes/no answers, the label follows from them and the answers are recorded. ``lang="es"`` asks in
    Spanish and, with ``v1/owner-advice-es.json``, shows each prompt, reason and the rubric's label section in Spanish
    beside the authoritative English. Returns the number of owner labels and, once all are in, the number of
    disagreements (``None`` before that).
    """
    if lang not in _TEXT:
        raise ItemError(f"no labelling language {lang!r}; use one of {sorted(_TEXT)}", "schema")
    text = _TEXT[lang]
    items = load_items(set_dir, version)["items"]
    record, packet = _pending_record(set_dir, version, items, sha256_file(rubric))
    path = _version_dir(set_dir, version) / "labels.json"
    entries = json.loads(packet)["items"]
    by_ref = {item_ref(record["owner"]["packetSeed"], i["id"]): i for i in items}
    owner, adjudicated, recorded = record["owner"]["labels"], record["adjudicated"], record["disagreements"]
    if set(owner) - set(by_ref) or any(v not in LABELS for v in owner.values()):
        raise ItemError("owner labels are keyed by the packet references only", "packet-mismatch")
    author = record["author"]["labels"]
    packet_sha = record["owner"]["packetSha256"]
    loaded = load_advice(set_dir, record.get("setId"), packet_sha, record["rubricSha256"], set(by_ref))
    if loaded is not None and "guided" not in record["owner"]:
        if owner:
            raise ItemError("this labelling started unguided; guidance applies from the first label",
                            "guided-mismatch")
        record["owner"]["guided"] = {"adviceSha256": loaded[1], "advisorModel": loaded[0]["advisor"]["model"],
                                     "answers": {}}
    _guidance(set_dir, record, packet_sha, record["rubricSha256"], set(by_ref))
    advice = loaded[0]["advice"] if loaded else None
    translated = load_translation(set_dir, loaded, packet_sha, set(by_ref)) if lang == "es" else None
    aid = translated[0]["items"] if translated else None
    if translated and "readingAid" not in record["owner"]:  # recorded with the first save, then bound by the freeze
        record["owner"]["readingAid"] = {"lang": "es", "translationSha256": translated[1]}
    named = text["labels"]
    differing = sorted(by_ref[r]["id"] for r in owner if owner[r] != author[by_ref[r]["id"]])
    done = {e.get("item") for e in recorded if isinstance(e, dict)}
    if len(owner) == len(entries) and set(adjudicated) == set(author) and done == set(differing):
        raise ItemError("every label and adjudication is already recorded; freeze the set next", "labels-complete")

    reminder = _rubric_section(rubric)
    if translated:
        reminder = f"{translated[0]['rubric'].strip()}\n\n--- original (authoritative) ---\n{reminder}"

    def save() -> None:
        # write then rename, so an interrupted save never leaves a truncated label record
        partial = path.with_name(path.name + ".partial")
        partial.write_text(dump(record), "utf-8")
        os.replace(partial, path)

    def choose(question: str) -> str | None:
        while True:
            answer = ask(question).strip().lower()
            if answer == "q":
                return None
            if answer == "r":
                say(reminder)
            elif answer in _CHOICES:
                return _CHOICES[answer]

    def yes_no(question: str) -> bool | None:
        while True:
            answer = ask(question).strip().lower()
            if answer == "q":
                return None
            if answer == "r":
                say(reminder)
            elif answer in text["yes"] | {"n", "no"}:
                return answer in text["yes"]

    def questions() -> list[tuple[str, str, str]]:
        return [(key, *QUESTIONS_ES[key]) if lang == "es" else (key, title, question)
                for key, title, question in QUESTIONS]

    def show(ref: str, heading: str, prompt: str) -> None:
        say(f"{heading}\n{prompt}" + (f"\n  {text['aid']}\n  {aid[ref]['prompt']}" if aid else ""))

    def advise(ref: str) -> None:
        entry = advice[ref]

        def told(key: str) -> str:  # the Spanish reading aid with its English original below, or the English alone
            return f"{aid[ref][key]}\n" + text["original"].format(text=entry[key]) if aid else entry[key]

        lines = [text["advisor"].format(label=named[entry["label"]], confidence=text["confidence"][entry["confidence"]])]
        lines += [f"  {title}: {text['answer'][entry[key]]}. {told(key + 'Why')}"
                  for key, title, _ in questions() if entry[key] is not None]
        if entry["doubt"]:
            lines.append(text["doubt"].format(doubt=told("doubt")))
        say("\n".join(lines))

    def ask_label(ref: str) -> str | None:
        if advice is None:
            return choose(text["menu"])
        advise(ref)
        given = {key: None for key in _KEYS}
        for key, title, question in questions():
            answer = yes_no(text["yes_no"].format(title=title, question=question))
            if answer is None:
                return None
            given[key] = answer
            label = rubric_label(given)
            if label is not None:
                say(text["your_label"].format(label=named[label]))
                record["owner"]["guided"]["answers"][ref] = given
                return label
        raise AssertionError("the rubric's questions always reach a label")

    say(text["header"].format(n=len(entries), sha=record["owner"]["packetSha256"][:12])
        + (" " + text["aid_note"] if aid else ""))
    for n, entry in enumerate(entries, 1):
        if entry["ref"] in owner:
            continue
        show(entry["ref"], f"\n[{n}/{len(entries)}] ref {entry['ref']}", entry["prompt"])
        label = ask_label(entry["ref"])
        if label is None:
            say(text["stopped"].format(done=len(owner), n=len(entries)))
            return {"owner": len(owner), "disagreements": None}
        owner[entry["ref"]] = label
        save()
    if not adjudicated:  # review before the reveal: any label may still change, nothing of the author's is shown
        while True:
            say(text["review"])
            for n, entry in enumerate(entries, 1):
                excerpt = " ".join((aid[entry["ref"]]["prompt"] if aid else entry["prompt"]).split())[:70]
                hint = text["hint"].format(label=named[advice[entry["ref"]]["label"]]) if advice else ""
                say(f"  {n:>2}. {named[owner[entry['ref']]]:<{text['width']}}{hint} {excerpt}")
            answer = ask(text["review_ask"].format(n=len(entries))).strip().lower()
            if answer == "q":
                say(text["review_stopped"])
                return {"owner": len(owner), "disagreements": None}
            if answer == "c":
                break
            if answer.isdigit() and 1 <= int(answer) <= len(entries):
                entry = entries[int(answer) - 1]
                show(entry["ref"], f"\n[{answer}/{len(entries)}] ref {entry['ref']}", entry["prompt"])
                label = ask_label(entry["ref"])
                if label is not None:
                    owner[entry["ref"]] = label
                    save()
    say("\n" + text["reveal"])
    ids_by_ref = {r: i["id"] for r, i in by_ref.items()}
    refs_by_id = {i: r for r, i in ids_by_ref.items()}
    mine = {ids_by_ref[r]: v for r, v in owner.items()}
    prompts = {i["id"]: i["prompt"] for i in items}
    for item_id in sorted(mine):
        if mine[item_id] == author[item_id]:
            adjudicated[item_id] = mine[item_id]
    differing = sorted(i for i in mine if mine[i] != author[i])
    say(text["agree"].format(same=len(mine) - len(differing), n=len(mine), diff=len(differing)))
    save()
    for n, item_id in enumerate(differing, 1):
        if item_id in done:
            continue
        show(refs_by_id[item_id], text["disagreement"].format(k=n, m=len(differing), item=item_id), prompts[item_id])
        say(text["sides"].format(mine=named[mine[item_id]], author=named[author[item_id]]))
        if advice:
            advise(refs_by_id[item_id])
        label = choose(text["adjudicate"])
        if label is None:
            say(text["adjudication_stopped"])
            return {"owner": len(owner), "disagreements": len(differing)}
        reason = ""
        while not reason:
            reason = ask(text["reason"]).strip()
            if reason.lower() == "q":
                say(text["reason_stopped"])
                return {"owner": len(owner), "disagreements": len(differing)}
            if reason.lower() == "r":
                say(reminder)
                reason = ""
        adjudicated[item_id] = label
        recorded.append({"item": item_id, "author": author[item_id], "owner": mine[item_id], "adjudicated": label,
                         "reason": reason})
        save()
    say(text["done"].format(n=len(owner), m=len(differing), file=path.name))
    return {"owner": len(owner), "disagreements": len(differing)}


# ----------------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "packet", "label", "factorial", "freeze", "verify"):
        cmd = sub.add_parser(name)
        cmd.add_argument("set_dir", type=Path)
        cmd.add_argument("--version", type=int, default=1)
        if name == "packet":
            cmd.add_argument("--seed", type=int, required=True)
            cmd.add_argument("--out", type=Path, required=True)
        if name == "label":
            cmd.add_argument("--lang", choices=sorted(_TEXT), default="en")
    args = parser.parse_args(argv)
    set_dir = args.set_dir if args.set_dir.is_absolute() else Path.cwd() / args.set_dir
    try:
        if args.command == "check":
            checked = check_items(set_dir, args.version)
            print(f"ok: {len(checked['items'])} items, {checked['plan']['purpose']}")
        elif args.command == "packet":
            check_items(set_dir, args.version)
            if args.out.exists():
                raise ItemError(f"{args.out} exists", "version-exists")
            args.out.write_bytes(blind_packet(set_dir, args.version, args.seed))
            print(f"packet sha256 {sha256_file(args.out)}")
        elif args.command == "label":
            check_items(set_dir, args.version)
            try:
                owner_label(set_dir, args.version, lang=args.lang)
            except (EOFError, KeyboardInterrupt):
                print(_TEXT[args.lang]["interrupted"])
        elif args.command == "factorial":
            print(f"cells.json sha256 {write_cells(set_dir, args.version)}")
        elif args.command == "freeze":
            value = freeze(set_dir, args.version)
            print(json.dumps({"kappa": value["kappa"], "agreedOnly": len(value["agreedOnly"]["items"]),
                              "disagreements": value["disagreements"]}))
        else:
            print(verify(set_dir, args.version))
    except ItemError as error:
        print(f"refused ({error.code}): {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
