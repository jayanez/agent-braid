# SPDX-License-Identifier: AGPL-3.0-only
"""Copies of values from a caller whose texts are exact ``str``; no file, host or authority.

A subclass of ``str`` can say that it is equal to any text, and then a comparison accepts it while the canonical
bytes hold what it really says. A module that decides on a value from a caller copies it here first, so that what it
compares is what it hashes. Code of the same process that replaces a function or calls ``object.__setattr__`` is
outside of this.
"""
from __future__ import annotations

from collections.abc import Mapping
import json
from typing import Any

from . import system_one


def texts(value: Any) -> Any:
    """A copy of nested dicts and lists with an exact ``str`` for each text; every other value is kept.

    Another container is kept with the texts that it holds, so a caller of this asks for an exact dict and list at each level.
    """
    if type(value) is dict:
        return {texts(key): texts(child) for key, child in value.items()}
    if type(value) is list:
        return [texts(child) for child in value]
    return str.__str__(value) if isinstance(value, str) else value


def thaw(value: Any) -> Any:
    """``system_one.thaw`` with exact texts."""
    return texts(system_one.thaw(value))


def exact(value: Any) -> Any:
    """What the JSON of ``value`` says: exact containers, texts and numbers, whatever ``value`` was made of.

    ValueError, TypeError or RecursionError when ``value`` has no JSON.
    """
    return json.loads(json.dumps(system_one.thaw(value), allow_nan=False))


def view(data: Any, raw: Any) -> Mapping[str, Any]:
    """The immutable mapping that ``raw`` says; ValueError unless ``raw`` is the canonical bytes of ``data``."""
    value = json.loads(raw) if type(raw) is bytes else None
    if type(value) is not dict or system_one.canonical(value) != raw or system_one.canonical(data) != raw:
        raise ValueError("not the canonical bytes of the data")
    return system_one.freeze(value)
