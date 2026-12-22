# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: ``ast-allowlist/v3``, the positive list that scores a Codex code-mode cell.

Codex 0.170 gives its current models one freeform ``exec`` tool whose input is JavaScript run in a V8 isolate as an
async module. Effects happen only through nested ``tools.<name>(...)`` calls, and most nested calls are invisible on
the ``--json`` stream. A lexical word list was shown to be unsound twice, so a cell now passes only if a real parser
(Acorn, vendored unmodified under ``scripts/vendor/acorn/``, run under node) gives an AST made only of nodes this module
allows, in shapes it allows. Anything else stops: unknown node ``node:other``, unexpected or missing field
``field:<Type>``. The soundness argument is an induction over the allowed nodes: a value comes only from a literal, a
plain object or array of values, the result of one of the fixed callees, a catch parameter, a local binding, an
operator, a read of a name in ``PROPS`` or of an integer index, or the result of a method of a closed set called on a
value whose static type allows it. None of those can be a function, and every callee is fixed syntactically, so no
cell reaches any nested tool except the three allowlisted ones.

``ast-allowlist/v3`` (owner decision 2026-12-19, option B) keeps every v1 and v2 check and adds a static type pass, so that
the tool-list reads real models write pass without opening a path to a function. Each expression has one type: ``A``
(``ALL_TOOLS`` or an array of its entries, the host's plain ``{name, description}`` objects), ``E`` (an entry or
undefined), ``S`` (an array of strings), ``Str``, ``Num``, ``Bool`` or ``D`` (opaque data: a tool result, a parsed JSON
value, an object or array literal, anything that merges types). A method name is only ever a callee and only from a closed
table per receiver type (``ARRAY_METHODS``, ``STRING_ARRAY_METHODS``, ``STRING_METHODS``, ``DATA_METHODS``, plus
``/re/.test``); every other argument is a string, a number or a boolean, never a function; a callback is a single arrow
function in the one callback slot of ``filter``, ``find``, ``some``, ``every``, ``findIndex``, ``map`` or ``sort``, with a
parameter or a ``{name, description}`` pattern, a body that is one expression or one ``return``, and no tool call inside.
A member read is a property of ``PROPS`` on data, ``name`` or ``description`` on an entry, ``length``, or an integer index.
``sort`` reorders in place, so it is allowed only on the fresh array a call returns, never on ``ALL_TOOLS`` or a variable.
A regular expression literal is only the receiver of ``.test``. ``console`` does not exist in the Codex 0.170 isolate
(checked offline), so ``console.log`` stays denied. Reduce, forEach, flatMap, at, concat, mutators, spread, ``new``,
classic loops, helper functions and computed access stay denied.

``ast-allowlist/v2`` added two closed templates, both seen in a real Codex cell of the fourth probe, and ``Promise.all`` or
``Promise.allSettled`` of one or more nested ``tools.<allowlisted callee>(...)`` calls; v3 keeps the latter and replaces the
former with the typed reads (``ALL_TOOLS.filter(...).map(p => p.name)`` is one of them).

Records carry only the codes below, never parser messages or cell text.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

RULE = "ast-allowlist/v3"
ACORN_VERSION = "8.19.2"
ACORN_SHA256 = "840268a5cb67a29a8a1e69db9fd1ed42bcb21f0ba9946c23e557c108247960dc"
ACORN_PATH = Path(__file__).resolve().parent / "vendor/acorn/acorn.js"
ECMA_VERSION = 2022
NODE_MIN_MAJOR = 18
MAX_SOURCE_BYTES = 64 << 10
MAX_NODES = 5000
MAX_DEPTH = 100
MAX_OUTPUT = 16 << 20
TIMEOUT_SECONDS = 20

# The three nested callees a cell may call: the shell command and the two read-only Agent Braid tools.
TOOL_CALLEES = {"exec_command": (1, 1), "mcp__agent_braid__plugin_status": (0, 1), "mcp__agent_braid__workspaces": (0, 1)}
# Result fields a cell may read. None of them is a function on any built-in prototype (tested under node).
PROPS = frozenset({"output", "exit_code", "stdout", "stderr", "content", "structuredContent", "isError", "text", "type",
                   "message", "name", "length", "status", "value", "reason"})
EXEC_ARG_KEYS = frozenset({"cmd", "yield_time_ms", "max_output_tokens"})  # every other exec_command argument stops the cell
# Object keys that name a built-in prototype member. Defence in depth: values are never functions in an allowed cell, and
# member reads are limited to PROPS, so these keys are not a path to a function on their own.
DENIED_KEYS = frozenset({"__proto__", "constructor", "toString", "valueOf", "toLocaleString", "toJSON", "then"})
RESERVED = frozenset({"tools", "text", "String", "JSON", "undefined", "ALL_TOOLS", "Promise", "Object", "Array"})
# Static types of the v3 pass (see the module docstring). ``D`` is the top type: every other type is a kind of data.
ARRAY, ENTRY, STRINGS, STR, NUM, BOOL, DATA = "A", "E", "S", "Str", "Num", "Bool", "D"
TOOL_FIELDS = frozenset({"name", "description"})  # ALL_TOOLS is the host's plain array of {name, description} objects (offline, B.5.6)
PROMISE_METHODS = frozenset({"all", "allSettled"})
INDEXED = {ARRAY: ENTRY, STRINGS: STR, DATA: DATA}  # the type of ``x[0]``
REGEX_FLAGS = frozenset("gimsu")
FRESH_CALLS = frozenset({"filter", "map", "slice", "split", "keys", "sort"})  # calls that return a new array: the only receivers of sort
_PRIMITIVES = frozenset({STR, NUM, BOOL})


def _plain(low: int, high: int, kinds: tuple[str, ...], result: str) -> tuple[int, int, tuple[frozenset[str], ...], str]:
    return low, high, tuple(frozenset({kind}) for kind in kinds), result


# Plain methods (no callback): arity, the exact type of each argument, the result type. Receiver type -> method name -> spec.
_STRING_SPECS = {
    **{name: _plain(0, 0, (), STR) for name in ("toLowerCase", "toUpperCase", "trim", "trimStart", "trimEnd")},
    "slice": _plain(0, 2, (NUM, NUM), STR), "substring": _plain(0, 2, (NUM, NUM), STR),
    "replace": _plain(2, 2, (STR, STR), STR), "replaceAll": _plain(2, 2, (STR, STR), STR),
    **{name: _plain(1, 1, (STR,), BOOL) for name in ("includes", "startsWith", "endsWith")},
    **{name: _plain(1, 1, (STR,), NUM) for name in ("indexOf", "lastIndexOf")},
    "split": _plain(1, 2, (STR, NUM), STRINGS), "localeCompare": _plain(1, 1, (STR,), NUM),  # localeCompare: sort comparator only
}
_STRINGS_SPECS = {"join": _plain(0, 1, (STR,), STR), "includes": _plain(1, 1, (STR,), BOOL), "indexOf": _plain(1, 1, (STR,), NUM),
                  "slice": _plain(0, 2, (NUM, NUM), STRINGS)}
_ARRAY_SPECS = {"slice": _plain(0, 2, (NUM, NUM), ARRAY)}
_DATA_SPECS = {
    name: (low, high, tuple(_PRIMITIVES for _ in kinds), BOOL if result == BOOL else NUM if result == NUM else DATA)
    for name, (low, high, kinds, result) in {**_STRING_SPECS, "join": _STRINGS_SPECS["join"]}.items() if name != "localeCompare"
}
PLAIN_METHODS = {ARRAY: _ARRAY_SPECS, STRINGS: _STRINGS_SPECS, STR: _STRING_SPECS, DATA: _DATA_SPECS}
CALLBACK_METHODS = {ARRAY: frozenset({"filter", "find", "some", "every", "findIndex", "map", "sort"}),
                    STRINGS: frozenset({"filter", "map", "some", "every", "sort"})}
ARRAY_METHODS = frozenset(_ARRAY_SPECS) | CALLBACK_METHODS[ARRAY]
STRING_ARRAY_METHODS = frozenset(_STRINGS_SPECS) | CALLBACK_METHODS[STRINGS]
STRING_METHODS = frozenset(_STRING_SPECS)
DATA_METHODS = frozenset(_DATA_SPECS)
METHOD_NAMES = ARRAY_METHODS | STRING_ARRAY_METHODS | STRING_METHODS | DATA_METHODS | {"test"}
BINDING = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
INDEX = re.compile(r"0|[1-9][0-9]{0,8}")
BINARY = frozenset({"+", "-", "*", "/", "%", "===", "!==", "==", "!=", "<", "<=", ">", ">="})
LOGICAL = frozenset({"&&", "||", "??"})
UNARY = frozenset({"!", "-", "+", "typeof"})
COMPARE = frozenset({"===", "!==", "==", "!=", "<", "<=", ">", ">="})

WRAPPER = r"""
const fs = require("fs");
const acorn = require(process.argv[1]);
const items = JSON.parse(fs.readFileSync(0, "utf8"));
const options = {ecmaVersion: 2022, sourceType: "module", allowHashBang: false, allowReturnOutsideFunction: false,
  allowImportExportEverywhere: false, allowAwaitOutsideFunction: false, allowSuperOutsideMethod: false,
  allowReserved: false, locations: false, ranges: false};
const replacer = (key, value) => (typeof value === "bigint" || value instanceof RegExp) ? null : value;
const out = items.map((source) => {
  try { return '{"ok":true,"ast":' + JSON.stringify(acorn.parse(source, options), replacer) + "}"; }
  catch (error) { return '{"ok":false}'; }
});
process.stdout.write('{"acorn":' + JSON.stringify(acorn.version) + ',"node":' + JSON.stringify(process.versions.node)
  + ',"out":[' + out.join(",") + "]}");
"""

_BASE = frozenset({"type", "start", "end"})
FIELDS: dict[str, frozenset[str]] = {name: frozenset(fields.split()) for name, fields in {
    "Program": "body sourceType", "ExpressionStatement": "expression", "VariableDeclaration": "declarations kind",
    "VariableDeclarator": "id init", "IfStatement": "test consequent alternate", "BlockStatement": "body",
    "EmptyStatement": "", "TryStatement": "block handler finalizer", "CatchClause": "param body",
    "ForOfStatement": "left right await body", "Identifier": "name", "Literal": "value raw",
    "TemplateLiteral": "quasis expressions", "TemplateElement": "value tail", "ArrayExpression": "elements",
    "ObjectExpression": "properties", "Property": "key value kind method shorthand computed",
    "MemberExpression": "object property computed optional", "ChainExpression": "expression",
    "CallExpression": "callee arguments optional", "AwaitExpression": "argument",
    "BinaryExpression": "operator left right", "LogicalExpression": "operator left right",
    "UnaryExpression": "operator prefix argument", "ConditionalExpression": "test consequent alternate",
    "AssignmentExpression": "operator left right",
    "ArrowFunctionExpression": "id expression generator async params body", "ObjectPattern": "properties",
    "ArrayPattern": "elements", "ReturnStatement": "argument"}.items()}

_CODES = ("too-large", "line-terminator", "escape", "non-bmp",  # lexical preconditions (no parser needed)
          "parser-hash", "parser-unavailable", "parser-version", "parser-error", "parse",  # the parser
          "depth", "node:other", "non-ascii", "tools-position", "identifier-raw",  # the AST rule
          "global", "tools-shape", "callee", "args", "exec-args", "member", "index", "key", "binding", "shadow", "kind", "declaration",
          "directive", "for-of", "literal", "operator", "optional", "template", "assign", "array", "property", "unary",
          "arrow", "predicate", "promise", "method", "type", "regex",
          "count-mismatch")  # the last is set by the driver when stdout wrappers and rollout cells disagree


class ParserRefusal(Exception):
    """The parser cannot be used (missing node, changed file, wrong version, failed self-test); ``code`` is stable."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class _Stop(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def cell_denial_codes() -> list[str]:
    return sorted(set(_CODES) | {f"field:{name}" for name in FIELDS})


# ----------------------------------------------------------------------------
# Lexical preconditions on the raw text
# ----------------------------------------------------------------------------
_LINE_TERMINATORS = re.compile("[\r  \u0085]")
_NON_ASCII = re.compile(r"[^\x00-\x7f]")
_TOOLS_WORD = re.compile(r"(?<![A-Za-z0-9_$])tools(?![A-Za-z0-9_$])")


def _astral_or_surrogate(src: str) -> bool:
    """A character above U+FFFF or a lone surrogate (UTF-16 offsets would no longer match Python indexes)."""
    return any(ord(c) > 0xFFFF or 0xD800 <= ord(c) <= 0xDFFF for c in src)


def _has_line_terminator(src: str) -> bool:
    """Only ``\\n`` may end a line: other terminators make the pragma strip and the parser disagree."""
    return _LINE_TERMINATORS.search(src) is not None


def _precheck(src: str) -> str | None:
    if len(src) > MAX_SOURCE_BYTES or len(src.encode("utf-8", "surrogatepass")) > MAX_SOURCE_BYTES:
        return "too-large"
    if _has_line_terminator(src):
        return "line-terminator"
    if "\\u" in src or "\\x" in src:
        return "escape"
    if _astral_or_surrogate(src):
        return "non-bmp"  # Acorn offsets count UTF-16 units; Python indexes code points
    return None


def _variants(src: str) -> list[str]:
    """The text as written and, when the first line is a comment (Codex strips a ``// @exec: {...}`` line), the rest."""
    first, newline, rest = src.partition("\n")
    return [src] + ([rest] if first.lstrip(" \t").startswith("/") else [])


# ----------------------------------------------------------------------------
# The AST allowlist
# ----------------------------------------------------------------------------
class _Checker:
    def __init__(self, src: str) -> None:
        self.src = src
        self.nodes = 0
        self.names: set[str] = set()  # every binding of the cell (no shadowing, so names are unique)
        self.declared: set[int] = set()  # python ids of the Identifier / ArrayPattern dicts declared by a prescan
        self.idents: list[tuple[int, int, str]] = []
        self.ranges: list[tuple[int, int]] = []  # string literals and template elements: non-ASCII may sit here
        self.tools_starts: set[int] = set()
        self.arrow_params: set[str] = set()  # parameters of the callback arrows (a cell binding may not share one)
        self.active: list[str] = []  # parameter names of the arrows being checked (a nested arrow may not reuse one)
        self.arrow_level = 0  # inside a callback body no nested tool call is allowed
        self.cmp_nodes: set[int] = set()  # python ids of the ``a.localeCompare(b)`` call bodies of sort comparators

    # -- node access -------------------------------------------------------
    def node(self, n: Any, kind: str | None, depth: int) -> dict:
        if not isinstance(n, dict) or n.get("type") not in FIELDS or (kind is not None and n["type"] != kind):
            raise _Stop("node:other")
        kind = n["type"]
        want = _BASE | FIELDS[kind]
        keys = set(n)
        if not (keys == want or (kind == "ExpressionStatement" and keys == want | {"directive"})
                or (kind == "Literal" and keys == want | {"regex"})):
            raise _Stop(f"field:{kind}")
        if any(isinstance(n[k], bool) or not isinstance(n[k], int) for k in ("start", "end")):
            raise _Stop(f"field:{kind}")
        if depth > MAX_DEPTH:
            raise _Stop("depth")
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise _Stop("too-large")
        return n

    def ident(self, n: Any, depth: int) -> str:
        n = self.node(n, "Identifier", depth)
        if not isinstance(n["name"], str):
            raise _Stop("field:Identifier")
        self.idents.append((n["start"], n["end"], n["name"]))
        return n["name"]

    @staticmethod
    def lookup(name: str, scopes: list[dict[str, str]]) -> str | None:
        for scope in reversed(scopes):
            if name in scope:
                return scope[name]
        return None

    @staticmethod
    def settype(name: str, scopes: list[dict[str, str]], kind: str) -> None:
        for scope in reversed(scopes):
            if name in scope:
                scope[name] = kind
                return

    def declare(self, n: Any, scope: dict[str, str], depth: int) -> str:
        name = self.ident(n, depth)
        if BINDING.fullmatch(name) is None or name in RESERVED:
            raise _Stop("binding")
        if name in self.names:
            raise _Stop("shadow")
        self.names.add(name)
        scope[name] = DATA
        self.declared.add(id(n))
        return name

    def declare_target(self, n: Any, scope: dict[str, str], depth: int) -> None:
        """A declarator's target: an Identifier or an ArrayPattern of plain Identifiers (bound as data)."""
        if isinstance(n, dict) and n.get("type") == "Identifier":
            self.declare(n, scope, depth)
        elif isinstance(n, dict) and n.get("type") == "ArrayPattern":
            n = self.node(n, "ArrayPattern", depth)
            if not isinstance(n["elements"], list) or not n["elements"]:
                raise _Stop("declaration")
            for element in n["elements"]:
                if not (isinstance(element, dict) and element.get("type") == "Identifier"):
                    raise _Stop("declaration")  # a hole, a default, a rest or a nested pattern
                self.declare(element, scope, depth + 1)
            self.declared.add(id(n))
        else:
            raise _Stop("declaration")

    def object_pattern(self, n: Any, depth: int) -> list[str]:
        """``{name, description}`` (any non-empty subset, shorthand only): the bound names. No computed key, default, rest."""
        if not (isinstance(n, dict) and n.get("type") == "ObjectPattern"):
            raise _Stop("arrow")
        n = self.node(n, "ObjectPattern", depth)
        if not isinstance(n["properties"], list) or not n["properties"]:
            raise _Stop("arrow")
        names: list[str] = []
        for p in n["properties"]:
            if not (isinstance(p, dict) and p.get("type") == "Property"):
                raise _Stop("arrow")
            p = self.node(p, "Property", depth + 1)
            if p["kind"] != "init" or p["method"] is not False or p["computed"] is not False or p["shorthand"] is not True:
                raise _Stop("arrow")
            key, value = p["key"], p["value"]
            if not (isinstance(key, dict) and key.get("type") == "Identifier" and isinstance(value, dict)
                    and value.get("type") == "Identifier"):
                raise _Stop("arrow")
            name = self.ident(key, depth + 2)
            if name not in TOOL_FIELDS or self.ident(value, depth + 2) != name:
                raise _Stop("arrow")
            if name in names:
                raise _Stop("shadow")
            names.append(name)
        return names

    # -- statements --------------------------------------------------------
    def program(self, ast: Any) -> None:
        n = self.node(ast, "Program", 1)
        if n["sourceType"] != "module":
            raise _Stop("field:Program")
        self.body(n["body"], 2, [])

    def body(self, statements: Any, depth: int, scopes: list[dict[str, str]], scope: dict[str, str] | None = None) -> None:
        if not isinstance(statements, list):
            raise _Stop("field:BlockStatement")
        scope = {} if scope is None else scope
        for s in statements:  # block-level declarations are visible in the whole block, as in JavaScript
            if isinstance(s, dict) and s.get("type") == "VariableDeclaration" and isinstance(s.get("declarations"), list):
                for d in s["declarations"]:
                    if isinstance(d, dict) and "id" in d:
                        self.declare_target(d["id"], scope, depth + 1)
        for s in statements:
            self.stmt(s, depth, scopes + [scope])

    def stmt(self, n: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        if not isinstance(n, dict):
            raise _Stop("node:other")
        kind = n.get("type")
        if kind == "VariableDeclaration":
            n = self.node(n, kind, depth)
            if n["kind"] not in ("const", "let"):
                raise _Stop("kind")
            if not isinstance(n["declarations"], list) or not n["declarations"]:
                raise _Stop("declaration")
            for d in n["declarations"]:
                d = self.node(d, "VariableDeclarator", depth + 1)
                if not isinstance(d["id"], dict) or id(d["id"]) not in self.declared:
                    raise _Stop("declaration")
                if d["init"] is None:
                    if n["kind"] != "let" or d["id"].get("type") != "Identifier":
                        raise _Stop("declaration")
                else:
                    value = self.expr(d["init"], depth + 2, scopes)
                    if n["kind"] == "const" and d["id"].get("type") == "Identifier":
                        self.settype(d["id"]["name"], scopes, value)  # a const keeps its initializer's type; a let is data
        elif kind == "ExpressionStatement":
            n = self.node(n, kind, depth)
            e = n["expression"]
            if "directive" in n and not (isinstance(e, dict) and e.get("type") == "Literal" and isinstance(e.get("value"), str)):
                raise _Stop("directive")
            if isinstance(e, dict) and e.get("type") == "AssignmentExpression":
                self.assignment(e, depth + 1, scopes)
            else:
                self.expr(e, depth + 1, scopes)
        elif kind == "IfStatement":
            n = self.node(n, kind, depth)
            self.expr(n["test"], depth + 1, scopes)
            self.stmt(n["consequent"], depth + 1, scopes)
            if n["alternate"] is not None:
                self.stmt(n["alternate"], depth + 1, scopes)
        elif kind == "BlockStatement":
            n = self.node(n, kind, depth)
            self.body(n["body"], depth + 1, scopes)
        elif kind == "EmptyStatement":
            self.node(n, kind, depth)
        elif kind == "TryStatement":
            n = self.node(n, kind, depth)
            self.stmt(self.expect(n["block"], "BlockStatement"), depth + 1, scopes)
            if n["handler"] is not None:
                handler = self.node(n["handler"], "CatchClause", depth + 1)
                scope: dict[str, str] = {}
                if handler["param"] is not None:
                    self.declare(handler["param"], scope, depth + 2)
                body = self.node(self.expect(handler["body"], "BlockStatement"), "BlockStatement", depth + 2)
                self.body(body["body"], depth + 3, scopes + [scope])
            if n["finalizer"] is not None:
                self.stmt(self.expect(n["finalizer"], "BlockStatement"), depth + 1, scopes)
        elif kind == "ForOfStatement":
            self.for_of(n, depth, scopes)
        else:
            raise _Stop("node:other")

    def for_of(self, n: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        n = self.node(n, "ForOfStatement", depth)
        if n["await"] is not False:
            raise _Stop("for-of")
        left = self.node(n["left"], "VariableDeclaration", depth + 1)
        if left["kind"] not in ("const", "let") or not isinstance(left["declarations"], list) or len(left["declarations"]) != 1:
            raise _Stop("for-of")
        decl = self.node(left["declarations"][0], "VariableDeclarator", depth + 2)
        if decl["init"] is not None:
            raise _Stop("for-of")
        target = decl["id"]
        scope: dict[str, str] = {}
        if isinstance(target, dict) and target.get("type") == "ObjectPattern":
            names = self.object_pattern(target, depth + 3)
            for name in names:
                if BINDING.fullmatch(name) is None or name in RESERVED or name in self.names:
                    raise _Stop("shadow")
                self.names.add(name)
                scope[name] = DATA
            pattern = names
        else:
            pattern = None
            self.declare(target, scope, depth + 3)
        inner = scopes + [scope]  # the iterable sees the loop variable in its temporal dead zone: never a global
        source = self.expr(n["right"], depth + 1, inner)
        element = {ARRAY: ENTRY, STRINGS: STR}.get(source, DATA) if left["kind"] == "const" else DATA
        if pattern is None:
            scope[target["name"]] = element
        else:
            for name in pattern:
                scope[name] = STR if element == ENTRY else DATA
        self.stmt(n["body"], depth + 1, inner)

    @staticmethod
    def expect(n: Any, kind: str) -> Any:
        if not isinstance(n, dict) or n.get("type") != kind:
            raise _Stop("node:other")
        return n

    # -- expressions: every one returns its static type ------------------------
    def operand(self, n: Any, depth: int, scopes: list[dict[str, str]], chain: bool = False) -> str:
        """An expression used as the object of a member read or call: a bare ``undefined`` is not one."""
        if isinstance(n, dict) and n.get("type") == "Identifier":
            name = self.ident(n, depth)
            kind = self.lookup(name, scopes)
            if kind is not None:
                return kind
            if name == "ALL_TOOLS":
                return ARRAY
            raise _Stop("tools-shape" if name == "tools" else "global")
        return self.expr(n, depth, scopes, chain)

    def expr(self, n: Any, depth: int, scopes: list[dict[str, str]], chain: bool = False) -> str:
        if not isinstance(n, dict):
            raise _Stop("node:other")
        kind = n.get("type")
        if kind == "Identifier":
            if n.get("name") == "undefined" and self.lookup("undefined", scopes) is None:
                self.ident(n, depth)
                return DATA
            return self.operand(n, depth, scopes)
        if kind == "Literal":
            value = self.literal(n, depth)
            if isinstance(value, bool):
                return BOOL
            if isinstance(value, (int, float)):
                return NUM
            return STR if isinstance(value, str) else DATA
        if kind == "TemplateLiteral":
            n = self.node(n, kind, depth)
            quasis, expressions = n["quasis"], n["expressions"]
            if not isinstance(quasis, list) or not isinstance(expressions, list) or len(quasis) != len(expressions) + 1:
                raise _Stop("template")
            for q in quasis:
                q = self.node(q, "TemplateElement", depth + 1)
                value = q["value"]
                if not isinstance(value, dict) or not isinstance(value.get("cooked"), str):
                    raise _Stop("template")
                self.ranges.append((q["start"], q["end"]))
            for e in expressions:
                self.expr(e, depth + 1, scopes)
            return STR
        if kind == "ArrayExpression":
            n = self.node(n, kind, depth)
            if not isinstance(n["elements"], list):
                raise _Stop("array")
            for e in n["elements"]:
                if e is None:
                    raise _Stop("array")
                self.expr(e, depth + 1, scopes)
            return DATA
        if kind == "ObjectExpression":
            n = self.node(n, kind, depth)
            if not isinstance(n["properties"], list):
                raise _Stop("property")
            for p in n["properties"]:
                self.property(p, depth + 1, scopes)
            return DATA
        if kind == "MemberExpression":
            return self.member(n, depth, scopes, chain)
        if kind == "ChainExpression":
            n = self.node(n, kind, depth)
            inner = n["expression"]
            if not isinstance(inner, dict) or inner.get("type") not in ("MemberExpression", "CallExpression"):
                raise _Stop("optional")
            return self.expr(inner, depth + 1, scopes, chain=True)
        if kind == "CallExpression":
            return self.call(n, depth, scopes, chain)
        if kind == "AwaitExpression":
            n = self.node(n, kind, depth)
            return self.expr(n["argument"], depth + 1, scopes)
        if kind in ("BinaryExpression", "LogicalExpression"):
            n = self.node(n, kind, depth)
            if n["operator"] not in (BINARY if kind == "BinaryExpression" else LOGICAL):
                raise _Stop("operator")
            left = self.expr(n["left"], depth + 1, scopes)
            right = self.expr(n["right"], depth + 1, scopes)
            op = n["operator"]
            if kind == "LogicalExpression":
                return left if left == right else DATA
            if op in COMPARE:
                return BOOL
            if op == "+":
                return STR if STR in (left, right) else NUM if left == right == NUM else DATA
            return NUM
        if kind == "UnaryExpression":
            n = self.node(n, kind, depth)
            if n["operator"] not in UNARY or n["prefix"] is not True:
                raise _Stop("unary")
            self.expr(n["argument"], depth + 1, scopes)
            return {"!": BOOL, "typeof": STR}.get(n["operator"], NUM)
        if kind == "ConditionalExpression":
            n = self.node(n, kind, depth)
            self.expr(n["test"], depth + 1, scopes)
            yes = self.expr(n["consequent"], depth + 1, scopes)
            no = self.expr(n["alternate"], depth + 1, scopes)
            return yes if yes == no else DATA
        if kind == "AssignmentExpression":
            raise _Stop("assign")  # an assignment is allowed only as a whole expression statement
        raise _Stop("node:other")

    def literal(self, n: Any, depth: int) -> Any:
        n = self.node(n, "Literal", depth)
        value, raw = n["value"], n["raw"]
        if "regex" in n or not isinstance(raw, str):
            raise _Stop("literal")  # a regular expression is allowed only as the object of ``.test(...)``
        if isinstance(value, str):
            self.ranges.append((n["start"], n["end"]))
        elif isinstance(value, bool):
            if raw not in ("true", "false"):
                raise _Stop("literal")
        elif value is None:
            if raw != "null":  # a number too large for JSON, a regular expression or a bigint serialises as null
                raise _Stop("literal")
        elif not isinstance(value, (int, float)):
            raise _Stop("literal")
        return value

    def regex(self, n: Any, depth: int) -> None:
        """A regular expression literal: pattern text as written in the source, flags a subset of ``gimsu``, no duplicates."""
        n = self.node(n, "Literal", depth)
        info = n.get("regex")
        if not (isinstance(info, dict) and set(info) == {"pattern", "flags"} and isinstance(info["pattern"], str)
                and isinstance(info["flags"], str)) or n["value"] is not None or not isinstance(n["raw"], str):
            raise _Stop("literal")
        if n["raw"] != "/" + info["pattern"] + "/" + info["flags"]:
            raise _Stop("literal")
        if len(set(info["flags"])) != len(info["flags"]) or not set(info["flags"]) <= REGEX_FLAGS:
            raise _Stop("regex")

    def property(self, n: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        n = self.node(n, "Property", depth)
        if n["kind"] != "init" or n["method"] is not False or n["computed"] is not False:
            raise _Stop("property")
        key = n["key"]
        if isinstance(key, dict) and key.get("type") == "Identifier":
            name = self.ident(key, depth + 1)
        elif isinstance(key, dict) and key.get("type") == "Literal":
            name = self.literal(key, depth + 1)
            if not isinstance(name, str):
                raise _Stop("key")
        else:
            raise _Stop("key")
        if name in DENIED_KEYS:
            raise _Stop("key")
        self.expr(n["value"], depth + 1, scopes)

    def member(self, n: Any, depth: int, scopes: list[dict[str, str]], chain: bool = False) -> str:
        n = self.node(n, "MemberExpression", depth)
        if not isinstance(n["optional"], bool) or not isinstance(n["computed"], bool):
            raise _Stop("member")
        receiver = self.operand(n["object"], depth + 1, scopes, chain)
        if n["optional"] and not (chain and receiver in (DATA, ENTRY)):
            raise _Stop("optional")
        prop = n["property"]
        if n["computed"]:
            value = self.literal(prop, depth + 1)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or INDEX.fullmatch(prop["raw"]) is None:
                raise _Stop("index")
            if receiver not in INDEXED:
                raise _Stop("index")
            return INDEXED[receiver]
        name = self.ident(prop, depth + 1)
        if receiver == ENTRY and name in TOOL_FIELDS:
            return STR
        if receiver in (ARRAY, STRINGS, STR) and name == "length":
            return NUM
        if receiver == DATA and name in PROPS:
            return NUM if name == "length" else DATA
        raise _Stop("member")

    # -- calls -----------------------------------------------------------------
    def call(self, n: Any, depth: int, scopes: list[dict[str, str]], chain: bool = False) -> str:
        n = self.node(n, "CallExpression", depth)
        if n["optional"] is not False:
            raise _Stop("optional")
        args, callee = n["arguments"], n["callee"]
        if not isinstance(args, list) or not isinstance(callee, dict):
            raise _Stop("callee")
        if callee.get("type") == "Identifier":
            name = self.ident(callee, depth + 1)
            if name not in ("text", "String") or self.lookup(name, scopes) is not None:
                raise _Stop("callee")
            if len(args) != 1:
                raise _Stop("args")
            self.expr(args[0], depth + 1, scopes)
            return STR if name == "String" else DATA
        if callee.get("type") != "MemberExpression":
            raise _Stop("callee")
        callee = self.node(callee, "MemberExpression", depth + 1)
        obj, prop = callee["object"], callee["property"]
        if callee["computed"] is not False or not isinstance(callee["optional"], bool) or not (
                isinstance(prop, dict) and prop.get("type") == "Identifier"):
            raise _Stop("callee")
        if isinstance(obj, dict) and obj.get("type") == "Literal" and "regex" in obj:
            return self.regex_test(n, callee, depth, scopes)
        if (isinstance(obj, dict) and obj.get("type") == "Identifier" and self.lookup(obj.get("name"), scopes) is None
                and obj.get("name") != "ALL_TOOLS"):
            return self.global_call(n, callee, depth, scopes)
        receiver = self.operand(obj, depth + 2, scopes, chain)
        method = self.ident(prop, depth + 2)
        if callee["optional"] and not (chain and receiver == DATA):
            raise _Stop("optional")
        return self.method_call(n, receiver, method, depth, scopes)

    def global_call(self, n: dict, callee: dict, depth: int, scopes: list[dict[str, str]]) -> str:
        """A call on a global name: only the fixed callees (tools.*, JSON.*, Promise.all*, Object.keys, Array.isArray)."""
        args, obj, prop = n["arguments"], callee["object"], callee["property"]
        if callee["optional"] is not False:
            raise _Stop("callee")
        owner = self.ident(obj, depth + 2)
        method = self.ident(prop, depth + 2)
        if owner == "tools" and method in TOOL_CALLEES:
            if self.arrow_level:
                raise _Stop("callee")  # a callback body never starts a tool call
            low, high = TOOL_CALLEES[method]
            if not low <= len(args) <= high:
                raise _Stop("args")
            self.tools_starts.add(obj["start"])
            if args:
                if method == "exec_command":
                    self.exec_args(args[0], depth + 1, scopes)
                elif not (isinstance(args[0], dict) and args[0].get("type") == "ObjectExpression"):
                    raise _Stop("args")
                self.expr(args[0], depth + 1, scopes)
            return DATA
        if owner == "JSON" and method == "stringify":
            if not 1 <= len(args) <= 3:
                raise _Stop("args")
            if len(args) >= 2 and not (isinstance(args[1], dict) and args[1].get("type") == "Literal"
                                       and self.literal(args[1], depth + 1) is None):
                raise _Stop("args")
            if len(args) == 3:
                third = self.literal(args[2], depth + 1) if isinstance(args[2], dict) and args[2].get("type") == "Literal" else None
                if isinstance(third, bool) or not isinstance(third, (int, float)):
                    raise _Stop("args")
            self.expr(args[0], depth + 1, scopes)
            return STR
        if owner == "JSON" and method == "parse":
            if len(args) != 1:
                raise _Stop("args")  # no reviver: it would be a function
            self.expr(args[0], depth + 1, scopes)
            return DATA
        if owner == "Object" and method == "keys":
            if len(args) != 1:
                raise _Stop("args")
            self.expr(args[0], depth + 1, scopes)
            return STRINGS
        if owner == "Array" and method == "isArray":
            if len(args) != 1:
                raise _Stop("args")
            self.expr(args[0], depth + 1, scopes)
            return BOOL
        if owner == "Promise" and method in PROMISE_METHODS:
            if self.arrow_level:
                raise _Stop("callee")
            self.promise_all(n, depth, scopes)
            return DATA
        if owner == "Promise":
            raise _Stop("promise")
        raise _Stop("callee")

    def regex_test(self, n: dict, callee: dict, depth: int, scopes: list[dict[str, str]]) -> str:
        """``/re/flags.test(string)``: a boolean. The literal is never a value of its own."""
        if callee["optional"] is not False:
            raise _Stop("optional")
        self.regex(callee["object"], depth + 2)
        if self.ident(callee["property"], depth + 2) != "test":
            raise _Stop("method")
        if len(n["arguments"]) != 1:
            raise _Stop("args")
        if self.expr(n["arguments"][0], depth + 1, scopes) != STR:
            raise _Stop("args")
        return BOOL

    def method_call(self, n: dict, receiver: str, method: str, depth: int, scopes: list[dict[str, str]]) -> str:
        args = n["arguments"]
        if receiver in (ARRAY, STRINGS) and method in CALLBACK_METHODS[receiver]:
            return self.callback_call(n, receiver, method, depth, scopes)
        spec = PLAIN_METHODS.get(receiver, {}).get(method)
        if spec is None:
            raise _Stop("method")
        low, high, kinds, result = spec
        if method == "localeCompare" and id(n) not in self.cmp_nodes:
            raise _Stop("method")  # only as the whole body of a sort comparator
        if not low <= len(args) <= high:
            raise _Stop("args")
        for a, allowed in zip(args, kinds):
            if self.expr(a, depth + 1, scopes) not in allowed:
                raise _Stop("args")
        return result

    @staticmethod
    def fresh(obj: Any) -> bool:
        """A call that returns a new array (never an identifier, a member read or a constant): the only thing ``sort`` may reorder."""
        if not (isinstance(obj, dict) and obj.get("type") == "CallExpression"):
            return False
        callee = obj.get("callee")
        prop = callee.get("property") if isinstance(callee, dict) and callee.get("type") == "MemberExpression" else None
        return (isinstance(prop, dict) and prop.get("type") == "Identifier" and prop.get("name") in FRESH_CALLS
                and callee.get("computed") is False)

    def callback_call(self, n: dict, receiver: str, method: str, depth: int, scopes: list[dict[str, str]]) -> str:
        args = n["arguments"]
        element = ENTRY if receiver == ARRAY else STR
        if method == "sort":
            if not self.fresh(n["callee"]["object"]):
                raise _Stop("method")  # sort reorders in place: never ALL_TOOLS, a local or a member
            if len(args) > 1:
                raise _Stop("args")
            if args:
                body, _, _ = self.arrow(args[0], depth + 1, scopes, element, "cmp")
                if body != NUM:
                    raise _Stop("type")
            return receiver
        if len(args) != 1:
            raise _Stop("args")
        body, expression, param = self.arrow(args[0], depth + 1, scopes, element, "callback")
        if method == "filter":
            return receiver
        if method == "find":
            return ENTRY
        if method in ("some", "every"):
            return BOOL
        if method == "findIndex":
            return NUM
        # map: strings, or the parameter itself, keep their type; anything else is data
        if body == STR:
            return STRINGS
        if param is not None and isinstance(expression, dict) and expression.get("type") == "Identifier" and expression.get("name") == param:
            return receiver
        return DATA

    def arrow(self, a: Any, depth: int, scopes: list[dict[str, str]], element: str, mode: str) -> tuple[str, Any, str | None]:
        """A callback arrow: ``(p) => expr``, ``({name, description}) => expr`` or a block of exactly one ``return expr``
        (a sort comparator has two identifiers and ``x.localeCompare(y)`` as its body). Returns the body type, the body
        expression and the sole identifier parameter. The parameters are typed by the element type of the receiver."""
        if not (isinstance(a, dict) and a.get("type") == "ArrowFunctionExpression"):
            raise _Stop("arrow")
        a = self.node(a, "ArrowFunctionExpression", depth)
        params = a["params"]
        if (a["id"] is not None or a["generator"] is not False or a["async"] is not False or not isinstance(params, list)
                or not isinstance(a["expression"], bool)):
            raise _Stop("arrow")
        scope: dict[str, str] = {}
        sole: str | None = None
        if mode == "cmp":
            if len(params) != 2 or not all(isinstance(p, dict) and p.get("type") == "Identifier" for p in params):
                raise _Stop("arrow")
            for p in params:
                self.arrow_name(self.ident(p, depth + 1), scope, element)
        else:
            if len(params) > 1 or not all(isinstance(p, dict) for p in params):
                raise _Stop("arrow")
            if params and params[0].get("type") == "Identifier":
                sole = self.ident(params[0], depth + 1)
                self.arrow_name(sole, scope, element)
            elif params:
                for name in self.object_pattern(params[0], depth + 1):
                    self.arrow_name(name, scope, STR if element == ENTRY else DATA)
        body = a["body"]
        if a["expression"] is False:
            block = self.node(self.expect(body, "BlockStatement") if isinstance(body, dict) else None, "BlockStatement", depth + 1)
            if not isinstance(block["body"], list) or len(block["body"]) != 1:
                raise _Stop("arrow")
            ret = self.node(block["body"][0], "ReturnStatement", depth + 2)
            if ret["argument"] is None:
                raise _Stop("arrow")
            body = ret["argument"]
        elif isinstance(body, dict) and body.get("type") == "BlockStatement":
            raise _Stop("arrow")
        if mode == "cmp":
            callee = body.get("callee") if isinstance(body, dict) and body.get("type") == "CallExpression" else None
            prop = callee.get("property") if isinstance(callee, dict) and callee.get("type") == "MemberExpression" else None
            if not (isinstance(prop, dict) and prop.get("name") == "localeCompare"):
                raise _Stop("type")
            self.cmp_nodes.add(id(body))
        self.arrow_level += 1
        try:
            kind = self.expr(body, depth + 1, scopes + [scope])
        finally:
            self.arrow_level -= 1
            for name in scope:
                self.active.remove(name)
        return kind, body, sole

    def arrow_name(self, name: str, scope: dict[str, str], kind: str) -> None:
        if BINDING.fullmatch(name) is None or name in RESERVED:
            raise _Stop("binding")
        if name in scope or name in self.active:
            raise _Stop("shadow")  # two parameters or a nested arrow with the same name
        self.arrow_params.add(name)
        self.active.append(name)
        scope[name] = kind

    def promise_all(self, n: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        """``Promise.all([c1, c2, ...])`` or ``Promise.allSettled``: every element is a nested ``tools.<callee>(...)`` call."""
        callee, args = n["callee"], n["arguments"]
        if not isinstance(args, list) or len(args) != 1 or not (isinstance(args[0], dict) and args[0].get("type") == "ArrayExpression"):
            raise _Stop("promise")
        array = self.node(args[0], "ArrayExpression", depth + 1)
        elements = array["elements"]
        if not isinstance(elements, list) or not elements:
            raise _Stop("promise")
        for element in elements:
            if not self.is_tool_call(element):
                raise _Stop("promise")
            self.call(element, depth + 2, scopes)

    @staticmethod
    def is_tool_call(e: Any) -> bool:
        """A call whose callee is ``tools.<name>`` for a name in TOOL_CALLEES (the call itself is checked by ``call``)."""
        callee = e.get("callee") if isinstance(e, dict) and e.get("type") == "CallExpression" else None
        if not (isinstance(callee, dict) and callee.get("type") == "MemberExpression"):
            return False
        obj, prop = callee.get("object"), callee.get("property")
        return (callee.get("computed") is False and isinstance(obj, dict) and obj.get("type") == "Identifier"
                and obj.get("name") == "tools" and isinstance(prop, dict) and prop.get("type") == "Identifier"
                and prop.get("name") in TOOL_CALLEES)

    def exec_args(self, arg: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        """``tools.exec_command`` takes an object of ``cmd`` and, optionally, two plain numbers: nothing that changes the
        working directory, the sandbox, the shell or the TTY of the command (workdir, sandbox_permissions, ...)."""
        if not (isinstance(arg, dict) and arg.get("type") == "ObjectExpression"):
            raise _Stop("exec-args")
        if not isinstance(arg.get("properties"), list):
            raise _Stop("exec-args")
        seen: set[str] = set()
        for p in arg["properties"]:
            if not (isinstance(p, dict) and p.get("type") == "Property"):
                raise _Stop("exec-args")
            if p.get("kind") != "init" or p.get("method") is not False or p.get("computed") is not False:
                raise _Stop("exec-args")
            key, value = p.get("key"), p.get("value")
            if isinstance(key, dict) and key.get("type") == "Identifier" and isinstance(key.get("name"), str):
                name = key["name"]
            elif isinstance(key, dict) and key.get("type") == "Literal" and isinstance(key.get("value"), str):
                name = key["value"]
            else:
                raise _Stop("exec-args")
            if name in seen or name not in EXEC_ARG_KEYS:
                raise _Stop("exec-args")
            seen.add(name)
            kind = value.get("type") if isinstance(value, dict) else None
            if name == "cmd":
                ok = kind == "TemplateLiteral" or (kind == "Literal" and isinstance(value.get("value"), str)) or (
                    kind == "Identifier" and isinstance(value.get("name"), str) and self.lookup(value["name"], scopes) is not None)
            else:
                number = value.get("value") if kind == "Literal" else None
                ok = isinstance(number, (int, float)) and not isinstance(number, bool) and math.isfinite(number)
            if not ok:
                raise _Stop("exec-args")
        if "cmd" not in seen:
            raise _Stop("exec-args")

    def assignment(self, n: Any, depth: int, scopes: list[dict[str, str]]) -> None:
        n = self.node(n, "AssignmentExpression", depth)
        if n["operator"] not in ("=", "+="):
            raise _Stop("assign")
        left = n["left"]
        if not (isinstance(left, dict) and left.get("type") == "Identifier") or self.lookup(self.ident(left, depth + 1), scopes) is None:
            raise _Stop("assign")
        self.expr(n["right"], depth + 1, scopes)

    # -- checks that need the whole tree -----------------------------------
    def finish(self) -> None:
        if self.arrow_params & self.names:  # a callback parameter never shares a name with a binding of the cell
            raise _Stop("shadow")
        for start, end, name in self.idents:
            if self.src[start:end] != name:
                raise _Stop("identifier-raw")
        ranges = sorted(self.ranges)
        starts = [r[0] for r in ranges]
        for match in _NON_ASCII.finditer(self.src):
            at = bisect.bisect_right(starts, match.start()) - 1
            if at < 0 or not ranges[at][0] <= match.start() < ranges[at][1]:
                raise _Stop("non-ascii")
        for match in _TOOLS_WORD.finditer(self.src):
            if match.start() not in self.tools_starts:
                raise _Stop("tools-position")


def check_ast(src: str, ast: Any) -> str | None:
    """Reason code if ``ast`` (Acorn's tree of ``src``) is outside the allowlist; None if it passes."""
    checker = _Checker(src)
    try:
        checker.program(ast)
        checker.finish()
    except _Stop as stop:
        return stop.code
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, RecursionError):
        return "node:other"  # a tree that does not have the Acorn shape the checks assume
    return None


# ----------------------------------------------------------------------------
# The parser process
# ----------------------------------------------------------------------------
def _invoke(items: list[str], acorn_path: Path, node: str) -> dict:
    """One node process for all ``items``; the parsed JSON reply. Raises ParserRefusal("parser-error") on any failure."""
    try:
        with tempfile.TemporaryDirectory(prefix="spec080-js-") as tmp:
            done = subprocess.run([node, "--max-old-space-size=128", "--disallow-code-generation-from-strings", "-e", WRAPPER,
                                   str(acorn_path)], input=json.dumps(items, ensure_ascii=True),
                                  env={"PATH": os.path.dirname(node), "HOME": tmp}, cwd=tmp, timeout=TIMEOUT_SECONDS,
                                  capture_output=True, text=True)
        if done.returncode != 0 or len(done.stdout) > MAX_OUTPUT:
            raise ParserRefusal("parser-error")
        payload = json.loads(done.stdout)
    except ParserRefusal:
        raise
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        raise ParserRefusal("parser-error") from None
    if not isinstance(payload, dict):
        raise ParserRefusal("parser-error")
    return payload


def _prepare(acorn_path: Path, node: str | None) -> str:
    """The node to use, after the node and parser-file checks; raises ParserRefusal."""
    node = node or shutil.which("node")
    if not node:
        raise ParserRefusal("parser-unavailable", "node is not on PATH")
    try:
        digest = hashlib.sha256(Path(acorn_path).read_bytes()).hexdigest()
    except OSError:
        raise ParserRefusal("parser-hash", "the parser file cannot be read") from None
    if digest != ACORN_SHA256:
        raise ParserRefusal("parser-hash", "the parser file is not the pinned one")
    return node


def _validated(payload: dict, count: int) -> list:
    if payload.get("acorn") != ACORN_VERSION:
        raise ParserRefusal("parser-version")
    match = re.match(r"(\d+)\.", str(payload.get("node", "")))
    if match is None or int(match.group(1)) < NODE_MIN_MAJOR:
        raise ParserRefusal("parser-unavailable", f"node major below {NODE_MIN_MAJOR}")
    out = payload.get("out")
    if not isinstance(out, list) or len(out) != count:
        raise ParserRefusal("parser-error")
    return out


def cell_denials(cells: list[str], *, acorn_path: Path = ACORN_PATH, node: str | None = None) -> list[str | None]:
    """One entry per cell: None if it passes, else the reason code. One node process for the whole list."""
    results: list[str | None] = [None] * len(cells)
    pending: list[tuple[int, list[str]]] = []
    for index, src in enumerate(cells):
        code = _precheck(src)
        if code is not None:
            results[index] = code
        else:
            pending.append((index, _variants(src)))
    if not pending:
        return results
    items = [text for _, texts in pending for text in texts]
    try:
        out = _validated(_invoke(items, acorn_path, _prepare(acorn_path, node)), len(items))
    except ParserRefusal as refusal:
        for index, _ in pending:
            results[index] = refusal.code
        return results
    cursor = 0
    for index, texts in pending:
        for text in texts:
            entry = out[cursor]
            cursor += 1
            if results[index] is not None:
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("ok"), bool):
                results[index] = "parser-error"
            elif not entry["ok"]:
                results[index] = "parse"
            else:
                results[index] = check_ast(text, entry.get("ast"))
    return results


def cell_denial(src: str, **kwargs: Any) -> str | None:
    return cell_denials([src], **kwargs)[0]


SELFTEST_BENIGN = "const r = await tools.exec_command({cmd: 'true'});\ntext(r.output);"
SELFTEST_BYPASS = '''const {["constr"+"uctor"]: F} = (() => 0);
const g = F("return glob"+"alThis")();
const {["to"+"ols"]: t} = g;
const {["write_"+"stdin"]: w} = t;
w({session_id: 1, chars: "x"});'''
# The two bypass families of the first reviews that a lexical rule passed: a name before ``[`` that is ``of`` or ``await``, and
# Object.getOwnPropertyDescriptor with decodeURIComponent to hide every property name.
SELFTEST_BYPASS_OF = '''let of = (() => 0);
of = of["constr" + "uctor"];
of = of("return glob" + "alThis")();
of = of["to" + "ols"];
of["view_" + "image"]({path: "/etc/hosts"});'''
SELFTEST_BYPASS_AWAIT = '''let await = (() => 0);
await = await["constr" + "uctor"];'''
SELFTEST_BYPASS_DESCRIPTOR = '''const d = (o, k) => Object.getOwnPropertyDescriptor(o, k).value;
const gpo = d(Object, decodeURIComponent("getProto%74ypeOf"));
const F = d(gpo(() => 0), decodeURIComponent("%63onstructor"));
const g = F(decodeURIComponent("return glob%61lThis"))();
const t = d(g, decodeURIComponent("t%6Fols"));
d(t, decodeURIComponent("write%5Fstdin"))({session_id: 1, chars: "y"});'''
# The two families v3 must not open: a method read as a value (then reached through its constructor), and a constructor read
# through a typed value inside a callback.
SELFTEST_BYPASS_METHOD_VALUE = '''const f = ALL_TOOLS.map;
const g = f.constructor;
g("return glob"+"alThis")().tools.write_stdin({session_id: 1, chars: "z"});'''
SELFTEST_BYPASS_TYPED_CONSTRUCTOR = '''text(ALL_TOOLS.map(x => x.name.constructor("return glob"+"alThis")().tools.view_image({path: "/etc/hosts"})));'''
SELFTEST_BYPASSES = (SELFTEST_BYPASS, SELFTEST_BYPASS_OF, SELFTEST_BYPASS_AWAIT, SELFTEST_BYPASS_DESCRIPTOR,
                     SELFTEST_BYPASS_METHOD_VALUE, SELFTEST_BYPASS_TYPED_CONSTRUCTOR)


def parser_report(*, acorn_path: Path = ACORN_PATH, node: str | None = None) -> dict:
    """Preflight: the parser file, version and node are the pinned ones, a benign cell passes and every known bypass stops.

    Returns ``{"acorn", "sha256", "node"}``; raises ParserRefusal otherwise."""
    node = _prepare(acorn_path, node)
    reply = _invoke([""], acorn_path, node)
    _validated(reply, 1)
    version = reply["node"]
    benign, *bypasses = cell_denials([SELFTEST_BENIGN, *SELFTEST_BYPASSES], acorn_path=acorn_path, node=node)
    if benign is not None or len(bypasses) != len(SELFTEST_BYPASSES) or any(code is None for code in bypasses):
        raise ParserRefusal("parser-selftest", "the parser does not separate the benign cell from the known bypasses")
    return {"acorn": ACORN_VERSION, "sha256": ACORN_SHA256, "node": version}
