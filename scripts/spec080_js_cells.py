# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: ``ast-allowlist/v2``, the positive list that scores a Codex code-mode cell.

Codex 0.170 gives its current models one freeform ``exec`` tool whose input is JavaScript run in a V8 isolate as an
async module. Effects happen only through nested ``tools.<name>(...)`` calls, and most nested calls are invisible on
the ``--json`` stream. A lexical word list was shown to be unsound twice, so a cell now passes only if a real parser
(Acorn, vendored unmodified under ``scripts/vendor/acorn/``, run under node) gives an AST made only of nodes this module
allows, in shapes it allows. Anything else stops: unknown node ``node:other``, unexpected or missing field
``field:<Type>``. The soundness argument is an induction over the allowed nodes: a value comes only from a literal, a
plain object or array of values, the result of one of the fixed callees, a catch parameter, a local binding, an
operator, a read of a name in ``PROPS`` or of an integer index, an array of strings from a tool-list template, or the
result of a ``Promise.all`` template. None of those can be a function, and every callee is fixed syntactically, so no
cell reaches any nested tool except the three allowlisted ones.

``ast-allowlist/v2`` adds two closed templates, both seen in a real Codex cell of the fourth probe (v1 denied them with
``callee``) and nothing else. A tool list is ``ALL_TOOLS`` (the host's plain array of ``{name, description}`` objects),
then zero or more ``.filter(p => <predicate>)``, then exactly one ``.map(p => p.name)`` or ``.map(p => p.description)``;
a predicate is built only from ``p.name`` or ``p.description`` (optionally ``.toLowerCase()`` or ``.toUpperCase()``),
``.includes``, ``.startsWith`` or ``.endsWith`` with one string literal, ``===`` or ``!==`` against a string literal,
``!``, ``&&`` and ``||``. The arrow functions exist only in those two argument slots, never as a value, and their body
is checked by this grammar alone. A parallel call is ``Promise.all([...])`` or ``Promise.allSettled([...])`` of one or
more nested ``tools.<allowlisted callee>(...)`` calls, each checked like any other call; the result is an ordinary value.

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

RULE = "ast-allowlist/v2"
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
                   "message", "name", "length", "status"})
EXEC_ARG_KEYS = frozenset({"cmd", "yield_time_ms", "max_output_tokens"})  # every other exec_command argument stops the cell
# Object keys that name a built-in prototype member. Defence in depth: values are never functions in an allowed cell, and
# member reads are limited to PROPS, so these keys are not a path to a function on their own.
DENIED_KEYS = frozenset({"__proto__", "constructor", "toString", "valueOf", "toLocaleString", "toJSON", "then"})
RESERVED = frozenset({"tools", "text", "String", "JSON", "undefined", "ALL_TOOLS", "Promise"})
# The tool-list template (ALL_TOOLS is the host's plain array of {name, description} objects: verified offline, step B.5.6).
TOOL_FIELDS = frozenset({"name", "description"})
CASE_METHODS = frozenset({"toLowerCase", "toUpperCase"})
TEST_METHODS = frozenset({"includes", "startsWith", "endsWith"})
PROMISE_METHODS = frozenset({"all", "allSettled"})
BINDING = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
INDEX = re.compile(r"0|[1-9][0-9]{0,8}")
BINARY = frozenset({"+", "-", "*", "/", "%", "===", "!==", "==", "!=", "<", "<=", ">", ">="})
LOGICAL = frozenset({"&&", "||", "??"})
UNARY = frozenset({"!", "-", "+", "typeof"})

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
    "ArrowFunctionExpression": "id expression generator async params body"}.items()}

_CODES = ("too-large", "line-terminator", "escape", "non-bmp",  # lexical preconditions (no parser needed)
          "parser-hash", "parser-unavailable", "parser-version", "parser-error", "parse",  # the parser
          "depth", "node:other", "non-ascii", "tools-position", "identifier-raw",  # the AST rule
          "global", "tools-shape", "callee", "args", "exec-args", "member", "index", "key", "binding", "shadow", "kind", "declaration",
          "directive", "for-of", "literal", "operator", "optional", "template", "assign", "array", "property", "unary",
          "arrow", "predicate", "promise", "count-mismatch")  # the last is set by the driver when stdout wrappers and rollout cells disagree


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
        self.declared: set[int] = set()  # python ids of the Identifier dicts declared by a prescan
        self.idents: list[tuple[int, int, str]] = []
        self.ranges: list[tuple[int, int]] = []  # string literals and template elements: non-ASCII may sit here
        self.tools_starts: set[int] = set()
        self.arrow_params: set[str] = set()  # parameters of the tool-list arrows (never in scope: the body is not an expression)

    # -- node access -------------------------------------------------------
    def node(self, n: Any, kind: str | None, depth: int) -> dict:
        if not isinstance(n, dict) or n.get("type") not in FIELDS or (kind is not None and n["type"] != kind):
            raise _Stop("node:other")
        kind = n["type"]
        want = _BASE | FIELDS[kind]
        keys = set(n)
        if not (keys == want or (kind == "ExpressionStatement" and keys == want | {"directive"})):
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

    def local(self, name: str, scopes: list[set[str]]) -> bool:
        return any(name in scope for scope in scopes)

    def declare(self, n: Any, scope: set[str], depth: int) -> None:
        name = self.ident(n, depth)
        if BINDING.fullmatch(name) is None or name in RESERVED:
            raise _Stop("binding")
        if name in self.names:
            raise _Stop("shadow")
        self.names.add(name)
        scope.add(name)
        self.declared.add(id(n))

    # -- statements --------------------------------------------------------
    def program(self, ast: Any) -> None:
        n = self.node(ast, "Program", 1)
        if n["sourceType"] != "module":
            raise _Stop("field:Program")
        self.body(n["body"], 2, [])

    def body(self, statements: Any, depth: int, scopes: list[set[str]], scope: set[str] | None = None) -> None:
        if not isinstance(statements, list):
            raise _Stop("field:BlockStatement")
        scope = set() if scope is None else scope
        for s in statements:  # block-level declarations are visible in the whole block, as in JavaScript
            if isinstance(s, dict) and s.get("type") == "VariableDeclaration" and isinstance(s.get("declarations"), list):
                for d in s["declarations"]:
                    if isinstance(d, dict) and "id" in d:
                        self.declare(d["id"], scope, depth + 1)
        for s in statements:
            self.stmt(s, depth, scopes + [scope])

    def stmt(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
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
                    if n["kind"] != "let":
                        raise _Stop("declaration")
                else:
                    self.expr(d["init"], depth + 2, scopes)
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
                scope: set[str] = set()
                if handler["param"] is not None:
                    self.declare(handler["param"], scope, depth + 2)
                body = self.node(self.expect(handler["body"], "BlockStatement"), "BlockStatement", depth + 2)
                self.body(body["body"], depth + 3, scopes + [scope])
            if n["finalizer"] is not None:
                self.stmt(self.expect(n["finalizer"], "BlockStatement"), depth + 1, scopes)
        elif kind == "ForOfStatement":
            n = self.node(n, kind, depth)
            if n["await"] is not False:
                raise _Stop("for-of")
            left = self.node(n["left"], "VariableDeclaration", depth + 1)
            if left["kind"] not in ("const", "let") or not isinstance(left["declarations"], list) or len(left["declarations"]) != 1:
                raise _Stop("for-of")
            decl = self.node(left["declarations"][0], "VariableDeclarator", depth + 2)
            if decl["init"] is not None:
                raise _Stop("for-of")
            scope = set()
            self.declare(decl["id"], scope, depth + 3)
            inner = scopes + [scope]  # the iterable sees the loop variable in its temporal dead zone: never a global
            self.expr(n["right"], depth + 1, inner)
            self.stmt(n["body"], depth + 1, inner)
        else:
            raise _Stop("node:other")

    @staticmethod
    def expect(n: Any, kind: str) -> Any:
        if not isinstance(n, dict) or n.get("type") != kind:
            raise _Stop("node:other")
        return n

    # -- expressions -------------------------------------------------------
    def expr(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
        if not isinstance(n, dict):
            raise _Stop("node:other")
        kind = n.get("type")
        if kind == "Identifier":
            name = self.ident(n, depth)
            if not self.local(name, scopes) and name != "undefined":
                raise _Stop("tools-shape" if name == "tools" else "global")
        elif kind == "Literal":
            self.literal(n, depth)
        elif kind == "TemplateLiteral":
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
        elif kind == "ArrayExpression":
            n = self.node(n, kind, depth)
            if not isinstance(n["elements"], list):
                raise _Stop("array")
            for e in n["elements"]:
                if e is None:
                    raise _Stop("array")
                self.expr(e, depth + 1, scopes)
        elif kind == "ObjectExpression":
            n = self.node(n, kind, depth)
            if not isinstance(n["properties"], list):
                raise _Stop("property")
            for p in n["properties"]:
                self.property(p, depth + 1, scopes)
        elif kind == "MemberExpression":
            self.member(n, depth, scopes)
        elif kind == "ChainExpression":
            n = self.node(n, kind, depth)
            if not isinstance(n["expression"], dict) or n["expression"].get("type") != "MemberExpression":
                raise _Stop("optional")
            self.member(n["expression"], depth + 1, scopes)
        elif kind == "CallExpression":
            self.call(n, depth, scopes)
        elif kind == "AwaitExpression":
            n = self.node(n, kind, depth)
            self.expr(n["argument"], depth + 1, scopes)
        elif kind in ("BinaryExpression", "LogicalExpression"):
            n = self.node(n, kind, depth)
            if n["operator"] not in (BINARY if kind == "BinaryExpression" else LOGICAL):
                raise _Stop("operator")
            self.expr(n["left"], depth + 1, scopes)
            self.expr(n["right"], depth + 1, scopes)
        elif kind == "UnaryExpression":
            n = self.node(n, kind, depth)
            if n["operator"] not in UNARY or n["prefix"] is not True:
                raise _Stop("unary")
            self.expr(n["argument"], depth + 1, scopes)
        elif kind == "ConditionalExpression":
            n = self.node(n, kind, depth)
            for part in ("test", "consequent", "alternate"):
                self.expr(n[part], depth + 1, scopes)
        elif kind == "AssignmentExpression":
            raise _Stop("assign")  # an assignment is allowed only as a whole expression statement
        else:
            raise _Stop("node:other")

    def literal(self, n: Any, depth: int) -> Any:
        n = self.node(n, "Literal", depth)
        value, raw = n["value"], n["raw"]
        if not isinstance(raw, str):
            raise _Stop("literal")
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

    def property(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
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

    def member(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
        n = self.node(n, "MemberExpression", depth)
        if not isinstance(n["optional"], bool) or not isinstance(n["computed"], bool):
            raise _Stop("member")
        obj = n["object"]
        if isinstance(obj, dict) and obj.get("type") == "Identifier":
            name = self.ident(obj, depth + 1)
            if not self.local(name, scopes):
                raise _Stop("tools-shape" if name == "tools" else "global")  # never a property of a global
        else:
            self.expr(obj, depth + 1, scopes)
        prop = n["property"]
        if n["computed"]:
            value = self.literal(prop, depth + 1)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or INDEX.fullmatch(prop["raw"]) is None:
                raise _Stop("index")
        elif self.ident(prop, depth + 1) not in PROPS:
            raise _Stop("member")

    def call(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
        n = self.node(n, "CallExpression", depth)
        if n["optional"] is not False:
            raise _Stop("optional")
        args, callee = n["arguments"], n["callee"]
        if not isinstance(args, list) or not isinstance(callee, dict):
            raise _Stop("callee")
        owner_node = callee.get("object") if callee.get("type") == "MemberExpression" else None
        if isinstance(owner_node, dict) and (owner_node.get("type") == "CallExpression" or (
                owner_node.get("type") == "Identifier" and owner_node.get("name") == "ALL_TOOLS")):
            self.tool_list(n, depth, scopes, final=True)  # a value: the chain must end in .map(p => p.name | p.description)
            return
        if isinstance(owner_node, dict) and owner_node.get("type") == "Identifier" and owner_node.get("name") == "Promise":
            self.promise_all(n, depth, scopes)
            return
        if callee.get("type") == "Identifier":
            name = self.ident(callee, depth + 1)
            if name not in ("text", "String") or self.local(name, scopes):
                raise _Stop("callee")
            if len(args) != 1:
                raise _Stop("args")
        elif callee.get("type") == "MemberExpression":
            callee = self.node(callee, "MemberExpression", depth + 1)
            obj, prop = callee["object"], callee["property"]
            if callee["computed"] is not False or callee["optional"] is not False or not (
                    isinstance(obj, dict) and obj.get("type") == "Identifier" and isinstance(prop, dict)
                    and prop.get("type") == "Identifier"):
                raise _Stop("callee")
            owner, method = self.ident(obj, depth + 2), self.ident(prop, depth + 2)
            if self.local(owner, scopes):
                raise _Stop("callee")
            if owner == "tools" and method in TOOL_CALLEES:
                low, high = TOOL_CALLEES[method]
                if not low <= len(args) <= high:
                    raise _Stop("args")
                self.tools_starts.add(obj["start"])
                if args:
                    if method == "exec_command":
                        self.exec_args(args[0], depth + 1, scopes)
                    elif not (isinstance(args[0], dict) and args[0].get("type") == "ObjectExpression"):
                        raise _Stop("args")
            elif owner == "JSON" and method == "stringify":
                if not 1 <= len(args) <= 3:
                    raise _Stop("args")
                if len(args) >= 2 and not (isinstance(args[1], dict) and args[1].get("type") == "Literal"
                                           and self.literal(args[1], depth + 1) is None):
                    raise _Stop("args")
                if len(args) == 3:
                    third = self.literal(args[2], depth + 1) if isinstance(args[2], dict) and args[2].get("type") == "Literal" else None
                    if isinstance(third, bool) or not isinstance(third, (int, float)):
                        raise _Stop("args")
                args = args[:1]
            else:
                raise _Stop("callee")
        else:
            raise _Stop("callee")
        for a in args:
            self.expr(a, depth + 1, scopes)

    # -- the two v2 templates ----------------------------------------------
    def tool_list(self, n: Any, depth: int, scopes: list[set[str]], final: bool) -> None:
        """``ALL_TOOLS (.filter(p => Pred))* .map(p => Field)``: an array of strings. ``n`` is a CallExpression whose callee
        is a member call on ALL_TOOLS or on another tool-list call; ``final`` is True for the outermost call (the value)."""
        n = self.node(n, "CallExpression", depth)
        if n["optional"] is not False or not isinstance(n["arguments"], list) or not isinstance(n["callee"], dict):
            raise _Stop("callee")
        callee = self.node(self.expect(n["callee"], "MemberExpression"), "MemberExpression", depth + 1)
        prop = callee["property"]
        if (callee["computed"] is not False or callee["optional"] is not False or not isinstance(prop, dict)
                or prop.get("type") != "Identifier"):
            raise _Stop("callee")
        method = self.ident(prop, depth + 2)
        if method != ("map" if final else "filter"):
            raise _Stop("callee")  # a chain ends in .map, and only .filter may stand before it
        if len(n["arguments"]) != 1:
            raise _Stop("args")
        obj = callee["object"]
        if isinstance(obj, dict) and obj.get("type") == "Identifier":
            if self.ident(obj, depth + 2) != "ALL_TOOLS":
                raise _Stop("callee")
        elif isinstance(obj, dict) and obj.get("type") == "CallExpression":
            self.tool_list(obj, depth + 2, scopes, final=False)
        else:
            raise _Stop("callee")
        self.arrow(n["arguments"][0], depth + 1, "arrow" if final else "predicate")

    def arrow(self, a: Any, depth: int, kind: str) -> None:
        """The one arrow of a template: ``p => Field`` (kind ``arrow``) or ``p => Pred`` (kind ``predicate``)."""
        if not (isinstance(a, dict) and a.get("type") == "ArrowFunctionExpression"):
            raise _Stop(kind)
        a = self.node(a, "ArrowFunctionExpression", depth)
        params = a["params"]
        if (a["id"] is not None or a["expression"] is not True or a["generator"] is not False or a["async"] is not False
                or not isinstance(params, list) or len(params) != 1 or not isinstance(params[0], dict)
                or params[0].get("type") != "Identifier"):
            raise _Stop("arrow")
        param = self.ident(params[0], depth + 1)
        if BINDING.fullmatch(param) is None or param in RESERVED:
            raise _Stop("binding")
        self.arrow_params.add(param)
        if kind == "arrow":
            self.field(a["body"], param, depth + 1, kind)
        else:
            self.predicate(a["body"], param, depth + 1)

    def field(self, n: Any, param: str, depth: int, kind: str) -> None:
        """``param.name`` or ``param.description``: a plain string read, never optional or computed."""
        if not (isinstance(n, dict) and n.get("type") == "MemberExpression"):
            raise _Stop(kind)
        n = self.node(n, "MemberExpression", depth)
        obj, prop = n["object"], n["property"]
        if (n["computed"] is not False or n["optional"] is not False
                or not (isinstance(obj, dict) and obj.get("type") == "Identifier")
                or not (isinstance(prop, dict) and prop.get("type") == "Identifier")):
            raise _Stop(kind)
        if self.ident(obj, depth + 1) != param or self.ident(prop, depth + 1) not in TOOL_FIELDS:
            raise _Stop(kind)

    def string_value(self, n: Any, param: str, depth: int) -> None:
        """Field, optionally followed by ``.toLowerCase()`` or ``.toUpperCase()`` (any number of times)."""
        if isinstance(n, dict) and n.get("type") == "CallExpression":
            n = self.node(n, "CallExpression", depth)
            callee = n["callee"]
            if (n["optional"] is not False or n["arguments"] != [] or not (isinstance(callee, dict) and callee.get("type") == "MemberExpression")):
                raise _Stop("predicate")
            callee = self.node(callee, "MemberExpression", depth + 1)
            prop = callee["property"]
            if (callee["computed"] is not False or callee["optional"] is not False
                    or not (isinstance(prop, dict) and prop.get("type") == "Identifier")
                    or self.ident(prop, depth + 2) not in CASE_METHODS):
                raise _Stop("predicate")
            self.string_value(callee["object"], param, depth + 2)
        else:
            self.field(n, param, depth, "predicate")

    def string_literal(self, n: Any, depth: int) -> None:
        if not (isinstance(n, dict) and n.get("type") == "Literal" and isinstance(n.get("value"), str)):
            raise _Stop("predicate")
        self.literal(n, depth)

    def predicate(self, n: Any, param: str, depth: int) -> None:
        kind = n.get("type") if isinstance(n, dict) else None
        if kind == "CallExpression":
            n = self.node(n, kind, depth)
            callee, args = n["callee"], n["arguments"]
            if n["optional"] is not False or not (isinstance(callee, dict) and callee.get("type") == "MemberExpression"):
                raise _Stop("predicate")
            callee = self.node(callee, "MemberExpression", depth + 1)
            prop = callee["property"]
            if (callee["computed"] is not False or callee["optional"] is not False
                    or not (isinstance(prop, dict) and prop.get("type") == "Identifier")
                    or self.ident(prop, depth + 2) not in TEST_METHODS):
                raise _Stop("predicate")
            if not isinstance(args, list) or len(args) != 1:
                raise _Stop("predicate")
            self.string_literal(args[0], depth + 1)
            self.string_value(callee["object"], param, depth + 2)
        elif kind == "BinaryExpression":
            n = self.node(n, kind, depth)
            if n["operator"] not in ("===", "!=="):
                raise _Stop("predicate")
            left, right = n["left"], n["right"]
            if isinstance(left, dict) and left.get("type") == "Literal":
                self.string_literal(left, depth + 1)
                self.string_value(right, param, depth + 1)
            else:
                self.string_value(left, param, depth + 1)
                self.string_literal(right, depth + 1)
        elif kind == "UnaryExpression":
            n = self.node(n, kind, depth)
            if n["operator"] != "!" or n["prefix"] is not True:
                raise _Stop("predicate")
            self.predicate(n["argument"], param, depth + 1)
        elif kind == "LogicalExpression":
            n = self.node(n, kind, depth)
            if n["operator"] not in ("&&", "||"):
                raise _Stop("predicate")
            self.predicate(n["left"], param, depth + 1)
            self.predicate(n["right"], param, depth + 1)
        else:
            raise _Stop("predicate")

    def promise_all(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
        """``Promise.all([c1, c2, ...])`` or ``Promise.allSettled``: every element is a nested ``tools.<callee>(...)`` call."""
        n = self.node(n, "CallExpression", depth)
        callee, args = n["callee"], n["arguments"]
        callee = self.node(self.expect(callee, "MemberExpression"), "MemberExpression", depth + 1)
        owner, prop = callee["object"], callee["property"]
        if (n["optional"] is not False or callee["computed"] is not False or callee["optional"] is not False
                or not (isinstance(prop, dict) and prop.get("type") == "Identifier")):
            raise _Stop("promise")
        self.ident(owner, depth + 2)
        if self.ident(prop, depth + 2) not in PROMISE_METHODS:
            raise _Stop("promise")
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

    def exec_args(self, arg: Any, depth: int, scopes: list[set[str]]) -> None:
        """``tools.exec_command`` takes an object of ``cmd`` and, optionally, two plain numbers: nothing that changes the
        working directory, the sandbox, the shell or the TTY of the command (workdir, sandbox_permissions, ...)."""
        if not (isinstance(arg, dict) and arg.get("type") == "ObjectExpression"):
            raise _Stop("exec-args")
        arg = self.node(arg, "ObjectExpression", depth)
        if not isinstance(arg["properties"], list):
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
                    kind == "Identifier" and isinstance(value.get("name"), str) and self.local(value["name"], scopes))
            else:
                number = value.get("value") if kind == "Literal" else None
                ok = isinstance(number, (int, float)) and not isinstance(number, bool) and math.isfinite(number)
            if not ok:
                raise _Stop("exec-args")
        if "cmd" not in seen:
            raise _Stop("exec-args")

    def assignment(self, n: Any, depth: int, scopes: list[set[str]]) -> None:
        n = self.node(n, "AssignmentExpression", depth)
        if n["operator"] not in ("=", "+="):
            raise _Stop("assign")
        left = n["left"]
        if not (isinstance(left, dict) and left.get("type") == "Identifier") or not self.local(self.ident(left, depth + 1), scopes):
            raise _Stop("assign")
        self.expr(n["right"], depth + 1, scopes)

    # -- checks that need the whole tree -----------------------------------
    def finish(self) -> None:
        if self.arrow_params & self.names:  # a template parameter never shares a name with a binding of the cell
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
SELFTEST_BYPASSES = (SELFTEST_BYPASS, SELFTEST_BYPASS_OF, SELFTEST_BYPASS_AWAIT, SELFTEST_BYPASS_DESCRIPTOR)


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
