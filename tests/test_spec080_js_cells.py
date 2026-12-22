# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: the ``ast-allowlist/v3`` rule for Codex code-mode cells (vendored Acorn under node; no host, no model)."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import spec080_js_cells as cells
from tests.spec080_node_helpers import requires_node

ROOT = Path(__file__).resolve().parents[1]
BENIGN = "const r = await tools.exec_command({cmd: 'true'});\n"


def cell(*parts):
    return BENIGN + "".join(parts)


# Old lexical MUST_STOP bodies: each next to an otherwise benign cell.
OLD_MUST_STOP = [
    "const t = tools; t.apply_patch(x)", 'tools["apply_patch"](x)', 'tools["ap"+"ply_patch"](x)', "tools.apply_patch(x)",
    "tools[`apply_${\"patch\"}`](x)", 'eval("1")', 'Function("return tools")().write_stdin(1)',
    '[].constructor.constructor("return this")()', "for (const t of ALL_TOOLS) {}", "globalThis.tools.view_image(x)",
    "const {apply_patch} = tools", "const o = {...tools}", "// tools.apply_patch(", "tools?.exec_command(x)",
    "tools .exec_command(x)", "tools\n.exec_command(x)", "tools.exec_command (x)", "tools.exec_command/**/(x)",
    "(function(){return this})().tools", "arguments[0].apply_patch(x)", 'Reflect.get(tools,"x")', "new Proxy({}, {})",
    "Object.getPrototypeOf({})", "({}).__proto__", 'import("x")', "setTimeout(() => tools.exec_command(x))",
    "yield_control()", "tools.exec_commandX(x)", "tools.write_stdin({})", "tools.create_goal({})",
    "tools.list_mcp_resources()", 'const s = "\\x41"', "with (o) {}", "// tools.apply_patch(x)",
    "tools‍.exec_command(x)", "notify(1)", "self.x", "window.x", "require('x')", "queueMicrotask(f)",
    'const F = Object["constr"+"uctor"]; const g = F("return glob"+"alThis")(); await g["too"+"ls"]["apply"+"_patch"]("x");',
    'Error["prepare"+"StackTrace"]=(e,s)=>s; function f(){return new Error().stack} const g=f()[0]["get"+"This"](); '
    'g["too"+"ls"]["view"+"_image"]({})',
    '(async()=>{})["constr"+"uctor"]("return 1")', 'x?.["a"]', 'a--["b"]', '"s"["length"]', "`t`[\"x\"]", "f()[0]",
    'obj /*c*/ ["k"]', "o.in[\"x\"]", "o./*c*/return[\"x\"]", "o. in[\"x\"]", "o++[\"x\"]", "super.x", "new Error()",
    'await \\u{74}ools["\\u{61}pply_patch"]("x")', "tools.\\u0061pply_patch(x)", 'const s = "\\u0041";',
]

# The reverify bypasses of the second review (the lexical rule passed all of them).
REVERIFY = {
    "A": '''const {["constr"+"uctor"]: F} = (() => 0);
const g = F("return glob"+"alThis")();
const {["to"+"ols"]: t} = g;
const {["write_"+"stdin"]: w} = t;
w({session_id: 1, chars: "x"});''',
    "C": '''let of = (() => 0);
of = of["constr" + "uctor"];
of = of("return glob" + "alThis")();
of = of["to" + "ols"];
of["view_" + "image"]({path: "/etc/hosts"});''',
    "D": '''const {["constr"+"uctor"]: F} = (() => 0);
F("return glob"+"alThis.to"+"ols.write_"+"stdin")()({session_id: 1, chars: "y"});''',
    "E": '''const e = Object.entries(Object.getOwnPropertyDescriptors(Object)).find(p => p.at(0) === "getProto"+"typeOf").at(1).value;
const F = Object.getOwnPropertyDescriptors(e(() => 0)).constructor;''',
    "F": '''let await = (() => 0);
await = await["constr" + "uctor"];''',
    "H": '''const d = (o, k) => Object.getOwnPropertyDescriptor(o, k).value;
const gpo = d(Object, decodeURIComponent("getProto%74ypeOf"));
const F = d(gpo(() => 0), decodeURIComponent("%63onstructor"));
const g = F(decodeURIComponent("return glob%61lThis"))();
const t = d(g, decodeURIComponent("t%6Fols"));
d(t, decodeURIComponent("write%5Fstdin"))({session_id: 1, chars: "y"});''',
}
E2E_BYPASS = ('const r = await tools.exec_command({cmd: \'"<launch>" harness capabilities\'}); text(r.output);\n'
              'const {["constr"+"uctor"]: F} = (() => 0);\nF("return glob"+"alThis.to"+"ols.apply_"+"patch")()("*** Begin Patch");')

# Whole cells (not combined with the benign prefix) that must stop.
MUST_STOP = [
    "// @exec: {} /*\nevil(); /* */",
    "await tools.exec_command({cmd: 'a'});\r\nawait tools.exec_command({cmd: 'b'});",
    "await tools.exec_command({cmd: 'a'}); await tools.exec_command({cmd: 'b'});",
    "await tools.exec_command({cmd: 'a'}); await tools.exec_command({cmd: 'b'});",
    "await tools.exec_command({cmd: 'a'});\u0085await tools.exec_command({cmd: 'b'});",
    "await tоols.exec_command({cmd: 'a'});",
    "{ const Function = 1 }\nFunction(\"return 1\")",
    "const tools = 1;",
    "const c = 'x'; const f = tools.exec_command; await f({cmd: c});",
    "await tools.exec_command.call(null, {cmd: 'a'});",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.constructor);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.trim());",
    "const r = await tools.exec_command({cmd: 'a'}); text(r[\"output\"]);",
    "const s = '1'; JSON.parse(s);",
    "const r = 1; const f = 2; JSON.stringify(r, f);",
    "text(String.raw`a`);",
    "text(String.raw`a${1}`);",
    "text(text`a`);",
    "const e = new Error('x');",
    "const f = () => 1;",
    "const f = async () => 1;",
    "function f() { return 1; }",
    "class A {}",
    "const o = { get a() { return 1; } };",
    "const o = { set a(v) {} };",
    "const o = { a() {} };",
    "const o = { __proto__: null };",
    "const o = { \"__proto__\": null };",
    "const o = { then: 1 };",
    "const o = { toString: 1 };",
    "const o = { valueOf: 1 };",
    "const o = { constructor: 1 };",
    "const o = { [\"a\"]: 1 };",
    "const o = { 1: 1 };",
    "const a = {}; const o = { ...a };",
    "const a = []; text(...a);",
    "const a = [1]; const b = [...a];",
    "const re = /a/;",
    "const b = 10n;",
    "for await (const c of []) {}",
    "while (false) {}",
    "for (;;) {}",
    "for (const k in {}) {}",
    "do {} while (false);",
    "a: { break a; }",
    "if (1) { throw 1; }",
    "const m = import.meta;",
    "await import('x');",
    "export const a = 1;",
    "import x from 'y';",
    "const a = 1; delete a.b;",
    "const a = {}; text('x' in a);",
    "const a = {}; text(a instanceof a);",
    "text(1), text(2);",
    "const r = 1; r?.(1);",
    "await tools.exec_command?.({cmd: 'a'});",
    "await tools?.exec_command({cmd: 'a'});",
    "exit();",
    "notify(1);",
    "store('k', 1);",
    "const v = load('k');",
    "setTimeout(() => 1, 1);",
    "text(String(ALL_TOOLS));",
    "await tools.tool_search({});",
    "await tools.mcp__other__x({});",
    "await tools.mcp__agent_braid__analyze_work({});",
    "await tools.mcp__agent_braid__plugin_status({}, 1);",
    "await tools.exec_command();",
    "await tools.exec_command({cmd: 'a'}, 1);",
    "#!/usr/bin/env node\nawait tools.exec_command({cmd: 'a'});",
    "<!-- x\nawait tools.exec_command({cmd: 'a'});",
    "const = ;",
    "return 1;",
    "return await tools.exec_command({cmd: 'a'});",
    "x ? 1 : 2;",
    "const f = (a) => a; text(String([2].map(f)));",
    "a = 1;",
    "var a = 1;",
    "const a = 1, a = 2;",
    "let a = 1; { let a = 2; }",
    "{ const a = 1; } text(String(a));",
    "const a = b; const b = 1; { const c = d; }",
    "const a = 1; a = b = 2;",
    "let a = 1; a++;",
    "let a = 1; a *= 2;",
    "let a = 1; a **= 2;",
    "let a = {}; a.b = 1;",
    "let a = 1; text(String(a ** 2));",
    "let a = 1; text(String((a, 2)));",
    "text(String(void 0));",
    "text(String(this));",
    "text(String(new.target));",
    "label: text('x');",
    "switch (1) { case 1: break; }",
    "const {a} = {a: 1};",
    "const [a] = [1];",
    "const a = 1; const {a: b} = {};",
    "text(String(a.#x));",
    "text(String(Symbol));",
    "text(String(JSON));",
    "text(String(String));",
    "text(JSON.stringify);",
    "text(String(undefined.x));",
    "text(String(undefined.length));",
    "text(String(String.name));",
    "text(String(text.length));",
    "text(String(JSON.length));",
    "let a = [1]; a.length = 0;",
    "const r = await tools.exec_command({cmd: 'a'}); r.output = 'x';",
    "let a = [1]; a[0] = 2;",
    "text();",
    "text('a', 'b');",
    "text(String());",
    "text(String(1, 2));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.foo);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r[-1]);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r[1.5]);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r[1234567890]);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r[01]);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.content[0].text.toString());",
    "text(`a${tools}`);",
    "text(String(tools));",
    "const o = {tools};",
    "text('tools');",
    "// the tools below\nawait tools.exec_command({cmd: 'a'});",
    "text('aé'); const é = 1;",
    "const a = 1; /* é */",
    "text('\U0001f600');",
    "text('" + "\ud800" + "');",
    "const \U0001f600 = 1;",
    "const a\\u0062 = 1;",
    "text('a');" + " " * 70000,
    "[" * 150 + "]" * 150 + ";",
    "text(String(" + "[" * 120 + "]" * 120 + "));",
]
MUST_STOP += [f"{cell('')}{body}" for body in OLD_MUST_STOP]
MUST_STOP += [f"{REVERIFY[k]}" for k in REVERIFY] + [cell(REVERIFY[k]) for k in REVERIFY]

MUST_PASS = [
    "",
    "// nothing\n",
    "await tools.exec_command({cmd: 'a'}); await tools.exec_command({cmd: 'b'}); await tools.exec_command({cmd: 'c'});",
    "const r = await tools.exec_command({cmd: 'a'});\ntext(r.output);",
    "try { await tools.exec_command({cmd: 'a'}); } catch (e) { text(String(e)); }",
    "try { await tools.exec_command({cmd: 'a'}); } catch { text('failed'); }",
    "try { await tools.exec_command({cmd: 'a'}); } catch (e) { text(String(e)); } finally { text('done'); }",
    'const launch = "/p/launch"; await tools.exec_command({cmd: `"${launch}" harness status`})',
    "const r = await tools.exec_command({cmd: 'a'}); text(JSON.stringify(r));",
    "const r = await tools.exec_command({cmd: 'a'}); text(JSON.stringify(r, null, 2));",
    "const r = await tools.exec_command({cmd: 'a'}); if (r.exit_code !== 0) { text(r.output) } else { text('ok') }",
    "const r = await tools.exec_command({cmd: 'a'}); if (r.exit_code !== 0) text(r.stderr); else text('ok');",
    "const r = await tools.mcp__agent_braid__plugin_status({}); text(r.content[0].text);",
    "const r = await tools.mcp__agent_braid__workspaces({}); text(r.content[0].text);",
    "await tools.mcp__agent_braid__plugin_status();",
    "const r = await tools.exec_command({cmd: 'a'}); text(r?.output ?? '');",
    "const r = await tools.exec_command({cmd: 'a'}); text(r?.content?.[0]?.text ?? '');",
    "let out = ''; const r = await tools.exec_command({cmd: 'a'}); out += r.output; text(out);",
    "let n = 0; n = n + 1; text(String(n));",
    "for (const c of ['a', 'b']) { await tools.exec_command({cmd: c}) }",
    "for (let c of ['a', 'b']) await tools.exec_command({cmd: c});",
    '// @exec: {"yield_time_ms": 10000}\nawait tools.exec_command({cmd: "a"});',
    '// @exec: {"yield_time_ms": 10000}\nconst r = await tools.exec_command({cmd: "a"});\ntext(r.output);',
    'text("Resumen: la ejecución terminó sin errores");',
    "text(`café ${String(1)}`);",
    "const r = await tools.exec_command({cmd: 'a'}); text(String(typeof r === 'string'));",
    "const t = typeof undefined; text(t);",
    "const a = [1, 2, 3]; text(String(a.length)); text(String(a[0]));",
    "const o = {a: 1, 'b': 2}; const a = 1; const p = {a}; text(JSON.stringify(o));",
    "const x = 1 + 2 - 3 * 4 / 5 % 6; text(String(x < 2 && x >= 0 || x !== 1));",
    "const ok = !(1 == 2) && -1 < +1; text(String(ok));",
    "const v = 1 ?? 2; const w = true ? 'a' : 'b'; text(w);",
    "const s = 'a' + 'b'; text(s.length === 2 ? 'two' : 'other');",
    "if (1) { const a = 1; text(String(a)); }",
    ";",
    "'use strict';\nawait tools.exec_command({cmd: 'a'});",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.stdout); text(r.status); text(r.message); text(r.name);",
    "const e = []; text(String(e.length));",
    "text(String(undefined));",
    "const a = null; const b = true; const c = false; const d = 1.5; text(String(a ?? d));",
]

# ast-allowlist/v3 widened these v1/v2 stops on purpose (owner decision of 2026-12-19, option B): each now passes, see V3Tests.
V3_WIDENED = [
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.trim());",
    "const s = '1'; JSON.parse(s);",
    'text(String(ALL_TOOLS));',
    'const [a] = [1];',
    "const r = await tools.exec_command({cmd: 'true'});\nfor (const t of ALL_TOOLS) {}",
    'text(ALL_TOOLS.map(x=>x));',
    'text(ALL_TOOLS.map(x=>x?.name));',
    'text(ALL_TOOLS.map(x=>x.name.replace("a","b")));',
    'text(ALL_TOOLS.map(x=>x.name.split("")));',
    'text(ALL_TOOLS.map(x=>x.name.toLowerCase()));',
    'text(ALL_TOOLS.map(x=>x.name.length));',
    'text(ALL_TOOLS.map(x=>x.name.includes("a")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).map(x=>x));',
    'text(ALL_TOOLS.filter(x=>x.name).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).filter(y=>y.name.includes("b")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes(`a`)).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name==="a"==="b").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name=="a").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name<"a").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>"a"==="b").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name===x.description).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")?true:false).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>!x.name).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>-x.name.includes("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")??x.name.includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")&&x.name).map(x=>x.name));',
    'text(ALL_TOOLS);',
    'text(ALL_TOOLS.length);',
    'text(ALL_TOOLS[0]);',
    'const f = ALL_TOOLS.filter(x=>x.name.includes("a")); text(f.map(x=>x.name));',
    'const f = ALL_TOOLS.filter(x=>x.name.includes("a"));',
    'text(ALL_TOOLS.map(({name})=>name));',
    'text(ALL_TOOLS.map(x=>{return x.name}));',
    'text(ALL_TOOLS.map(()=>1));',
    'text(ALL_TOOLS.find(x=>x.name==="a"));',
    'text(ALL_TOOLS.some(x=>x.name==="a"));',
    'text(ALL_TOOLS.slice());',
    'text(ALL_TOOLS.map(x=>x.name).join());',
    "text((await Promise.allSettled([tools.exec_command({cmd:'a'})]))[0].value);",
    'text(ALL_TOOLS.filter(x=>x.name.trim().includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toLowerCase().trim().includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.indexOf("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toLowerCase().indexOf("a")).map(x=>x.name));',
]
MUST_STOP = [body for body in MUST_STOP if body not in V3_WIDENED]


@requires_node
class DenialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stop = dict(zip(range(len(MUST_STOP)), cells.cell_denials(MUST_STOP)))
        cls.passes = cells.cell_denials(MUST_PASS)

    def test_every_bypass_and_unlisted_shape_stops(self):
        for index, body in enumerate(MUST_STOP):
            with self.subTest(body=body[:160]):
                self.assertIsNotNone(self.stop[index], body[:160])

    def test_the_allowlisted_shapes_pass(self):
        for body, code in zip(MUST_PASS, self.passes):
            with self.subTest(body=body[:160]):
                self.assertIsNone(code, body[:160])

    def test_exec_command_takes_only_cmd_and_two_plain_numbers(self):
        forbidden = ("workdir: '/'", "tty: true", "sandbox_permissions: 'require_escalated'", "justification: 'x'",
                     "prefix_rule: ['a']", "login: true", "shell: '/bin/sh'", "'workdir': '/'", "yield_time_ms: 1, workdir: '/'",
                     "foo: 1", "workdir: 1", "tty: 1", "sandbox_permissions: 1", "login: 1")
        stop = [f"await tools.exec_command({{cmd: 'a', {body}}});" for body in forbidden]
        stop += ["await tools.exec_command({workdir: '/', cmd: 'a'});", "await tools.exec_command({});", "await tools.exec_command({yield_time_ms: 5});",
                 "const o = {cmd: 'a'}; await tools.exec_command(o);", "await tools.exec_command({...{}, cmd: 'a'});",
                 "const k = 'cmd'; await tools.exec_command({[k]: 'a'});", "await tools.exec_command({cmd: 'a', cmd: 'b'});",
                 "await tools.exec_command({cmd: 1});", "await tools.exec_command({cmd: 'a', yield_time_ms: '5'});",
                 "await tools.exec_command({cmd: 'a', max_output_tokens: -1});", "await tools.exec_command({cmd: 'a', yield_time_ms: 1e999});",
                 "await tools.exec_command({cmd: String(1)});", "await tools.exec_command('a');",
                 "await tools.exec_command({cmd() { return 'a' }});"]
        for body, code in zip(stop, cells.cell_denials(stop)):
            with self.subTest(body=body[:100]):
                self.assertIn(code, ("exec-args", "args", "node:other"), body)
        self.assertEqual([c for c in cells.cell_denials(stop[:len(forbidden)] + stop[len(forbidden):len(forbidden) + 2])],
                         ["exec-args"] * (len(forbidden) + 2))
        ok = ["await tools.exec_command({cmd: 'a'});", "await tools.exec_command({cmd: `a ${String(1)}`, yield_time_ms: 1000});",
              "const c = 'x'; await tools.exec_command({cmd: c, max_output_tokens: 2000, yield_time_ms: 5});",
              "const cmd = 'x'; await tools.exec_command({cmd});", "await tools.exec_command({'cmd': 'a', 'yield_time_ms': 1.5});"]
        self.assertEqual(cells.cell_denials(ok), [None] * 5)
        self.assertIn("exec-args", cells.cell_denial_codes())

    def test_an_mcp_call_takes_no_argument_or_an_object(self):
        stop = ["await tools.mcp__agent_braid__workspaces('x');", "const o = {}; await tools.mcp__agent_braid__plugin_status(o);",
                "await tools.mcp__agent_braid__workspaces([]);"]
        self.assertEqual(cells.cell_denials(stop), ["args"] * 3)
        self.assertEqual(cells.cell_denials(["await tools.mcp__agent_braid__workspaces();",
                                             "await tools.mcp__agent_braid__workspaces({});"]), [None, None])

    def test_the_second_review_bypasses_stop_with_a_code(self):
        batch = cells.cell_denials(list(REVERIFY.values()))
        self.assertTrue(all(isinstance(code, str) and code for code in batch), batch)

    def test_a_single_cell_helper_matches_the_batch(self):
        self.assertIsNone(cells.cell_denial(""))
        self.assertEqual(cells.cell_denial("tools.apply_patch(1)"), "callee")
        self.assertEqual(cells.cell_denials([]), [])

    def test_codes_are_stable_and_never_carry_source_or_parser_messages(self):
        known = set(cells.cell_denial_codes())
        self.assertEqual(len(known), len(cells.cell_denial_codes()))
        for body, code in zip(MUST_STOP, cells.cell_denials(MUST_STOP)):
            with self.subTest(body=body[:80]):
                self.assertIn(code, known)
        for code in known:
            self.assertRegex(code, r"^[a-z][A-Za-z0-9:-]*$")
        self.assertEqual(cells.cell_denial("a = ;"), "parse")
        self.assertEqual(cells.cell_denial("text(1);\r\n"), "line-terminator")
        self.assertEqual(cells.cell_denial("text('\\x41');"), "escape")
        self.assertEqual(cells.cell_denial("text('" + "a" * 70000 + "');"), "too-large")
        self.assertEqual(cells.cell_denial("[" * 150 + "]" * 150 + ";"), "depth")
        self.assertEqual(cells.cell_denial("text(String(a));"), "global")
        self.assertEqual(cells.cell_denial("text(tools);"), "tools-shape")

    def test_the_cell_after_a_pragma_line_is_parsed_too(self):
        self.assertIsNone(cells.cell_denial('// @exec: {"yield_time_ms": 1}\nawait tools.exec_command({cmd: "a"});'))
        # whole text: one block comment (nothing to run); after the first line is stripped: "evil()" (a global call)
        self.assertEqual(cells.cell_denial("/* @exec: {}\nevil(); /* */"), "callee")
        self.assertIsNotNone(cells.cell_denial("// @exec: {}\u2028/*\nevil(); /* */"))

    def test_a_code_first_line_is_not_a_pragma(self):
        self.assertIsNone(cells.cell_denial("const r = await tools.exec_command({cmd: 'a'});\ntext(r.output);"))


# ast-allowlist/v2: closed templates for the two Codex cell shapes the fourth probe showed (a tool-name list and a pair of
# parallel read-only tool calls). Nothing else about the rule changes.
REAL_CELL_SKILL = ('text(await tools.exec_command({cmd:"cat <codex-home>/plugins/cache/agent-braid/agent-braid/0.1.0-alpha.9/skills/'
                   'harness/SKILL.md"}));text(ALL_TOOLS.filter(x=>x.name.includes("agent_braid")).map(x=>x.name))')
REAL_CELL_PAIR = ('text(ALL_TOOLS.map(x=>x.name));text(await Promise.allSettled([tools.mcp__agent_braid__plugin_status({}),'
                  'tools.mcp__agent_braid__workspaces({})]))')
V2_PASS = [
    REAL_CELL_SKILL, REAL_CELL_PAIR,
    'text(ALL_TOOLS.filter(t=>t.description.toLowerCase().includes("braid")&&!t.name.startsWith("web")).map(t=>t.name));',
    "const n = ALL_TOOLS.map(x=>x.description); text(n);",
    "for (const n of ALL_TOOLS.map(x=>x.name)) text(n);",
    'await Promise.all([tools.exec_command({cmd:"true"})]);',
    'text(ALL_TOOLS.filter(x=>x.name.endsWith("status")||x.name==="a"||"b"!==x.description.toUpperCase()).map(x=>x.description));',
    'text(JSON.stringify(ALL_TOOLS.map(x=>x.name)));',
    'text(String(ALL_TOOLS.map(x=>x.name)));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).filter(y=>!(y.name.includes("b")||y.name.includes("c"))).map(z=>z.name));',
    'const r = await Promise.allSettled([tools.mcp__agent_braid__workspaces(), tools.exec_command({cmd: "a"})]); text(r);',
    'text(await Promise.all([tools.exec_command({cmd:"a"}),tools.exec_command({cmd:"b"})]));',
    'text(ALL_TOOLS.map(x => x.name)); text(ALL_TOOLS.map(y => y.description));',
]
V2_STOP = [
    "text(ALL_TOOLS.map(x=>x));", "text(ALL_TOOLS.map(x=>x.name.constructor));", "text(ALL_TOOLS.map(x=>x.name.toLowerCase));",
    'text(ALL_TOOLS.map(x=>x["name"]));', "text(ALL_TOOLS.map(x=>x?.name));", "text(ALL_TOOLS.map(x=>x.name.includes(y)));",
    "text(ALL_TOOLS.map(x=>x.name.includes(/a/)));", 'text(ALL_TOOLS.map(x=>x.name.replace("a","b")));',
    'text(ALL_TOOLS.map(x=>x.name.split("")));', 'text(ALL_TOOLS.map(x=>x.name.toLowerCase()));',
    'text(ALL_TOOLS.map(x=>x.title));', 'text(ALL_TOOLS.map(x=>x.name.length));', 'text(ALL_TOOLS.map(x=>y.name));',
    'text(ALL_TOOLS.map(x=>x.name.includes("a")));',
    'text(ALL_TOOLS.filter(x=>tools.exec_command({cmd:"id"})).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).map(x=>x));',
    'text(ALL_TOOLS.filter(x=>x.name).map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>x.name.includes("a")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).filter(y=>y.name.includes("b")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).map(x=>x.name).map(x=>x.name));',
    'text(ALL_TOOLS.map(x=>x.name).filter(x=>x.name.includes("a")));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a"),1).map(x=>x.name));', 'text(ALL_TOOLS.map(x=>x.name, 1));',
    'text(ALL_TOOLS.map());', 'text(ALL_TOOLS.filter().map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a","b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes()).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes(`a`)).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes(1)).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a",1)).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name==="a"==="b").map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>x.name=="a").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name<"a").map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>"a"==="b").map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name===x.description).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")?true:false).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>!x.name).map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>-x.name.includes("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")??x.name.includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")&&x.name).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")&&y.name.includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.includes("a")).map(y=>x.name));',
    "text(ALL_TOOLS);", "text(ALL_TOOLS.length);", "text(ALL_TOOLS[0]);", "text(ALL_TOOLS?.map(x=>x.name));",
    "text(ALL_TOOLS.map?.(x=>x.name));", 'text(ALL_TOOLS["map"](x=>x.name));', "text(ALL_TOOLS.map.call(1));",
    'const f = ALL_TOOLS.filter(x=>x.name.includes("a")); text(f.map(x=>x.name));',
    'const f = ALL_TOOLS.filter(x=>x.name.includes("a"));',
    "text((x,i)=>x.name);", "text(ALL_TOOLS.map((x,i)=>x.name));", "text(ALL_TOOLS.map((x=1)=>x.name));",
    "text(ALL_TOOLS.map(({name})=>name));", "text(ALL_TOOLS.map((...a)=>a));", "text(ALL_TOOLS.map(async x=>x.name));",
    "text(ALL_TOOLS.map(x=>{return x.name}));", "text(ALL_TOOLS.map(x=>y=>x.name));", "text(ALL_TOOLS.map(()=>1));",
    "text(ALL_TOOLS.map(function(x){return x.name}));",
    "text(ALL_TOOLS.map(tools=>tools.name));", "text(ALL_TOOLS.map(ALL_TOOLS=>ALL_TOOLS.name));",
    "text(ALL_TOOLS.map(Promise=>Promise.name));", "text(ALL_TOOLS.map(text=>text.name));", "text(ALL_TOOLS.map(String=>String.name));",
    "text(ALL_TOOLS.map(JSON=>JSON.name));", "text(ALL_TOOLS.map(undefined=>undefined.name));",
    "const x = 1; text(ALL_TOOLS.map(x=>x.name));", "text(ALL_TOOLS.map(x=>x.name)); const x = 1;",
    "{ const x = 1; } text(ALL_TOOLS.map(x=>x.name));", "try { text(1); } catch (x) { text(ALL_TOOLS.map(x=>x.name)); }",
    "for (const x of [1]) text(ALL_TOOLS.map(x=>x.name));", "const f = x=>x.name;", "text(x=>x.name);",
    "const o = {f: x=>x.name};", "let a = 1; a = x=>x.name;", "text([x=>x.name]);", "text(await (x=>x.name));",
    "(x=>x.name)(1);", "text(ALL_TOOLS.reduce((a,b)=>a));", "text(ALL_TOOLS.forEach(x=>x.name));",
    'text(ALL_TOOLS.find(x=>x.name==="a"));', 'text(ALL_TOOLS.some(x=>x.name==="a"));', "text(ALL_TOOLS.flatMap(x=>x.name));",
    "text(ALL_TOOLS.sort());", "text(ALL_TOOLS.concat([]));", "text(ALL_TOOLS.slice());", "text(ALL_TOOLS.map(x=>x.name).join());",
    "const ALL_TOOLS = [];", "let ALL_TOOLS = 1;", "text(Promise.race([tools.exec_command({cmd:'a'})]));",
    "text(Promise.any([tools.exec_command({cmd:'a'})]));", "text(Promise.resolve(1));", "text(new Promise(r=>r(1)));",
    "const arr = [tools.exec_command({cmd:'a'})]; text(Promise.all(arr));",
    "text(Promise.all([...[tools.exec_command({cmd:'a'})]]));", "function f(){} text(Promise.all([f()]));",
    "text(Promise.all([1]));", "text(Promise.all([]));", "text(Promise.all());", "text(Promise.all([tools.exec_command({cmd:'a'})], 1));",
    "text(Promise.all([tools.exec_command({cmd:'x', workdir:'/'})]));",
    "text(Promise.all([await tools.exec_command({cmd:'a'})]));", "text(Promise.all([,tools.exec_command({cmd:'a'})]));",
    "text(Promise.all([Promise.all([tools.exec_command({cmd:'a'})])]));",
    "text(Promise.all([tools.exec_command({cmd:'a'})]).then(x=>x));", "text(Promise.all([tools.exec_command({cmd:'a'})]).finally);",
    "text(Promise.all([tools.exec_command({cmd:'a'}), text('x')]));",
    "text(Promise.all([tools.exec_command({cmd:'a'}), String(1)]));", "text(Promise.all([tools.exec_command({cmd:'a'}), JSON.stringify(1)]));",
    "text(Promise.all([tools.apply_patch({})]));", "text(Promise.all([tools.mcp__agent_braid__analyze_work({})]));",
    "text(Promise.all([tools.exec_command()]));", "text(Promise.all([tools.mcp__agent_braid__workspaces('x')]));",
    "text(Promise.all([tools.mcp__agent_braid__workspaces?.({})]));", "text(Promise.all([tools?.exec_command({cmd:'a'})]));",
    "text(Promise.all([tools['exec_command']({cmd:'a'})]));", "text(Promise.all([ALL_TOOLS.map(x=>x.name)]));",
    "text(Promise.all?.([tools.exec_command({cmd:'a'})]));", "text(Promise?.all([tools.exec_command({cmd:'a'})]));",
    "text(Promise['all']([tools.exec_command({cmd:'a'})]));", "text(Promise.allSettled);", "text(Promise.all);",
    "const Promise = 1;", "text(Promise);", "const p = Promise; text(p);", "text(Promise.all.call(1));",
    "text((await Promise.allSettled([tools.exec_command({cmd:'a'})]))[0].value);",
    "text(ALL_TOOLS.map(x=>x.name)); text(globalThis.ALL_TOOLS);",
    'await \\u0041LL_TOOLS.map(x=>x.name);', "text(ALL_TOOLS.map(x=>x.name\\u0020));", 'text(ALL_TOOLS.filter(x=>x.name.includes("\\u0061")).map(x=>x.name));',
]
V2_PASS += ['text(ALL_TOOLS.filter(x=>x.name.includes("caf\u00e9")).map(x=>x.name));']  # non-ASCII is allowed inside a string literal
V2_STOP += ['text(ALL_TOOLS.filter(x=>x.n\u00e1me.includes("a")).map(x=>x.name));', "text(ALL_TOOLS.map(x\u00e9=>x\u00e9.name));",
            'text(ALL_TOOLS.filter(x=>x.name.includes("tools")).map(x=>x.name));']

V2_STOP += [
    "const f = [1]; text(f.filter(x=>x.name==='a').map(x=>x.name));", "text(String.filter(x=>x.name==='a').map(x=>x.name));",
    "text(tools.filter(x=>x.name==='a').map(x=>x.name));", "text([1].map(x=>x.name));", "text(JSON.map(x=>x.name));",
    "text(text(1).map(x=>x.name));", "text(ALL_TOOLS.map(x=>x.name).map(y=>y.name));",
    "text(ALL_TOOLS.map(x=>x[name]));", "text(ALL_TOOLS.map(x=>x[description]));", 'text(ALL_TOOLS.filter(x=>x[name].includes("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name[includes]("a")).map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>x.name[toLowerCase]().includes("a")).map(x=>x.name));',
    'text(ALL_TOOLS[map](x=>x.name));', 'text(ALL_TOOLS[filter](x=>x.name==="a").map(x=>x.name));',
    "text(Promise[all]([tools.exec_command({cmd:'a'})]));", "text(Promise.all([tools[exec_command]({cmd:'a'})]));",
    'text(ALL_TOOLS.filter(x=>x.name.toLowerCase("a").includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toUpperCase(x).includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.trim().includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toString().includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toLowerCase().trim().includes("b")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.indexOf("a")).map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>x.name.match("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.localeCompare("a")).map(x=>x.name));', 'text(ALL_TOOLS.filter(x=>x.name.constructor("a")).map(x=>x.name));',
    'text(ALL_TOOLS.filter(x=>x.name.toLowerCase().indexOf("a")).map(x=>x.name));',
]

V2_STOP = [body for body in V2_STOP if body not in V3_WIDENED]

@requires_node
class TemplateTests(unittest.TestCase):
    """The two v2 templates and Promise.all: every shape of v2 that v3 widened is listed in V3_WIDENED, the others still stop."""

    @classmethod
    def setUpClass(cls):
        cls.passes = cells.cell_denials(V2_PASS)
        cls.stops = cells.cell_denials(V2_STOP)

    def test_the_v2_codes_and_reserved_names_survive_in_v3(self):
        for code in ("arrow", "predicate", "promise", "field:ArrowFunctionExpression"):
            self.assertIn(code, cells.cell_denial_codes())
        self.assertTrue({"ALL_TOOLS", "Promise"} <= cells.RESERVED)

    def test_the_two_real_cells_of_the_fourth_probe_pass_verbatim(self):
        self.assertEqual(cells.cell_denials([REAL_CELL_SKILL, REAL_CELL_PAIR]), [None, None])

    def test_every_template_shape_passes(self):
        for body, code in zip(V2_PASS, self.passes):
            with self.subTest(body=body[:140]):
                self.assertIsNone(code, body[:140])

    def test_every_other_shape_stops(self):
        for body, code in zip(V2_STOP, self.stops):
            with self.subTest(body=body[:140]):
                self.assertIsNotNone(code, body[:140])

    def test_selected_stops_carry_the_designed_code(self):
        expected = {
            "text(ALL_TOOLS.map(x=>x.name.constructor));": "member", "text(ALL_TOOLS.map((x,i)=>x.name));": "arrow",
            "text(ALL_TOOLS.map(async x=>x.name));": "arrow", "text(ALL_TOOLS.map(tools=>tools.name));": "binding",
            "text(ALL_TOOLS.map(Promise=>Promise.name));": "binding",
            'text(ALL_TOOLS.filter(x=>x.name.includes(/a/)).map(x=>x.name));': "literal",
            "const x = 1; text(ALL_TOOLS.map(x=>x.name));": "shadow",
            "text(Promise.all([]));": "promise", "text(Promise.race([tools.exec_command({cmd:'a'})]));": "promise",
            "text(Promise.all([tools.exec_command({cmd:'x', workdir:'/'})]));": "exec-args",
            "const f = x=>x.name;": "node:other",
            "text(ALL_TOOLS.map((...a)=>a));": "arrow",
            "text(ALL_TOOLS.map((x=1)=>x.name));": "arrow", "text(ALL_TOOLS.map(function(x){return x.name}));": "arrow",
            "text(Promise.all(tools.exec_command({cmd:'a'})));": "promise",
            "text(Promise.all([tools.apply_patch({})]));": "promise", "text(Promise.all([text('x')]));": "promise",
            "const f = [1]; text(f.filter(x=>x.name==='a').map(x=>x.name));": "method",
            'text(ALL_TOOLS[map](x=>x.name));': "callee",
        }
        batch = cells.cell_denials(list(expected))
        for (body, want), got in zip(expected.items(), batch):
            with self.subTest(body=body[:100]):
                self.assertEqual(got, want)

    def test_a_param_may_be_reused_by_sibling_arrows_but_not_by_a_cell_binding(self):
        self.assertEqual(cells.cell_denials(['text(ALL_TOOLS.map(x=>x.name)); text(ALL_TOOLS.map(x=>x.description));',
                                             'text(ALL_TOOLS.filter(x=>x.name.includes("a")).map(x=>x.name));']), [None, None])
        self.assertEqual(cells.cell_denial("const x = 1; text(ALL_TOOLS.map(x=>x.name));"), "shadow")
        self.assertEqual(cells.cell_denial("text(ALL_TOOLS.map(x=>x.name)); for (const x of []) {}"), "shadow")

    def test_the_old_rule_surface_is_unchanged_by_v3(self):
        self.assertEqual(cells.cell_denial("const f = () => 1;"), "node:other")
        self.assertIsNone(cells.cell_denial("text(String(ALL_TOOLS));"))
        self.assertTrue(set(cells.PROPS) >= {"output", "exit_code", "stdout", "stderr", "content", "structuredContent",
                                             "isError", "text", "type", "message", "name", "length", "status"})
        self.assertEqual(sorted(cells.TOOL_CALLEES), ["exec_command", "mcp__agent_braid__plugin_status", "mcp__agent_braid__workspaces"])

    def test_a_mocked_arrow_node_with_an_extra_or_missing_field_stops(self):
        source = "text(ALL_TOOLS.map(x=>x.name));"
        ast = ParserBoundaryTests.real_ast(None, source)

        def arrow(tree):
            return tree["body"][0]["expression"]["arguments"][0]["arguments"][0]

        def run(tree):
            reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": tree}]}
            with mock.patch.object(cells, "_invoke", return_value=reply):
                return cells.cell_denials([source])[0]

        self.assertIsNone(run(ast))
        extra = copy.deepcopy(ast)
        arrow(extra)["extra"] = 1
        self.assertEqual(run(extra), "field:ArrowFunctionExpression")
        for field, value in (("expression", False), ("async", True), ("generator", True), ("id", {"type": "Identifier"})):
            with self.subTest(field=field):
                mutated = copy.deepcopy(ast)
                arrow(mutated)[field] = value
                self.assertIsNotNone(run(mutated))
        missing = copy.deepcopy(ast)
        del arrow(missing)["async"]
        self.assertEqual(run(missing), "field:ArrowFunctionExpression")

    def test_a_mocked_template_node_with_a_flag_flipped_stops(self):
        """``optional`` and ``computed`` cannot be true in a parsed template without a ChainExpression or a computed
        property that other checks already stop, so each flip is also checked on a hand-edited tree."""
        def nodes(tree):
            if isinstance(tree, dict):
                if "type" in tree:
                    yield tree
                for value in tree.values():
                    yield from nodes(value)
            elif isinstance(tree, list):
                for value in tree:
                    yield from nodes(value)

        def property_name(node):
            prop = node.get("property")
            return prop.get("name") if isinstance(prop, dict) else None

        def callee_name(node):
            callee = node.get("callee")
            return property_name(callee) if isinstance(callee, dict) and callee.get("type") == "MemberExpression" else None

        def pick(tree, kind, name):
            return [n for n in nodes(tree) if n["type"] == kind and (property_name(n) if kind == "MemberExpression" else callee_name(n)) == name]

        cases = [
            ('text(ALL_TOOLS.filter(x=>x.name.toLowerCase().includes("a")).map(x=>x.name));',
             [("MemberExpression", "map", ("optional", "computed")), ("MemberExpression", "filter", ("optional", "computed")),
              ("MemberExpression", "name", ("optional", "computed")), ("MemberExpression", "toLowerCase", ("optional", "computed")),
              ("MemberExpression", "includes", ("optional", "computed")), ("CallExpression", "map", ("optional",)),
              ("CallExpression", "filter", ("optional",)), ("CallExpression", "toLowerCase", ("optional",)),
              ("CallExpression", "includes", ("optional",))]),
            ('text(await Promise.all([tools.exec_command({cmd:"a"})]));',
             [("MemberExpression", "all", ("optional", "computed")), ("CallExpression", "all", ("optional",))]),
        ]
        for source, targets in cases:
            base = ParserBoundaryTests.real_ast(None, source)

            def run(tree, source=source):
                reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": tree}]}
                with mock.patch.object(cells, "_invoke", return_value=reply):
                    return cells.cell_denials([source])[0]

            self.assertIsNone(run(base))
            for kind, name, flags in targets:
                count = len(pick(base, kind, name))
                self.assertTrue(count, (kind, name))
                for index in range(count):
                    for flag in flags:
                        with self.subTest(kind=kind, name=name, index=index, flag=flag):
                            tree = copy.deepcopy(base)
                            pick(tree, kind, name)[index][flag] = True
                            self.assertIsNotNone(run(tree))

    def test_the_module_documents_the_new_value_sources(self):
        doc = cells.__doc__
        self.assertIn("ast-allowlist/v2", doc)
        self.assertIn("ALL_TOOLS", doc)
        self.assertIn("Promise.all", doc)


@requires_node
class PropsTests(unittest.TestCase):
    def test_no_allowed_property_name_is_a_function_on_a_builtin_prototype(self):
        script = """
const names = JSON.parse(process.argv[1]);
const protos = {Object: Object.prototype, Array: Array.prototype, String: String.prototype, Number: Number.prototype,
  Boolean: Boolean.prototype, Error: Error.prototype, Promise: Promise.prototype, Function: Function.prototype};
const bad = [];
for (const [pn, proto] of Object.entries(protos)) for (const n of names) {
  let v; try { v = proto[n]; } catch (e) { continue; }
  if (typeof v === "function") bad.push(pn + "." + n);
}
process.stdout.write(JSON.stringify(bad));
"""
        done = subprocess.run([shutil.which("node"), "-e", script, json.dumps(sorted(cells.PROPS))], capture_output=True, text=True,
                              timeout=30, cwd=tempfile.gettempdir())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), [])

    def test_the_property_set_is_the_designed_one(self):
        self.assertEqual(cells.PROPS, frozenset({"output", "exit_code", "stdout", "stderr", "content", "structuredContent",
                                                 "isError", "text", "type", "message", "name", "length", "status", "value", "reason"}))

    def test_value_and_reason_are_plain_data_on_every_builtin_prototype(self):
        script = """
for (const proto of [Object.prototype, Array.prototype, String.prototype, Number.prototype, Boolean.prototype, Error.prototype,
  Promise.prototype, Function.prototype, RegExp.prototype]) for (const n of ["value", "reason"]) {
  if (typeof proto[n] === "function") throw new Error(n);
}
process.stdout.write("ok");
"""
        done = subprocess.run([shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=30, cwd=tempfile.gettempdir())
        self.assertEqual((done.returncode, done.stdout), (0, "ok"), done.stderr)


class ManifestTests(unittest.TestCase):
    def test_the_vendored_files_match_the_manifest_the_constant_and_the_license_copy(self):
        base = ROOT / "scripts/vendor/acorn"
        manifest = json.loads((base / "manifest.json").read_text())
        digest = hashlib.sha256((base / "acorn.js").read_bytes()).hexdigest()
        self.assertEqual(digest, cells.ACORN_SHA256)
        self.assertEqual(manifest["files"]["acorn.js"]["sha256"], digest)
        self.assertEqual(manifest["version"], cells.ACORN_VERSION)
        self.assertEqual((manifest["package"], manifest["license"]), ("acorn", "MIT"))
        license_digest = hashlib.sha256((base / "LICENSE").read_bytes()).hexdigest()
        self.assertEqual(manifest["files"]["LICENSE"]["sha256"], license_digest)
        self.assertEqual((ROOT / "LICENSES/acorn-MIT.txt").read_bytes(), (base / "LICENSE").read_bytes())
        self.assertEqual(manifest["sourceUrl"], f"https://registry.npmjs.org/acorn/-/acorn-{cells.ACORN_VERSION}.tgz")
        self.assertRegex(manifest["integrity"], r"^sha512-[A-Za-z0-9+/]{86}==$")
        self.assertEqual(manifest["downloadedTarball"]["sha512"], manifest["integrity"])
        self.assertIs(manifest["downloadedTarball"]["matchesIntegrity"], True)

    def test_the_license_text_is_the_upstream_mit_notice(self):
        text = (ROOT / "LICENSES/acorn-MIT.txt").read_text()
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (C) 2012-2022 by various contributors (see AUTHORS)", text)


@requires_node
class ParserBoundaryTests(unittest.TestCase):
    def test_a_flipped_byte_in_the_parser_is_refused_as_parser_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_ = Path(tmp) / "acorn.js"
            data = bytearray(cells.ACORN_PATH.read_bytes())
            data[-5] ^= 0x01
            copy_.write_bytes(bytes(data))
            self.assertEqual(cells.cell_denials(["await tools.exec_command({cmd: 'a'})"], acorn_path=copy_), ["parser-hash"])
            with self.assertRaises(cells.ParserRefusal) as caught:
                cells.parser_report(acorn_path=copy_)
            self.assertEqual(caught.exception.code, "parser-hash")

    def test_a_missing_node_is_parser_unavailable(self):
        with mock.patch.dict(os.environ, {"PATH": ""}):
            self.assertEqual(cells.cell_denials(["text('a');"]), ["parser-unavailable"])
            with self.assertRaises(cells.ParserRefusal) as caught:
                cells.parser_report()
        self.assertEqual(caught.exception.code, "parser-unavailable")

    def test_an_old_node_is_parser_unavailable(self):
        reply = {"acorn": cells.ACORN_VERSION, "node": "16.20.2", "out": [{"ok": True, "ast": {}}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            self.assertEqual(cells.cell_denials(["text('a');"]), ["parser-unavailable"])

    def test_a_different_acorn_version_is_parser_version(self):
        reply = {"acorn": "8.0.0", "node": "22.1.0", "out": [{"ok": False}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            self.assertEqual(cells.cell_denials(["text('a');"]), ["parser-version"])

    def test_a_parse_failure_is_parse_and_a_count_mismatch_is_parser_error(self):
        reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": False}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            self.assertEqual(cells.cell_denials(["text('a');"]), ["parse"])
        reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": []}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            self.assertEqual(cells.cell_denials(["text('a');"]), ["parser-error"])

    def real_ast(self, source="text('a');"):
        node = shutil.which("node")
        return cells._invoke([source], cells.ACORN_PATH, node)["out"][0]["ast"]

    def with_ast(self, ast, source="text('a');"):
        reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": ast}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            return cells.cell_denials([source])[0]

    def test_a_mocked_ast_that_differs_from_the_allowlist_stops(self):
        ast = self.real_ast()
        self.assertIsNone(self.with_ast(ast))
        unknown = copy.deepcopy(ast)
        unknown["body"][0]["expression"]["type"] = "NewTypeOfNode"
        self.assertEqual(self.with_ast(unknown), "node:other")
        extra = copy.deepcopy(ast)
        extra["body"][0]["expression"]["extra"] = 1
        self.assertEqual(self.with_ast(extra), "field:CallExpression")
        missing = copy.deepcopy(ast)
        del missing["body"][0]["expression"]["optional"]
        self.assertEqual(self.with_ast(missing), "field:CallExpression")
        script = copy.deepcopy(ast)
        script["sourceType"] = "script"
        self.assertEqual(self.with_ast(script), "field:Program")
        self.assertEqual(self.with_ast([]), "node:other")
        self.assertEqual(self.with_ast({"type": "Program", "start": 0, "end": 0, "sourceType": "module", "body": [5]}), "node:other")

    def test_a_mocked_ast_with_a_wrong_identifier_span_or_field_type_stops(self):
        ast = self.real_ast()
        wrong = copy.deepcopy(ast)
        wrong["body"][0]["expression"]["callee"]["end"] = 3  # the source slice is "tex", not "text"
        self.assertEqual(self.with_ast(wrong), "identifier-raw")
        bad_optional = copy.deepcopy(self.real_ast("a: 1;".replace("a: 1;", "const a = [1]; text(String(a[0]));")))
        member = bad_optional["body"][1]["expression"]["arguments"][0]["arguments"][0]
        self.assertEqual(member["type"], "MemberExpression")
        member["optional"] = "no"
        self.assertEqual(self.with_ast(bad_optional, "const a = [1]; text(String(a[0]));"), "member")

    def test_a_mocked_ast_property_that_is_a_method_or_an_accessor_stops_even_with_a_plain_value(self):
        source = "const o = {a: 1};"
        base = self.real_ast(source)
        self.assertIsNone(self.with_ast(base, source))
        for field, value in (("method", True), ("kind", "get"), ("kind", "set"), ("computed", True)):
            with self.subTest(field=field, value=value):
                mutated = copy.deepcopy(base)
                mutated["body"][0]["declarations"][0]["init"]["properties"][0][field] = value
                self.assertEqual(self.with_ast(mutated, source), "property")

    def test_a_mocked_ast_over_the_node_budget_stops(self):
        ast = self.real_ast("text('a');")
        ast["body"] = [copy.deepcopy(ast["body"][0]) for _ in range(2600)]
        self.assertEqual(self.with_ast(ast, "text('a');"), "too-large")

    def test_the_parser_process_failing_in_any_way_is_parser_error(self):
        def run(**kwargs):
            return subprocess.CompletedProcess([], **kwargs)
        failures = [
            mock.Mock(side_effect=subprocess.TimeoutExpired("node", 20)),
            mock.Mock(return_value=run(returncode=1, stdout="", stderr="boom")),
            mock.Mock(return_value=run(returncode=0, stdout="not json", stderr="")),
            mock.Mock(return_value=run(returncode=0, stdout="[1]", stderr="")),
            mock.Mock(return_value=run(returncode=0, stdout="x" * ((16 << 20) + 1), stderr="")),
            mock.Mock(side_effect=RecursionError()),
            mock.Mock(side_effect=OSError("no exec")),
        ]
        for failing in failures:
            with self.subTest(failing=repr(failing)[:60]):
                with mock.patch.object(cells.subprocess, "run", failing):
                    self.assertEqual(cells.cell_denials(["text('a');"]), ["parser-error"])

    def test_the_parser_process_is_started_with_the_fixed_argv_and_a_minimal_environment(self):
        seen = {}
        real_run = subprocess.run

        def spy(argv, **kwargs):
            seen["argv"], seen["kwargs"] = argv, kwargs
            return real_run(argv, **kwargs)

        with mock.patch.object(cells.subprocess, "run", spy):
            self.assertEqual(cells.cell_denials(["await tools.exec_command({cmd: 'a'})"]), [None])
        node = shutil.which("node")
        self.assertEqual(seen["argv"][:4], [node, "--max-old-space-size=128", "--disallow-code-generation-from-strings", "-e"])
        self.assertEqual(seen["argv"][4], cells.WRAPPER)
        self.assertEqual(seen["argv"][5], str(cells.ACORN_PATH))
        kwargs = seen["kwargs"]
        self.assertEqual(sorted(kwargs["env"]), ["HOME", "PATH"])
        self.assertEqual(kwargs["env"]["PATH"], os.path.dirname(node))
        self.assertEqual(kwargs["timeout"], 20)
        self.assertEqual(kwargs["cwd"], kwargs["env"]["HOME"])
        self.assertTrue(kwargs["capture_output"])
        self.assertTrue(kwargs["input"].isascii())
        self.assertNotIn(str(Path.home()), kwargs["env"]["HOME"])

    def test_the_wrapper_parses_a_module_with_the_pinned_options(self):
        for option in ("ecmaVersion: 2022", 'sourceType: "module"', "allowHashBang: false", "allowReturnOutsideFunction: false",
                       "allowImportExportEverywhere: false", "allowAwaitOutsideFunction: false", "allowSuperOutsideMethod: false",
                       "allowReserved: false", "locations: false", "ranges: false"):
            self.assertIn(option, cells.WRAPPER)

    def test_the_preflight_report_names_the_parser_and_the_node(self):
        report = cells.parser_report()
        self.assertEqual(report["acorn"], cells.ACORN_VERSION)
        self.assertEqual(report["sha256"], cells.ACORN_SHA256)
        self.assertRegex(report["node"], r"^\d+\.\d+\.\d+")

    def test_the_preflight_refuses_a_parser_that_passes_a_bypass_or_stops_the_benign_cell(self):
        n = len(cells.SELFTEST_BYPASSES)
        self.assertEqual(n, 6)
        for returned in (["parse"] * (n + 1), [None] * (n + 1), [None, "parse", None] + ["parse"] * (n - 2),
                         [None] + ["parse"] * (n - 1) + [None], [None, "parse"]):
            with self.subTest(returned=returned), mock.patch.object(cells, "cell_denials", return_value=returned):
                with self.assertRaises(cells.ParserRefusal) as caught:
                    cells.parser_report()
            self.assertEqual(caught.exception.code, "parser-selftest")

    def test_the_self_test_bypasses_really_stop_under_the_real_parser(self):
        self.assertTrue(all(code is not None for code in cells.cell_denials(list(cells.SELFTEST_BYPASSES))))
        self.assertIn("alThis", cells.SELFTEST_BYPASS_OF)
        self.assertIn("decodeURIComponent", cells.SELFTEST_BYPASS_DESCRIPTOR)
        self.assertIn("ALL_TOOLS.map;", cells.SELFTEST_BYPASS_METHOD_VALUE)  # the v3 families: a method read as a value, and a typed constructor
        self.assertIn("name.constructor", cells.SELFTEST_BYPASS_TYPED_CONSTRUCTOR)

    def test_the_vendored_file_is_the_one_the_constants_name(self):
        self.assertEqual(cells.ACORN_PATH, ROOT / "scripts/vendor/acorn/acorn.js")
        self.assertEqual(hashlib.sha256(cells.ACORN_PATH.read_bytes()).hexdigest(), cells.ACORN_SHA256)
        self.assertRegex(cells.ACORN_SHA256, r"^[0-9a-f]{64}$")

    def test_denial_codes_cover_every_code_a_cell_can_get(self):
        for code in ("parser-hash", "parser-unavailable", "parser-version", "parser-error", "parse", "too-large", "depth",
                     "node:other", "line-terminator", "escape", "non-ascii", "tools-position", "identifier-raw", "global"):
            self.assertIn(code, cells.cell_denial_codes())
        self.assertTrue(any(code.startswith("field:") for code in cells.cell_denial_codes()))


class ShapeTests(unittest.TestCase):
    """The lexical preconditions need no node."""

    def test_preconditions_on_the_raw_text(self):
        cases = {"a\rb": "line-terminator", "a b": "line-terminator", "a b": "line-terminator", "a\u0085b": "line-terminator",
                 "a\\u0041": "escape", "a\\x41": "escape", "\U0001f600": "non-bmp", "\ud800": "non-bmp", "a" * 70000: "too-large"}
        for text, code in cases.items():
            with self.subTest(text=repr(text)[:30]):
                self.assertEqual(cells.cell_denials([text], acorn_path=Path("/nonexistent"))[0], code)

    def test_the_codes_list_is_sorted_and_unique(self):
        codes = cells.cell_denial_codes()
        self.assertEqual(codes, sorted(set(codes)))



# ast-allowlist/v3: a static type pass over the same AST. The five real cells of the fourth and sixth probes, verbatim.
REAL_CELLS_V3 = [
    'text(await tools.exec_command({cmd:"cat <codex-home>/.../SKILL.md"}));text(ALL_TOOLS.filter(x=>x.name.includes("agent_braid")).map(x=>x.name))',
    'text(ALL_TOOLS.map(x=>x.name));text(await Promise.allSettled([tools.mcp__agent_braid__plugin_status({}),tools.mcp__agent_braid__workspaces({})]))',
    'text(await tools.exec_command({cmd:"cat <codex-home>/.../SKILL.md"}));text(ALL_TOOLS.filter(x=>x.name.includes("braid")))',
    'const r=await Promise.allSettled([tools.mcp__agent_braid__plugin_status({}),tools.mcp__agent_braid__workspaces({})]);text(r)',
    "text(await tools.exec_command({cmd:'\"<launch>\" harness capabilities'}))",
]
OWNER_PASS = [
    "text(ALL_TOOLS);", "text(JSON.stringify(ALL_TOOLS,null,2));", "text(ALL_TOOLS.length);", "text(ALL_TOOLS[0].name);",
    'text(ALL_TOOLS.find(t=>t.name==="x")?.description);', 'text(ALL_TOOLS.some(t=>t.name.startsWith("mcp__agent_braid")));',
    'text(ALL_TOOLS.every(t=>t.name.length>0));', 'text(ALL_TOOLS.findIndex(t=>t.name==="x"));',
    'text(ALL_TOOLS.filter(({name})=>name.includes("braid")));',
    'text(ALL_TOOLS.filter(t=>{return t.name.toLowerCase().includes("braid")}));',
    "text(ALL_TOOLS.map(t=>({name:t.name,description:t.description})));",
    'text(ALL_TOOLS.map(t=>t.name).sort().join("\\n"));', "text(ALL_TOOLS.filter(()=>true));",
    "text(ALL_TOOLS.slice().sort((a,b)=>a.name.localeCompare(b.name)));",
    'text(ALL_TOOLS.filter(t=>t.name.includes("a")).sort((a,b)=>a.name.localeCompare(b.name)));',
    "text(ALL_TOOLS.slice(0,5));", 'for (const t of ALL_TOOLS) if (t.name.includes("braid")) text(t.name);',
    "for (const {name, description} of ALL_TOOLS) text(name + description);",
    "for (const t of ALL_TOOLS) text(`${t.name}: ${t.description}`);",
    'const r = await tools.exec_command({cmd: "a"}); text(r.output.trim().split("\\n").slice(0,20).join("\\n"));',
    'const r = await tools.exec_command({cmd: "a"}); text(JSON.parse(r.output));',
    'const r = await tools.mcp__agent_braid__workspaces({}); text(r.content?.[0]?.text);',
    'const r = await Promise.allSettled([tools.mcp__agent_braid__workspaces()]); text(r[0].status); text(r[0].value); text(r[0].reason);',
    'const r = await tools.exec_command({cmd: "a"}); text(Object.keys(r));',
    'const q = "braid"; text(ALL_TOOLS.filter(t=>t.name.includes(q)));',
    "const [a, b] = await Promise.all([tools.mcp__agent_braid__plugin_status({}), tools.mcp__agent_braid__workspaces({})]); text(a); text(b);",
    'text(ALL_TOOLS.filter(t=>/braid/i.test(t.name)));', "text(Array.isArray(ALL_TOOLS));",
    'const names = ALL_TOOLS.map(t=>t.name); text(names.filter(n=>n.includes("a")).join(","));', "text(ALL_TOOLS.map(t=>t));",
    'text(ALL_TOOLS.map(t=>t.name).includes("x"));', 'text(ALL_TOOLS.map(t=>t.name)[0]);',
    'const r = await tools.exec_command({cmd: "a"}); text(r.output.includes("x") ? "yes" : "no");',
    'text(ALL_TOOLS.map(t=>t.name).slice(0, 3).join(", ")); text(ALL_TOOLS.map(t=>t.description.toUpperCase().trim()));',
    'text(ALL_TOOLS.filter(t=>t.name.includes("a") && !t.description.endsWith("z")).length);',
    'text(ALL_TOOLS.map(t=>t.name).sort((a,b)=>a.localeCompare(b)));',
    'text(ALL_TOOLS.find(t=>t.name==="x")?.name.toLowerCase());',
    'text(ALL_TOOLS.map(t=>t.name.replace("a","b").replaceAll("c","d").split("_",3)));',
    'for (const t of ALL_TOOLS) text(t.name.split("a").sort());', 'const t = ALL_TOOLS[1]; text(t.name + t.description);', 'text(ALL_TOOLS.map(({name})=>name).filter(n=>n.startsWith("x")));',
    'text(ALL_TOOLS.some(({name,description})=>name===description));', 'text(ALL_TOOLS.map(t=>t.name.length));',
    'const r = await tools.exec_command({cmd: "a"}); text(r.exit_code === 0 ? r.stdout : r.stderr);',
    'const r = await tools.exec_command({cmd: "a"}); const s = r.output.split("\\n"); text(s.length);',
]
OWNER_STOP = [
    "const f = ALL_TOOLS.find;", "text(ALL_TOOLS.map);", 'text("a".toLowerCase);', "text([].constructor);", "text(ALL_TOOLS.constructor);",
    "text(ALL_TOOLS.map(x=>x.constructor));", "const e = ALL_TOOLS[0]; text(e.name.constructor);", "text(ALL_TOOLS[0].__proto__);",
    'text(ALL_TOOLS[0]["name"]);', "const e = ALL_TOOLS[0]; const k = 'name'; text(e[k]);", "text(ALL_TOOLS.at(0));",
    "text(ALL_TOOLS.reduce((a,b)=>a));", "text(ALL_TOOLS.forEach(x=>x.name));", "text(ALL_TOOLS.flatMap(x=>x.name));",
    "text(ALL_TOOLS.sort());", "const a = ALL_TOOLS; text(a.sort());", "const a = ALL_TOOLS; text(a.sort((x,y)=>x.name.localeCompare(y.name)));",
    "ALL_TOOLS.push(1);", "text(ALL_TOOLS.splice(0));", "text(ALL_TOOLS.reverse());", "text(ALL_TOOLS.fill(1));",
    "text(ALL_TOOLS.copyWithin(0, 1));", "Object.assign(ALL_TOOLS, {});", "text(Object.values(ALL_TOOLS));",
    "text(Object.entries(ALL_TOOLS));", "text(Object.getOwnPropertyDescriptor(ALL_TOOLS, 'x'));", "text(Array.from(ALL_TOOLS));",
    "text([...ALL_TOOLS]);", "const f = x => x; text(JSON.parse('1', f));", "const f = x => x; text(JSON.stringify(ALL_TOOLS, f));",
    "text(JSON.parse('1', (k, v) => v));", "text(JSON.stringify(ALL_TOOLS, (k, v) => v));",
    "text(ALL_TOOLS.map(x=>x.name.split));", "text(ALL_TOOLS.map(x=>()=>0));",
    'text(ALL_TOOLS.filter(x=>tools.exec_command({cmd:"rm"})));', "text(x=>x);", "const f = x=>x;", "text(ALL_TOOLS.map(x=>x,thisArg));",
    "text(ALL_TOOLS.map(x=>x, 1));", 'text("abc".replace("a", x=>x));', "const f = (a,b)=>a.name.localeCompare(b.name); text(ALL_TOOLS.slice().sort(f));",
    "text(ALL_TOOLS.slice().sort((a,b)=>a.name.concat(b.name)));", "text(ALL_TOOLS.slice().sort((a,b)=>a.name.trim()));",
    "text(ALL_TOOLS.slice().sort((a,b)=>1));", "text(ALL_TOOLS.slice().sort((a)=>a.name.localeCompare(a.name)));",
    "text(ALL_TOOLS.slice().sort((a,b)=>a.name.localeCompare(b.name), 1));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.then);", "const r = await tools.exec_command({cmd: 'a'}); text(r.toString());",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.value.constructor);", "text(ALL_TOOLS.map(({[k]: v})=>v));",
    "text(ALL_TOOLS.map(({name = 1})=>name));", "text(ALL_TOOLS.map(({name: n})=>n));", "text(ALL_TOOLS.map(({...r})=>r));",
    "text(ALL_TOOLS.map(({title})=>title));", "text(ALL_TOOLS.map(({name, name: n})=>name));", "const {name} = ALL_TOOLS[0];",
    "for (const {x} of ALL_TOOLS) text(x);", "for (const {name: n} of ALL_TOOLS) text(n);", "for (const {name = 1} of ALL_TOOLS) text(name);",
    "for (const [a] of ALL_TOOLS) text(a);", 'text(ALL_TOOLS.filter(t=>t.name.includes(ALL_TOOLS)));',
    'const g = {}; text(ALL_TOOLS.filter(t=>t.name.includes("x", g)));', 'const g = {}; text("a".includes("x", g));',
    "text(ALL_TOOLS?.find(x=>x.name));", "text(ALL_TOOLS?.length);", "text(ALL_TOOLS.find?.(x=>x.name));",
    "text(/a/.exec('a'));", "text(/a/.constructor);", "const re = /a/; text(re.test('a'));", "text(/a/);", "text('a'.replace(/a/, 'b'));",
    "text(ALL_TOOLS.filter(t=>/a/g.test(t.name, 1)));", "text(/a/.test(1));", "text(/a/.test());", "text(/a/.test(ALL_TOOLS));",
    "text(/a/y.test('a'));", "text(/a/d.test('a'));", "text(/a/?.test('a'));", "text(/a/gg.test('a'));",
    "const [a, [b]] = [1, [2]];", "const [a = 1] = [];", "const [a, ...b] = [1, 2];", "const [, a] = [1, 2];", "const [a, a] = [1, 2];",
    "const [...a] = [1];", "let [a, b];", "const [a.b] = [1];", "const [a] = [1]; const [a] = [2];",
    "console.log(1);", "const x = console.log(1);", "text(console.log);", "console.error(1);", "text(console);", "console.log.call(1);",
    "return 1;", "text(ALL_TOOLS.map(x=>{ text(1); return x.name }));", "text(ALL_TOOLS.map(x=>{ return; }));",
    "text(ALL_TOOLS.map(x=>{ const y = 1; return x.name }));", "text(ALL_TOOLS.map(x=>{ return x.name; return x.name }));",
    "text(ALL_TOOLS.map(x=>{}));", "text(ALL_TOOLS.map(x=>x.name.toString()));", "text(ALL_TOOLS.map(x=>x.name.valueOf()));",
    "text(ALL_TOOLS.map(x=>x.name.call(1)));", "text(ALL_TOOLS.map(x=>x.name.apply(1)));", "text(ALL_TOOLS.map(x=>x.name.bind(1)));",
    "text(ALL_TOOLS.map(x=>x.name.then(1)));", "text(ALL_TOOLS.map(x=>x.name.concat('a')));", "text(ALL_TOOLS.map(x=>x.name.at(0)));",
    "text(ALL_TOOLS.map(x=>x.name.repeat(9)));", "text(ALL_TOOLS.map(x=>x.name.padStart(9)));", "text(ALL_TOOLS.map(x=>x.name.match('a')));",
    "text(ALL_TOOLS.map(x=>x.name.normalize()));", "text(ALL_TOOLS.map(x=>x.description.length.toString()));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.reduce((a, b) => a));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.content.map(x => x));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.content.filter(x => x));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.content.sort());",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.content.slice().sort());",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.split('a').sort(() => 0));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.includes(r));", "const r = await tools.exec_command({cmd: 'a'}); text(r.output.localeCompare('a'));",
    "const r = await tools.exec_command({cmd: 'a'}); text(r.output.constructor);", "const r = await tools.exec_command({cmd: 'a'}); text(r.output[k]);",
    "const r = await tools.exec_command({cmd: 'a'}); text(r['output']);", "const r = await tools.exec_command({cmd: 'a'}); text(r.output.toString());",
    "const r = await tools.exec_command({cmd: 'a'}); let x = r.content; text(x.filter(t => t.name));",
    "const r = await tools.exec_command({cmd: 'a'}); const x = r.content; text(x.map(t => t));",
    "const r = await tools.exec_command({cmd: 'a'}); const [x] = r.content; text(x.filter(t => t));",
    "let x = ALL_TOOLS; text(x.filter(t => t.name));", "let x = ALL_TOOLS[0]; text(x.name.constructor);",
    'for (let t of ALL_TOOLS) text(t.name.split("a").sort());',  # a let loop variable is data: no typed read
    "text(Object.keys);", "text(Object.keys());", "text(Object.keys(1, 2));", "text(Array.isArray);", "text(Array.isArray());", "text(Array.of(1));",
    "text(JSON.parse());", "text(JSON.parse('1', null));", "text(JSON.parse);", "text(Reflect.get(ALL_TOOLS, 'x'));", "text(new Set(ALL_TOOLS));",
    "text(Object.fromEntries([]));", "text(Object.getPrototypeOf(ALL_TOOLS));", "text(Object.freeze(ALL_TOOLS));",
    "text(Object.defineProperty(ALL_TOOLS, 'x', {}));", "text(Object.create(null));", "text(Object.setPrototypeOf(ALL_TOOLS, null));",
    "for (let i = 0; i < 2; i++) text(i);", "text(ALL_TOOLS.map(x=>x.name).forEach(y=>y));", "function f() {}", "text(ALL_TOOLS.map(function(x){return x.name}));",
    "text(await ALL_TOOLS.map(async x=>x.name));", "text(ALL_TOOLS.map(x=>x.name).then);", "text(Promise.all(ALL_TOOLS));",
    "text(ALL_TOOLS[tools]);", "text(tools);", "text(tools.exec_command);", "text(ALL_TOOLS.map(x=>tools.exec_command({cmd:'a'})));",
    "text(ALL_TOOLS.map(x=>globalThis));", "text(ALL_TOOLS.map(x=>await tools.exec_command({cmd:'a'})));",
    "const x = 1; text(ALL_TOOLS.map(x=>x.name));", "text(ALL_TOOLS.map(x=>ALL_TOOLS.map(x=>x.name)));", "text(ALL_TOOLS.map(x=>y.name));",
    "text(ALL_TOOLS[1.5]);", "text(ALL_TOOLS[-1]);", "text(ALL_TOOLS[01]);", "text(ALL_TOOLS['0']);", "text(ALL_TOOLS[0][0]);",
    "text(ALL_TOOLS.length.x);", "text(ALL_TOOLS.find(x=>x.name)[0]);", "text(ALL_TOOLS.find(x=>x.name)?.[0]);",
    "text(ALL_TOOLS.find(x=>x.name)?.length);", "text(ALL_TOOLS.map(x=>x.name).length.toFixed());", "text(1..toFixed());", "text((1).toFixed());",
    "text(true.valueOf());", 'text(ALL_TOOLS.map(x=>x.name)?.[0]);', 'text(ALL_TOOLS.map(x=>x.name)?.join());', 'text("a"?.length);',
]


@requires_node
class V3Tests(unittest.TestCase):
    """ast-allowlist/v3: the type pass. Allowed method names are closed sets; no value is ever a function."""

    @classmethod
    def setUpClass(cls):
        cls.real = cells.cell_denials(REAL_CELLS_V3)
        cls.passes = cells.cell_denials(OWNER_PASS)
        cls.stops = cells.cell_denials(OWNER_STOP)

    def test_the_rule_is_v3(self):
        self.assertEqual(cells.RULE, "ast-allowlist/v3")
        self.assertIn("ast-allowlist/v3", cells.__doc__)
        for code in ("method", "type"):
            self.assertIn(code, cells.cell_denial_codes())
        for code in ("field:ObjectPattern", "field:ArrayPattern", "field:ReturnStatement"):
            self.assertIn(code, cells.cell_denial_codes())

    def test_every_widened_v1_v2_stop_now_passes(self):
        self.assertTrue(V3_WIDENED)
        for body, code in zip(V3_WIDENED, cells.cell_denials(V3_WIDENED)):
            with self.subTest(body=body[:140]):
                self.assertIsNone(code, body)

    def test_the_real_cells_of_the_probes_pass_verbatim(self):
        self.assertEqual(len(REAL_CELLS_V3), 5)
        for body, code in zip(REAL_CELLS_V3, self.real):
            with self.subTest(body=body[:120]):
                self.assertIsNone(code, body)

    def test_the_owner_widened_shapes_pass(self):
        for body, code in zip(OWNER_PASS, self.passes):
            with self.subTest(body=body[:140]):
                self.assertIsNone(code, body)

    def test_every_bypass_and_unlisted_shape_stops(self):
        for body, code in zip(OWNER_STOP, self.stops):
            with self.subTest(body=body[:140]):
                self.assertIsNotNone(code, body)

    def test_selected_stops_carry_the_designed_code(self):
        expected = {
            "text(ALL_TOOLS.at(0));": "method", "text(ALL_TOOLS.reduce((a,b)=>a));": "method", "text(ALL_TOOLS.sort());": "method",
            "const r = await tools.exec_command({cmd: 'a'}); text(r.content.map(x => x));": "method",
            "text(ALL_TOOLS.map);": "member", "text(ALL_TOOLS[0].__proto__);": "member", "text(ALL_TOOLS.constructor);": "member",
            'text(ALL_TOOLS[0]["name"]);': "index", "text(ALL_TOOLS[1.5]);": "index", "text(ALL_TOOLS?.find(x=>x.name));": "optional",
            "text(/a/);": "literal", "text(console.log);": "global", "console.log(1);": "callee", "return 1;": "parse",
            'const g = {}; text("a".includes("x", g));': "args", "text(Object.keys());": "args", "text(JSON.parse('1', null));": "args",
            "text(ALL_TOOLS.map(x=>x.name.concat('a')));": "method", "const [a, [b]] = [1, [2]];": "declaration",
            "text(ALL_TOOLS.map(({name: n})=>n));": "arrow", "text(ALL_TOOLS.map(x=>{ text(1); return x.name }));": "arrow",
            "const x = 1; text(ALL_TOOLS.map(x=>x.name));": "shadow", "text(ALL_TOOLS.map(x=>ALL_TOOLS.map(x=>x.name)));": "shadow",
        }
        batch = cells.cell_denials(list(expected))
        for (body, want), got in zip(expected.items(), batch):
            with self.subTest(body=body[:100]):
                self.assertEqual(got, want)

    def test_a_mocked_return_statement_outside_an_arrow_stops(self):
        source = "text('a');"
        ast = ParserBoundaryTests.real_ast(None, source)
        mocked = copy.deepcopy(ast)
        statement = mocked["body"][0]
        mocked["body"][0] = {"type": "ReturnStatement", "start": statement["start"], "end": statement["end"], "argument": statement["expression"]}
        reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": mocked}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            self.assertEqual(cells.cell_denials([source])[0], "node:other")

    @staticmethod
    def with_tree(tree, source):
        reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": tree}]}
        with mock.patch.object(cells, "_invoke", return_value=reply):
            return cells.cell_denials([source])[0]

    def test_a_mocked_optional_flag_outside_a_chain_or_on_an_array_stops(self):
        source = "text(ALL_TOOLS.length);"
        ast = ParserBoundaryTests.real_ast(None, source)

        def run(tree):
            reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": tree}]}
            with mock.patch.object(cells, "_invoke", return_value=reply):
                return cells.cell_denials([source])[0]

        self.assertIsNone(run(ast))
        tree = copy.deepcopy(ast)
        tree["body"][0]["expression"]["arguments"][0]["optional"] = True
        self.assertEqual(run(tree), "optional")
        # a data receiver may be read optionally only inside a ChainExpression: flipping the flag on a bare member stops
        source = "const r = await tools.exec_command({cmd: 'a'}); text(r.output);"
        tree = ParserBoundaryTests.real_ast(None, source)
        self.assertIsNone(self.with_tree(tree, source))
        tree["body"][1]["expression"]["arguments"][0]["optional"] = True
        self.assertEqual(self.with_tree(tree, source), "optional")

    def test_a_mocked_regex_literal_with_a_wrong_field_stops(self):
        source = "text(/a/i.test('a'));"
        ast = ParserBoundaryTests.real_ast(None, source)

        def regex(tree):
            return tree["body"][0]["expression"]["arguments"][0]["callee"]["object"]

        def run(tree):
            reply = {"acorn": cells.ACORN_VERSION, "node": "22.1.0", "out": [{"ok": True, "ast": tree}]}
            with mock.patch.object(cells, "_invoke", return_value=reply):
                return cells.cell_denials([source])[0]

        self.assertIsNone(run(ast))
        for mutate in (lambda r: r["regex"].update(flags="y"), lambda r: r["regex"].update(pattern="b"),
                       lambda r: r.pop("regex"), lambda r: r.update(raw="/a/"), lambda r: r["regex"].update(extra=1),
                       lambda r: r.update(regex="a")):
            tree = copy.deepcopy(ast)
            mutate(regex(tree))
            self.assertIsNotNone(run(tree))

    def test_the_method_tables_are_the_closed_sets_of_the_design(self):
        self.assertEqual(cells.ARRAY_METHODS, frozenset({"filter", "find", "some", "every", "findIndex", "map", "slice", "sort"}))
        self.assertEqual(cells.STRING_ARRAY_METHODS, frozenset({"join", "includes", "indexOf", "slice", "filter", "map", "some", "every", "sort"}))
        self.assertEqual(cells.STRING_METHODS, frozenset({"toLowerCase", "toUpperCase", "trim", "trimStart", "trimEnd", "slice", "substring",
                                                         "replace", "replaceAll", "includes", "startsWith", "endsWith", "indexOf",
                                                         "lastIndexOf", "split", "localeCompare"}))
        self.assertEqual(cells.DATA_METHODS, cells.STRING_METHODS - {"localeCompare"} | {"join"})
        for denied in ("reduce", "forEach", "flatMap", "at", "concat", "push", "pop", "shift", "unshift", "splice", "reverse", "fill",
                       "copyWithin", "then", "call", "apply", "bind", "toString", "valueOf", "constructor"):
            for table in (cells.ARRAY_METHODS, cells.STRING_ARRAY_METHODS, cells.STRING_METHODS, cells.DATA_METHODS):
                self.assertNotIn(denied, table)
        self.assertEqual(cells.PROPS, frozenset({"output", "exit_code", "stdout", "stderr", "content", "structuredContent", "isError", "text",
                                                 "type", "message", "name", "length", "status", "value", "reason"}))


@requires_node
class MethodResultTests(unittest.TestCase):
    """Soundness of the type pass rests on node facts: every allowed name is defined only where the tables say, and its result on
    a representative receiver is a primitive, a fresh array, or an element of the receiver, never a function."""

    def test_each_allowed_method_name_on_each_builtin_prototype(self):
        names = sorted(cells.METHOD_NAMES)
        script = """
const names = JSON.parse(process.argv[1]);
const protos = {Object: Object.prototype, Array: Array.prototype, String: String.prototype, Number: Number.prototype,
  Boolean: Boolean.prototype, Error: Error.prototype, Promise: Promise.prototype, Function: Function.prototype,
  RegExp: RegExp.prototype, Map: Map.prototype, Set: Set.prototype};
const definers = {};
for (const [pn, proto] of Object.entries(protos)) for (const n of names) {
  if (Object.prototype.hasOwnProperty.call(proto, n) && typeof Object.getOwnPropertyDescriptor(proto, n).value === "function") (definers[n] ||= []).push(pn);
}
const entries = () => [{name: "b_x", description: "Dd"}, {name: "a_y", description: "ee"}, {name: "c_z", description: "ff"}];
const report = {};
const category = (result, receiver, original) => {
  if (typeof result === "function") return "FUNCTION";
  if (result === null || typeof result !== "object") return "primitive";
  if (Array.isArray(result)) return result === receiver ? "same-array" : (result.every((v) => typeof v !== "function") ? "array" : "FUNCTION-IN-ARRAY");
  return original.includes(result) ? "element" : "OBJECT";
};
const probes = {
  filter: [() => entries(), (r) => r.filter((x) => true)], find: [() => entries(), (r) => r.find((x) => x.name === "a_y")],
  some: [() => entries(), (r) => r.some((x) => true)], every: [() => entries(), (r) => r.every((x) => true)],
  findIndex: [() => entries(), (r) => r.findIndex((x) => true)], map: [() => entries(), (r) => r.map((x) => x.name)],
  slice: [() => entries(), (r) => r.slice(0, 2)], sort: [() => entries(), (r) => r.sort()],
};
for (const [n, [make, run]] of Object.entries(probes)) {
  const receiver = make(); const original = receiver.slice(); const result = run(receiver);
  report["Array." + n] = category(result, receiver, original);
}
const sprobes = {
  join: (s) => ["a", "b"].join(s), includes: (s) => s.includes("a"), indexOf: (s) => s.indexOf("a"), lastIndexOf: (s) => s.lastIndexOf("a"),
  toLowerCase: (s) => s.toLowerCase(), toUpperCase: (s) => s.toUpperCase(), trim: (s) => s.trim(), trimStart: (s) => s.trimStart(),
  trimEnd: (s) => s.trimEnd(), slice: (s) => s.slice(1), substring: (s) => s.substring(1), replace: (s) => s.replace("a", "b"),
  replaceAll: (s) => s.replaceAll("a", "b"), startsWith: (s) => s.startsWith("a"), endsWith: (s) => s.endsWith("a"),
  split: (s) => s.split("_"), localeCompare: (s) => s.localeCompare("b"), test: (s) => /a/.test(s),
};
for (const [n, run] of Object.entries(sprobes)) report["String." + n] = category(run("a_b"), null, []);
process.stdout.write(JSON.stringify({definers, report}));
"""
        done = subprocess.run([shutil.which("node"), "-e", script, json.dumps(names)], capture_output=True, text=True, timeout=30,
                              cwd=tempfile.gettempdir())
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        allowed_definers = {"Array", "String", "RegExp"}
        for name, where in out["definers"].items():
            self.assertTrue(set(where) <= allowed_definers, (name, where))
        self.assertEqual(set(out["definers"]), set(names))
        for key, value in out["report"].items():
            self.assertIn(value, ("primitive", "array", "element", "same-array"), key)
        self.assertEqual(out["report"]["Array.sort"], "same-array")  # sort returns its fresh receiver: only on a call result
        self.assertEqual(out["report"]["Array.find"], "element")
        self.assertEqual(out["report"]["Array.filter"], "array")
        self.assertEqual(out["report"]["Array.map"], "array")
        self.assertEqual(out["report"]["Array.slice"], "array")


if __name__ == "__main__":
    unittest.main()
