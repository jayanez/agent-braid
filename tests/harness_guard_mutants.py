# SPDX-License-Identifier: AGPL-3.0-only
"""Guard mutants for the SPEC-082 validators (a test helper, not a test module).

A guard is a ``_require`` call, an ``if`` statement or expression, or a comprehension
filter. Each ``_require`` condition is forced true (the guard removed); each ``if`` test
and filter is replaced by ``False`` (the guarded branch removed) and, separately,
negated. A test suite proves a guard is needed when some case fails on every mutant of it.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys
import types


def _sites(tree: ast.AST) -> list[tuple[str, ast.AST, int]]:
    """(kind, node, filter index) in ``ast.walk`` order, which is stable for one source."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_require":
            found.append(("require", node, -1))
        elif isinstance(node, (ast.If, ast.IfExp)):
            found.append(("if", node, -1))
        elif isinstance(node, ast.comprehension):
            found.extend(("filter", node, index) for index in range(len(node.ifs)))
    return found


def _replace(kind: str, node: ast.AST, index: int, variant: str) -> None:
    def changed(test: ast.expr) -> ast.expr:
        new = ast.Constant(False) if variant == "remove" else ast.UnaryOp(ast.Not(), test)
        return ast.copy_location(new, test)

    if kind == "require":
        node.args[0] = ast.copy_location(ast.Constant(True), node.args[0])
    elif kind == "if":
        node.test = changed(node.test)
    else:
        node.ifs[index] = changed(node.ifs[index])


def mutants(original: types.ModuleType):
    """(label, site label, module) for every mutant of every guard in ``original``."""
    source = Path(original.__file__).read_text()
    count = len(_sites(ast.parse(source)))
    for ordinal in range(count):
        kind, node, _ = _sites(ast.parse(source))[ordinal]
        variants = ("remove",) if kind == "require" else ("remove", "negate")
        for variant in variants:
            tree = ast.parse(source)
            kind, node, index = _sites(tree)[ordinal]
            _replace(kind, node, index, variant)
            ast.fix_missing_locations(tree)
            name = original.__name__ + "_mutant"
            module = types.ModuleType(name)
            module.__file__, module.__package__ = original.__file__, original.__package__
            sys.modules[name] = module  # dataclasses look their module up by name
            try:
                exec(compile(tree, original.__file__, "exec"), module.__dict__)
            finally:
                del sys.modules[name]
            line = node.ifs[index].lineno if kind == "filter" else node.lineno
            site = f"{kind} #{ordinal} at line {line}"
            yield f"{variant} {site}", site, module


def survivors(original: types.ModuleType, noticed) -> tuple[list[str], int]:
    """(labels of the mutants for which ``noticed(module)`` is false, number of guard sites)."""
    sites, left = set(), []
    for label, site, module in mutants(original):
        sites.add(site)
        if not noticed(module):
            left.append(label)
    return left, len(sites)
