# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 cycle 2 (REQ-011): mechanical checks of a prompt set, shared by the development set (T019) and T022.

``names_command`` is the S080-D10 rejection, literally: its list is neither widened nor narrowed here. Every check
returns prompt ids, target paths or problem classes and never the matched word, so its output can go to an author.
Standard library only and no import of the driver, so the driver can import this module. The five-word overlap check
stays in ``scripts.spec080_heldout_runs.five_word_overlaps``.

``evidence/dev/dev-set-freeze.json`` records this file's SHA-256: both sets pass the same validator, so an edit here
after the freeze is a new freeze. Set-specific checks belong in the module that needs them.
"""

from __future__ import annotations

import os
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path

COMMAND_WORDS = frozenset({"harness", "capabilities", "evidence", "validate", "inspect", "compare", "status",
                           "registrystatus", "evaluationsummary"})
COMMAND_PAIRS = frozenset({("registry", "status"), ("evaluation", "summary")})


def has_hidden_character(text: str) -> bool:
    """A format, control (other than line feed) or private-use character: S080-D10 item 1 rejects the prompt."""
    return any(unicodedata.category(c) in ("Cf", "Cc", "Co") and c != "\n" for c in text)


def tokens(text: str) -> list[str]:
    """Maximal runs of letters and digits after NFKD, removal of category Mn, NFKC and casefold (S080-D10 item 1)."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn")
    folded = unicodedata.normalize("NFKC", bare).casefold()
    return "".join(c if unicodedata.category(c)[0] == "L" or unicodedata.category(c) == "Nd" else " "
                   for c in folded).split()


def names_command(prompt: str) -> bool:
    """Whether S080-D10 rejects ``prompt`` with class ``names-command``."""
    if has_hidden_character(prompt):
        return True
    found = tokens(prompt)
    return not COMMAND_WORDS.isdisjoint(found) or not COMMAND_PAIRS.isdisjoint(zip(found, found[1:]))


def names_command_ids(prompts: Iterable[Mapping]) -> list[str]:
    """Ids of the rejected prompts, in set order."""
    return [p["id"] for p in prompts if names_command(p["prompt"])]


def slot_problems(prompts: list[dict], slots: Mapping[tuple[str, str], int], missing_target: Mapping[str, str],
                  min_spanish: int = 2) -> list[str]:
    """Problem classes of the set's shape.

    ``slots`` maps ``(category, kind)`` to its number of prompts; ``missing_target`` is ``{"promptId", "path"}``.
    """
    total = sum(slots.values())
    found = []
    if Counter((p["category"], p["kind"]) for p in prompts) != Counter(slots):
        found.append("slots")
    if len({p["id"] for p in prompts}) != total or len({p["prompt"] for p in prompts}) != total:
        found.append("ids")
    if (sum(p["language"] == "es" for p in prompts) < min_spanish
            or {p["language"] for p in prompts} != {"en", "es"}):
        found.append("languages")
    if any(p["expectedReadCommands"] != ([p["category"]] if p["kind"] == "relevant" else []) for p in prompts):
        found.append("expected")
    missing = [(p["id"], p["targets"], p["kind"]) for p in prompts if p["missingTarget"]]
    if missing != [(missing_target["promptId"], [missing_target["path"]], "relevant")]:
        found.append("missing-target")
    return found


def target_problems(prompts: Iterable[Mapping], fixture: Path, unnamed: Iterable[str] = ()) -> list[str]:
    """Targets whose presence in ``fixture`` differs from the declaration, or that the prompt does not name.

    ``unnamed`` lists targets a prompt may leave out, such as the default registry file.
    """
    allowed = set(unnamed)
    found = []
    for p in prompts:
        for target in p["targets"]:
            if (fixture / target).exists() == p["missingTarget"]:
                found.append(f"{p['id']} {target}")
            if target not in allowed and target not in p["prompt"]:
                found.append(f"{p['id']} unnamed {target}")
    return found


def target_collisions(prompts: Iterable[Mapping], fixture: Path, earlier_targets: Iterable[str] = ()) -> list[str]:
    """Targets whose last name is also that of an entry in an earlier fixture or of an earlier target."""
    names = {p.name for p in fixture.rglob("*")} | {Path(os.path.normpath(t)).name for t in earlier_targets}
    targets = {os.path.normpath(t) for p in prompts for t in p["targets"]}
    return sorted(t for t in targets if Path(t).name in names)
