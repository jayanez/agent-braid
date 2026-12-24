# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T047 (finding 9): behaviour tests of the activity viewer page for playback, SSE resume, the evidence
panel and the scene-failure fallback.

The real `loom.js` runs under Node with the minimal DOM of `test_view_web_bundle`, a scripted `fetch`
(`/snapshot`, `/events` and `/pending`) and a recording scene stub. Timers over 20 ms are shortened so reconnects and
playback steps finish quickly. Nothing here reads the script as text.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from agent_braid import view_inbox
from agent_braid.view_inbox import Inbox
from agent_braid.view_loom import parse_stream
from agent_braid.view_model import build_model
from tests.test_view_web_bundle import DOM_STUB, EXAMPLE, MODULES, WEB, strings_table

SCENE_STUB = """
globalThis.sceneCalls = [];
globalThis.sceneSelected = [];
globalThis.sceneHandlers = null;
export function createBraidScene(container, handlers) {
  globalThis.sceneHandlers = handlers;
  return {
    setModel(model) { globalThis.sceneXs = model ? new Set(model.elements.map((element) => element.x)).size : 0; },
    setVisible(seqs) { sceneCalls.push([...seqs]); },
    setSelected(seq) { sceneSelected.push(seq); },
    resetView() {},
    summary() { return { visible: 0, drawn: 0, seqs: [], omitted: [] }; },
    dispose() {},
  };
}
"""
SCENE_THROWS = """
export function createBraidScene() { throw new Error("no webgl context"); }
"""
SCENE_HOOKS = """
export async function resolve(specifier, context, next) {
  if (specifier === "/web/braid-scene.js") {
    return { url: new URL("./" + (process.env.SCENE_VARIANT || "scene-stub.mjs"), import.meta.url).href, shortCircuit: true };
  }
  return next(specifier, context);
}
"""
DRIVER = """
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { find } from "./dom-stub.mjs";

const { model, config, steps } = JSON.parse(readFileSync(process.argv[2], "utf8"));
const realSetTimeout = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms, ...rest) => realSetTimeout(fn, Math.min(ms, 20), ...rest);
const sleep = (ms) => new Promise((resolve) => realSetTimeout(resolve, ms));
if (config.noWebgl) delete globalThis.WebGL2RenderingContext;
register("./scene-hooks.mjs", import.meta.url);
globalThis.location = { hash: config.hash === undefined ? "#v=map3d" : config.hash, pathname: "/", search: "" };
globalThis.hashWrites = [];
globalThis.history = { replaceState: (state, title, url) => { globalThis.hashWrites.push(url); location.hash = url.slice(url.indexOf("#") === -1 ? url.length : url.indexOf("#")); } };

const requests = [];
const queue = [...config.events];
const pending = config.pending === undefined ? [404] : [config.pending];
globalThis.notified = [];
if (config.notifications) {
  globalThis.Notification = class {
    static permission = config.notifications === "ask-granted" || config.notifications === "ask-denied" ? "default" : config.notifications;
    static async requestPermission() { if (config.notificationsThrow === "permission") throw new Error("not here"); return (Notification.permission = config.notifications.replace("ask-", "")); }
    constructor(title, options) {
      if (config.notificationsThrow === "constructor") throw new TypeError("Illegal constructor");
      notified.push({ title, ...options });
    }
  };
}
const encoder = new TextEncoder();
globalThis.fetch = async (url, options = {}) => {
  requests.push({ url, headers: options.headers || {} });
  if (url === "/snapshot") return { ok: true, status: 200, json: async () => ({ model, droppedAttributeNames: [], uiLanguageHint: config.hint }) };
  if (url === "/pending") {
    while (!pending.length) await sleep(5);
    const answer = pending.shift();
    if (answer === "unreachable") throw new Error("unreachable");
    return typeof answer === "number" ? { ok: false, status: answer } : { ok: true, status: 200, json: async () => answer };
  }
  const plan = queue.shift();
  if (!plan) return new Promise(() => {});
  if (plan.status !== 200) return { ok: false, status: plan.status, body: null };
  let index = 0;
  return { ok: true, status: 200, body: { getReader: () => ({
    read: async () => {
      if (index < plan.chunks.length) return { done: false, value: encoder.encode(plan.chunks[index++]) };
      return plan.hang ? new Promise(() => {}) : { done: true };
    },
  }) } };
};

let resizePlan;
globalThis.ResizeObserver = class {
  constructor(callback) { this.callback = callback; }
  observe(target) { if (target === find("plan-box")) resizePlan = this.callback; }
  disconnect() {}
};
if (config.planWidth) find("plan-box").clientWidth = config.planWidth;
await import("./loom.js");
await sleep(60);

const text = (id) => find(id).textContent;
const classes = (id) => {
  const counts = {};
  for (const node of find(id).descendants()) for (const name of (node.attrs.class || "").split(" ")) if (name) counts[name] = (counts[name] || 0) + 1;
  return counts;
};
const observe = () => ({
  count: text("pb-count"), playing: find("pb-play").attrs["data-playing"],
  rows: find("events-body").children.map((row) => Number(row.descendants().find((node) => node.attrs["data-seq"]).attrs["data-seq"])),
  backDisabled: find("pb-back").disabled, forwardDisabled: find("pb-forward").disabled,
  evidence: text("evidence"), authorization: [text("authorization"), find("authorization").className], connection: text("connection"), notice: text("notice"),
  snapshots: requests.filter((request) => request.url === "/snapshot").length,
  events: requests.filter((request) => request.url === "/events").map((request) => request.headers),
  pressed: find("legend-line").children.filter((node) => node.attrs["aria-pressed"] === "true").map((node) => node.dataset.kind),
  hashes: (globalThis.hashWrites || []).slice(),
  timeline: { hidden: find("timeline-section").hidden, classes: classes("timeline-box"),
              rows: find("timeline-box").descendants().filter((node) => node.attrs.role === "option").map((node) => node.attrs["aria-label"]),
              tethers: find("timeline-box").descendants().filter((node) => (node.attrs.class || "").split(" ").includes("tether")).map((node) => node.attrs.d),
              tips: find("timeline-box").descendants().filter((node) => node.attrs["data-tip"]).map((node) => node.attrs["data-tip"]),
              selectedRows: find("timeline-box").descendants().filter((node) => node.attrs.role === "option" && node.attrs["aria-selected"] === "true").length,
              note: text("timeline-note"), empty: text("timeline-box"), legend: find("legend-line").children.map((node) => node.textContent),
              layers: (find("timeline-box").descendants().find((node) => node.tag === "svg")?.children || [])
                .map((node) => ({ role: node.attrs?.role, classes: node.attrs?.class,
                  branches: node.descendants?.().filter((child) => (child.attrs.class || "").split(" ").includes("branch")).length })) },
  plan: { classes: classes("plan-box"), title: text("plan-title"),
          width: Number(find("plan-box").children[0]?.attrs.width),
          nodes: find("plan-box").descendants().filter((node) => (node.attrs.class || "").split(" ").includes("pm-node")).map((node) => node.attrs["aria-label"]),
          endpoints: find("plan-box").descendants().filter((node) => (node.attrs.class || "").split(" ").includes("pair-endpoint")).map((node) => node.textContent),
          selectedConnectors: find("plan-box").descendants().filter((node) => node.tag === "path" && (node.attrs.class || "").split(" ").includes("selected")).length },
  now: text("summary"), kpis: find("kpis").children.length,
  inbox: { kpis: text("kpis"), hidden: find("inbox").hidden, empty: find("inbox-empty").hidden ? null : text("inbox-empty"),
           list: !find("inbox-rows").hidden, compact: find("inbox").attrs["data-empty"], title: document.title, count: text("inbox-count"), announce: text("inbox-announce"),
           rows: find("inbox-rows").children.map((row) => row.textContent), first: find("inbox-rows").children[0] === globalThis.firstRow,
           controls: find("inbox-rows").descendants().filter((node) => ["button", "a", "input", "select"].includes(node.tag)).length,
           say: find("inbox-say").children.map((node) => node.textContent), help: find("inbox-help").hidden,
           helpSay: find("inbox-help-say").children.map((node) => node.textContent),
           note: find("inbox-note").hidden ? null : text("inbox-note"),
           notify: { hidden: find("inbox-notify").hidden, pressed: find("inbox-notify").attrs["aria-pressed"] },
           notified: [...notified], requests: requests.filter((request) => request.url === "/pending").length },
  scene: { section: find("scene-section").hidden, box: find("scene-box").hidden, note: text("scene-note"),
           legend: find("legend-scene-block").hidden, calls: [...(globalThis.sceneCalls || [])], selected: [...(globalThis.sceneSelected || [])],
           distinctX: globalThis.sceneXs || 0 },
});
const results = [observe()];
for (const step of steps) {
  if (step.pending !== undefined) {
    globalThis.firstRow = find("inbox-rows").children[0];
    pending.push(step.pending);
  } else if (step.language) find("lang-select").listeners.change[0]({ target: { value: step.language } });
  else if (step.click) find(step.click).listeners.click[0]();
  else if (step.resizePlan) {
    find("plan-box").clientWidth = step.resizePlan;
    resizePlan();
  } else if (step.chip) find("legend-line").children.find((node) => node.dataset.kind === step.chip).listeners.click[0]();
  else if (step.view) find("view-" + step.view).listeners.change[0]();
  else if (step.collision) find("collisions").descendants()
    .find((node) => node.tag === "button" && node.textContent.includes(step.collision)).listeners.click[0]();
  else if (step.row !== undefined) find("timeline-box").descendants().filter((node) => node.attrs.role === "option")[step.row].listeners.click[0]();
  else if (step.range !== undefined) {
    find("pb-range").value = String(step.range);
    find("pb-range").listeners.input[0]({ target: find("pb-range") });
  } else if (step.speed) find("pb-speed").value = String(step.speed);
  else if (step.select !== undefined) {
    find("events-body").descendants().find((node) => node.attrs["data-seq"] === String(step.select)).listeners.click[0]();
  } else if (step.unavailable) globalThis.sceneHandlers.onUnavailable(step.unavailable);
  await sleep(step.wait || 60);
  results.push(observe());
}
console.log(JSON.stringify(results));
process.exit(0);
"""


def block(identifier, data="changed"):
    return f"id: {identifier}\ndata: {data}\n\n"


HANG = {"status": 200, "chunks": [], "hang": True}


@unittest.skipIf(not shutil.which("node") and not os.environ.get("CI"), "node is needed to drive the page without a browser")
class PageBehaviourCase(unittest.TestCase):
    """Runs the real loom.js under Node; `drive` returns one observation before the steps and one after each."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        (cls.root / "package.json").write_text('{"type": "module"}')
        for name in MODULES:
            shutil.copyfile(WEB / name, cls.root / name)
        for name, body in (("dom-stub.mjs", DOM_STUB), ("scene-stub.mjs", SCENE_STUB), ("scene-throws.mjs", SCENE_THROWS),
                           ("scene-hooks.mjs", SCENE_HOOKS), ("driver.mjs", DRIVER)):
            (cls.root / name).write_text(body)
        cls.model = json.loads(json.dumps(build_model(parse_stream(EXAMPLE.read_bytes()))))
        cls.total = len(cls.model["elements"])
        cls.seqs = [row["seq"] for row in cls.model["table"]]

    def drive(self, steps=(), events=(), variant=None, languages=None, model=None, **config):
        path = self.root / "input.json"
        path.write_text(json.dumps({"model": model or self.model, "config": {"events": list(events), **config}, "steps": list(steps)}))
        environment = {**os.environ, "SCENE_VARIANT": variant or "scene-stub.mjs"}
        if languages is not None:
            environment["NAV_LANGUAGES"] = json.dumps(languages)
        done = subprocess.run(["node", "driver.mjs", str(path)], cwd=self.root, capture_output=True, text=True,
                              timeout=60, env=environment)
        if done.returncode != 0:
            raise AssertionError(done.stderr)
        return json.loads(done.stdout)


class PlaybackTests(PageBehaviourCase):
    FAST = {"speed": 1000}

    def test_the_page_opens_at_the_end_with_every_event_in_the_table(self):
        first = self.drive()[0]
        self.assertEqual(first["count"], f"{self.total} of {self.total}")
        self.assertEqual(first["rows"], self.seqs)

    def test_play_steps_one_event_at_a_time_to_the_end_and_then_stops(self):
        results = self.drive([self.FAST, {"click": "pb-start"}, {"click": "pb-play", "wait": 400}])
        self.assertEqual(results[2]["count"], f"0 of {self.total}")
        self.assertEqual(results[2]["rows"], [])
        self.assertEqual(results[3]["count"], f"{self.total} of {self.total}")
        self.assertEqual(results[3]["rows"], self.seqs)
        self.assertEqual(results[3]["playing"], "false")

    def test_play_at_the_end_restarts_from_the_beginning(self):
        results = self.drive([{"click": "pb-play", "wait": 1}])
        self.assertEqual(results[1]["playing"], "true")
        self.assertLess(len(results[1]["rows"]), self.total)

    def test_pause_keeps_the_position_and_it_does_not_move_afterwards(self):
        results = self.drive([{"click": "pb-start"}, {"click": "pb-play", "wait": 100}, {"click": "pb-play", "wait": 1},
                              {"wait": 150}])
        playing, paused, later = results[2], results[3], results[4]
        self.assertEqual(playing["playing"], "true")
        self.assertEqual(paused["playing"], "false")
        self.assertEqual((paused["count"], paused["rows"]), (later["count"], later["rows"]))
        self.assertEqual(paused["rows"], self.seqs[:len(paused["rows"])])

    def test_every_manual_control_stops_playback_and_moves_by_its_own_amount(self):
        results = self.drive([{"click": "pb-start"}, {"click": "pb-forward"}, {"click": "pb-forward"}, {"click": "pb-back"},
                              {"click": "pb-play", "wait": 1}, {"range": 3}, {"click": "pb-play", "wait": 1}, {"click": "pb-end"}])
        counts = [result["count"] for result in results[1:]]
        self.assertEqual(counts[:4], [f"0 of {self.total}", f"1 of {self.total}", f"2 of {self.total}", f"1 of {self.total}"])
        self.assertEqual(results[5]["playing"], "true")
        self.assertEqual((results[6]["count"], results[6]["playing"], results[6]["rows"]), (f"3 of {self.total}", "false", self.seqs[:3]))
        self.assertEqual(results[7]["playing"], "true")
        self.assertEqual((results[8]["count"], results[8]["playing"]), (f"{self.total} of {self.total}", "false"))

    def test_the_buttons_are_disabled_at_the_ends(self):
        results = self.drive([{"click": "pb-start"}, {"click": "pb-end"}])
        self.assertEqual((results[1]["backDisabled"], results[1]["forwardDisabled"]), (True, False))
        self.assertEqual((results[2]["backDisabled"], results[2]["forwardDisabled"]), (False, True))

    def test_the_scene_is_shown_exactly_the_events_up_to_the_playback_position(self):
        results = self.drive([{"click": "pb-start"}, {"range": 4}])
        self.assertEqual(results[1]["scene"]["calls"][-1], [])
        self.assertEqual(results[2]["scene"]["calls"][-1], self.seqs[:4])


def inbox_row(identifier, row_type, state="pending", **changes):
    return {"id": identifier, "type": row_type, "state": state, "toolName": None, "sessionId": f"{identifier:x}" * 16,
            "branch": "feature/a", "waitingMs": 61_000, **changes}


def inbox_document(*rows, **changes):
    """What the real server answers, with these rows."""
    document = json.loads(Inbox(lambda kind, value: value).document()[0])
    reported = {"reported": True, "statements": [code for code in document["statements"] if code != "noneReported"]}
    return {**document, **(reported if rows else {}), "rows": list(rows), **changes}


class InboxPanelTests(PageBehaviourCase):
    """SPEC-061 inbox amendment, REQ-038, REQ-040, REQ-041 and REQ-043: the panel of the real page."""
    TITLE = "Agent Braid activity viewer"
    ROWS = (inbox_row(1, "question", toolName="AskUserQuestion"), inbox_row(2, "approval", toolName="Bash", branch=None),
            inbox_row(3, "turn-ended"))

    def inbox(self, *args, **config):
        return [result["inbox"] for result in self.drive(*args, **config)]

    def test_a_server_without_the_inbox_changes_nothing_and_is_asked_once(self):
        model = json.loads(json.dumps(build_model(parse_stream((WEB.parents[2] / "examples/view/delegation.jsonl").read_bytes()))))
        seen = self.inbox([{"wait": 100}], model=model, hash="")[-1]
        self.assertEqual((seen["hidden"], seen["title"], seen["help"], seen["announce"], seen["requests"]),
                         (True, self.TITLE, True, "", 1))
        self.assertIn("nobody waits", seen["kpis"])

    NONE_REPORTED = "No session has reported to this inbox. This does not mean that nothing is pending."
    NONE_WAITING = "Nothing that was reported to this inbox is waiting. This does not mean that no agent waits."

    def test_an_inbox_nobody_reported_to_stays_visible_and_says_so_and_what_it_cannot_see(self):
        seen = self.inbox(pending=inbox_document(sessionsWithoutInbox=["a" * 16]))[0]
        self.assertEqual((seen["hidden"], seen["compact"], seen["list"], seen["empty"]), (False, "true", False, self.NONE_REPORTED))
        self.assertEqual((seen["title"], seen["announce"], seen["count"], seen["help"]), (self.TITLE, "", "", False))
        self.assertEqual([self.NONE_REPORTED, *seen["say"]], seen["helpSay"])  # said once in the panel
        for sentence in ("Sessions outside a registered workspace are not reported.", "Codex: not reported by this host.",
                         "Session aaaaa: No inbox connection with this session."):
            self.assertIn(sentence, seen["say"])

    def test_an_empty_inbox_that_heard_from_a_session_says_that_nothing_reported_waits(self):
        document = inbox_document()
        document.update(reported=True, statements=list(view_inbox.ALWAYS_STATED))
        seen = self.inbox(pending=document)[0]
        self.assertEqual((seen["hidden"], seen["empty"], seen["title"], seen["announce"]), (False, self.NONE_WAITING, self.TITLE, ""))
        self.assertEqual(seen["say"], seen["helpSay"])
        self.assertIn("The inbox started when this viewer started. Earlier events are not known.", seen["say"])

    def test_rows_are_listed_in_order_with_their_facts_and_the_title_counts_the_pending_ones(self):
        first, later = self.inbox([{"pending": inbox_document({**self.ROWS[0], "state": "unconfirmed"}, *self.ROWS[1:])}],
                                  pending=inbox_document(*self.ROWS))
        self.assertEqual((first["hidden"], first["title"], len(first["rows"])), (False, "(3) " + self.TITLE, 3))
        self.assertEqual((first["list"], first["compact"], first["empty"]), (True, "false", None))
        question, approval, ended = first["rows"]
        for part in ("Question", "AskUserQuestion", "Session 11111", "1\u00a0min 1\u00a0s",
                     "in the Claude Code session on branch feature/a"):
            self.assertIn(part, question)
        self.assertIn("Approval", approval)
        self.assertIn("branch not known", approval)
        self.assertIn("Turn ended", ended)
        self.assertEqual(first["count"], "3 pending")
        self.assertEqual(later["title"], "(2) " + self.TITLE)
        self.assertEqual(later["count"], "2 pending · 1 not confirmed")
        self.assertIn("not confirmed: the viewer saw later activity but no proof", later["rows"][0])
        self.assertNotIn("not confirmed", later["rows"][1])

    def test_the_panel_turns_compact_and_the_title_is_restored_when_the_last_row_leaves(self):
        empty = {"pending": inbox_document(reported=True)}
        results = self.inbox([empty, empty, {"pending": inbox_document(self.ROWS[0])}], pending=inbox_document(*self.ROWS))
        for seen in results[1:3]:
            self.assertEqual((seen["hidden"], seen["list"], seen["rows"], seen["title"], seen["count"], seen["empty"]),
                             (False, False, [], self.TITLE, "", self.NONE_WAITING))
            self.assertEqual(seen["announce"], "Pending attention: " + self.NONE_WAITING)
        self.assertEqual((results[3]["list"], results[3]["empty"], results[3]["title"]), (True, None, "(1) " + self.TITLE))

    def test_the_waiting_tile_does_not_say_nobody_waits_beside_a_pending_row(self):
        model = json.loads(json.dumps(build_model(parse_stream((WEB.parents[2] / "examples/view/delegation.jsonl").read_bytes()))))
        with_row, without = self.inbox([{"pending": inbox_document(reported=True)}], model=model, hash="",
                                       pending=inbox_document(self.ROWS[0]))
        self.assertIn("no agent waits on another", with_row["kpis"])
        self.assertNotIn("nobody waits", with_row["kpis"])
        self.assertIn("no agent waits on another", without["kpis"])  # nor beside a panel that says it cannot know

    def test_only_unconfirmed_rows_keep_the_panel_and_not_the_title_count(self):
        seen = self.inbox(pending=inbox_document(inbox_row(1, "approval", "unconfirmed")))[0]
        self.assertEqual((seen["hidden"], seen["title"], seen["count"]), (False, self.TITLE, "0 pending · 1 not confirmed"))

    def test_the_fixed_statements_are_in_the_panel(self):
        unreached = "a" * 16
        seen = self.inbox(pending=inbox_document(self.ROWS[0], sessionsWithoutInbox=[unreached], notHeld=44))[0]
        for sentence in (
                "Session aaaaa: No inbox connection with this session.",
                "The inbox started when this viewer started. Earlier events are not known.",
                "Sessions outside a registered workspace are not reported.",
                "Without the viewer's own hooks, a question, approval, attention or form row can only become not confirmed, "
                "and it leaves only when the viewer restarts. With those hooks it also leaves when the session ends.",
                "Observed once, on Claude Code 2.1.358: after one denial and after one interrupt, none of Stop, PreToolUse, "
                "PermissionRequest, Notification, PostToolUse or SessionEnd was seen.",
                "Form: not observed on this host version (Claude Code 2.1.358).",
                "Finished: not observed on this host version (Claude Code 2.1.358).",
                "Codex: not reported by this host.", "OpenCode: not reported by this host.",
                "44 more rows could not be held: the inbox keeps the oldest 256."):
            self.assertIn(sentence, seen["say"])
        self.assertNotIn("No session has reported", " ".join(seen["say"]))
        self.assertEqual(seen["say"], seen["helpSay"])
        self.assertNotIn("nothing pending", json.dumps(seen).lower())

    def test_many_sessions_without_a_connection_are_counted_past_the_first_ones(self):
        sessions = [f"{index:05x}".ljust(16, "0") for index in range(12)]
        say = self.inbox(pending=inbox_document(self.ROWS[0], sessionsWithoutInbox=sessions, sessionsNotTracked=True))[0]["say"]
        self.assertEqual(len([line for line in say if "No inbox connection" in line]), 8)
        self.assertIn("4 more sessions have no inbox connection.", say)
        self.assertIn("There are more sessions than the inbox can remember, so this list is not complete.", say)

    def test_rows_have_no_control_and_question_text_is_plain_text(self):
        text = "<b>Which</b> branch?"
        seen = self.inbox(pending=inbox_document({**self.ROWS[0], "text": text}, questionText=True))[0]
        self.assertIn(text, seen["rows"][0])
        self.assertEqual(seen["controls"], 0)
        self.assertNotIn(text, seen["title"] + seen["announce"])

    def test_a_row_says_when_its_question_text_was_not_kept(self):
        rows = self.inbox(pending=inbox_document({**self.ROWS[0], "textNotKept": True}, self.ROWS[1], questionText=True))[0]["rows"]
        sentence = "The text of this question was not kept: it has characters that this panel does not show."
        self.assertEqual([sentence in row for row in rows], [True, False])

    def test_waiting_time_moves_without_rebuilding_the_rows_or_announcing_again(self):
        aged = [{**row, "waitingMs": 125_000} for row in self.ROWS]
        first, later = self.inbox([{"pending": inbox_document(*aged)}], pending=inbox_document(*self.ROWS))
        self.assertIn("2\u00a0min 5\u00a0s", later["rows"][0])
        self.assertTrue(later["first"])
        self.assertEqual((first["announce"], later["announce"]), ("Pending attention: 3 pending",) * 2)

    def test_a_failed_read_keeps_the_rows_and_says_they_may_be_out_of_date(self):
        results = self.inbox([{"pending": "unreachable"}, {"pending": inbox_document(*self.ROWS)}, {"pending": 500},
                              {"pending": {"rows": "x"}}, {"pending": 404}], pending=inbox_document(*self.ROWS))
        self.assertEqual([len(seen["rows"]) for seen in results], [3] * 6)
        stale = "The inbox could not be read: what this panel shows may be out of date."
        self.assertEqual([seen["note"] for seen in results], [None, stale, None, stale, stale, stale])

    def test_the_language_change_reaches_the_panel(self):
        seen = self.inbox([{"language": "es"}], pending=inbox_document(*self.ROWS))[-1]
        self.assertIn("Pregunta", seen["rows"][0])
        self.assertTrue(seen["title"].startswith("(3) "))
        self.assertNotIn("nada pendiente", " ".join(seen["say"]).lower())

    def test_the_system_notification_is_opt_in_and_says_only_type_and_count(self):
        extra = inbox_row(9, "approval", toolName="SecretTool", branch="secret/branch")
        text = {**self.ROWS[0], "text": "SENTINEL"}
        steps = [{"pending": inbox_document(text)}, {"click": "inbox-notify"}, {"pending": inbox_document(text)},
                 {"pending": inbox_document(text, extra)}, {"pending": inbox_document(text, extra)},
                 {"click": "inbox-notify"}, {"pending": inbox_document(text, extra, inbox_row(10, "form"))}]
        results = self.inbox(steps, pending=inbox_document(self.ROWS[0]), notifications="ask-granted")
        self.assertEqual([len(seen["notified"]) for seen in results], [0, 0, 0, 0, 1, 1, 1, 1])
        self.assertEqual([seen["notify"]["pressed"] for seen in results],
                         ["false", "false", "true", "true", "true", "true", "false", "false"])
        self.assertEqual(results[-1]["notified"], [{"title": "An agent waits for you", "body": "Approval · 2 pending",
                                                    "tag": "agent-braid-inbox"}])

    def test_a_refused_or_missing_notification_permission_turns_nothing_on(self):
        refused = self.inbox([{"click": "inbox-notify"}], pending=inbox_document(self.ROWS[0]), notifications="ask-denied")[-1]
        self.assertEqual((refused["notify"]["pressed"], refused["note"]),
                         ("false", "The browser does not allow notifications for this page."))
        self.assertTrue(self.inbox(pending=inbox_document(self.ROWS[0]))[0]["notify"]["hidden"])

    def test_a_browser_that_throws_on_a_notification_turns_them_off_and_keeps_reading(self):
        rows = inbox_document(self.ROWS[0])
        more = inbox_document(*self.ROWS)
        for throws, steps in (("constructor", [{"click": "inbox-notify"}, {"pending": more}, {"pending": more}]),
                              ("permission", [{"click": "inbox-notify"}, {"pending": more}])):
            with self.subTest(throws=throws):
                seen = self.inbox(steps, pending=rows, notifications="ask-granted", notificationsThrow=throws)[-1]
                self.assertEqual((seen["notify"]["pressed"], seen["note"], seen["notified"], len(seen["rows"])),
                                 ("false", "The browser does not allow notifications for this page.", [], 3))


class InboxSourceTests(unittest.TestCase):
    """REQ-040, REQ-041, REQ-043: what the page sources may not contain."""

    def test_the_inbox_code_uses_no_browser_storage(self):
        source = (WEB / "inbox.js").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"localStorage|sessionStorage|indexedDB|\bcaches\b|serviceWorker|document\.cookie|writePreference"
                                    r"|clipboard|createObjectURL|location|history")
        self.assertEqual(set(re.findall(r"fetch\((\S+?),", source)), {'"/pending"'})

    def test_no_page_source_presents_silence_as_nothing_pending(self):
        for path in WEB.iterdir():
            if path.is_file():
                self.assertNotIn("nothing pending", path.read_text(encoding="utf-8").lower(), path.name)

    def test_every_code_and_key_of_the_inbox_has_its_words(self):
        table = strings_table()["en"]
        source = (WEB / "inbox.js").read_text(encoding="utf-8")
        asked = set(re.findall(r'\bt\("(inbox\.[A-Za-z.]+[a-zA-Z])"', source))
        asked |= {key + form for key in re.findall(r'\btn\("(inbox\.[A-Za-z.]+)"', source) for form in (".one", ".other")}
        asked |= {f"inbox.say.{code}" for code in ("noneReported", *view_inbox.ALWAYS_STATED)}
        asked |= {f"inbox.type.{row_type}" for row_type in view_inbox.ROW_TYPES}
        asked |= {f"inbox.host.{host}" for host in view_inbox.HOSTS_NOT_REPORTED}
        self.assertGreater(len(asked), 25)
        self.assertEqual(sorted(asked - set(table)), [])


RICH = Path(__file__).resolve().parents[1] / "specs/061-activity-viewer/vis1c/audit/fixture/rich.jsonl"


class TimelineTests(PageBehaviourCase):
    """REQ-017 / SC-017: the 2D timeline is the default view and draws what the model states."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.model = json.loads(json.dumps(build_model(parse_stream(RICH.read_bytes()))))
        cls.total = len(cls.model["elements"])
        cls.seqs = [row["seq"] for row in cls.model["table"]]

    def first(self, **config):
        return self.drive(hash="", **config)[0]

    def test_delegation_links_remain_above_the_selected_timeline_row(self):
        replay = WEB.parents[2] / "examples/view/delegation.jsonl"
        model = json.loads(json.dumps(build_model(parse_stream(replay.read_bytes()))))
        result = self.drive([{"range": 4}, {"select": 3}], hash="", model=model)[-1]
        timeline = result["timeline"]
        self.assertEqual(timeline["selectedRows"], 1)
        listbox = next(i for i, layer in enumerate(timeline["layers"]) if layer.get("role") == "listbox")
        links = next(i for i, layer in enumerate(timeline["layers"]) if layer.get("classes") == "tl-lane-links")
        self.assertGreater(links, listbox)
        self.assertGreater(timeline["layers"][links]["branches"], 0)

    def test_playback_labels_and_the_status_filter_follow_the_cursor_prefix(self):
        replay = WEB.parents[2] / "examples/view/delegation.jsonl"
        model = json.loads(json.dumps(build_model(parse_stream(replay.read_bytes()))))
        at_tool = self.drive([{"range": 4}], hash="", model=model)[-1]
        explore = next(row for row in at_tool["timeline"]["rows"] if row.startswith("Explore"))
        self.assertNotIn("finished", explore)
        self.assertIn("1 tool event", explore)
        for name in ("Plan", "Review"):  # not opened at the cursor: no state, time or outcome from later events
            row = next(row for row in at_tool["timeline"]["rows"] if row.startswith(name))
            self.assertTrue(row.endswith("not opened yet"), row)
        self.assertNotIn("finished-lane", at_tool["timeline"]["classes"])
        self.assertIn("Read at 0:06", at_tool["timeline"]["tips"])  # its interval ends at an event not shown yet
        full = self.drive([], hash="", model=model)[-1]["timeline"]["tips"]
        self.assertTrue(any(tip.startswith("Read at 0:06 ") for tip in full), full)
        running = self.drive([{"range": 4}], hash="#st=running", model=model)[-1]
        self.assertIn(4, running["rows"])  # Explore running Read: shown in the table as in the timeline
        self.assertTrue(any(row.startswith("Explore") for row in running["timeline"]["rows"]))

    def test_playback_draws_a_wait_only_once_its_starting_event_is_shown(self):
        replay = WEB.parents[2] / "examples/view/delegation.jsonl"
        events = [json.loads(line) for line in replay.read_text(encoding="utf-8").splitlines()]
        wait = next(event for event in events if event["seq"] == 7)
        wait["schemaVersion"] = "agent-braid-loom/v0.2"
        wait["data"].update(state="waiting", waitingOn="main", waitingBasis="declared")
        close = next(event for event in events if event["kind"] == "strand.close" and event["data"]["strandId"] == "explore")
        close.update(kind="strand.update", data={"state": "running", "strandId": "main", "toolName": None})  # Explore never closes
        stream = "".join(json.dumps(event) + "\n" for event in events).encode("utf-8")
        model = json.loads(json.dumps(build_model(parse_stream(stream))))
        at_four, full, back = (result["timeline"] for result in self.drive([{"range": 4}, {"range": 13}, {"range": 4}], hash="", model=model)[-3:])
        self.assertTrue(at_four["classes"].get("tether", 0) == 0 and "waiting" not in at_four["classes"], at_four["classes"])
        self.assertEqual(back["classes"], at_four["classes"])
        self.assertGreater(full["classes"].get("tether", 0), 0)
        self.assertFalse(any(tip.startswith("waiting on") or "waits on" in tip for tip in at_four["tips"]), at_four["tips"])

    def test_playback_draws_an_open_wait_at_its_start_even_when_a_later_event_ends_it(self):
        replay = WEB.parents[2] / "examples/view/delegation.jsonl"
        events = [json.loads(line) for line in replay.read_text(encoding="utf-8").splitlines()]
        wait = next(event for event in events if event["seq"] == 7)
        wait["schemaVersion"] = "agent-braid-loom/v0.2"
        wait["data"].update(state="waiting", waitingOn="main", waitingBasis="declared")
        model = json.loads(json.dumps(build_model(parse_stream("".join(json.dumps(event) + "\n" for event in events).encode("utf-8")))))
        at_seven = self.drive([{"range": 7}], hash="", model=model)[-1]["timeline"]
        self.assertEqual(at_seven["classes"].get("tether"), 1, at_seven["classes"])
        self.assertEqual(at_seven["classes"].get("waiting"), 1, at_seven["classes"])
        # mixed time: an untimed event before the wait must not move the wait off the drawn axis
        next(event for event in events if event["seq"] == 6)["at"] = {"relMs": 0, "basis": "sequence-only"}
        model = json.loads(json.dumps(build_model(parse_stream("".join(json.dumps(event) + "\n" for event in events).encode("utf-8")))))
        seven, end, back = (result["timeline"] for result in self.drive([{"range": 7}, {"range": 13}, {"range": 7}], hash="", model=model)[-3:])
        self.assertEqual(seven["classes"].get("tether"), 1, seven["classes"])
        self.assertEqual(seven["tethers"], end["tethers"])  # drawn where the full timeline draws it
        self.assertEqual(back["classes"], seven["classes"])

    def test_the_timeline_is_the_default_and_the_scene_is_not_loaded_until_asked_for(self):
        first = self.first()
        self.assertFalse(first["timeline"]["hidden"])
        self.assertTrue(first["scene"]["section"])
        self.assertEqual(first["scene"]["calls"], [])

    def test_there_is_one_row_per_agent_with_its_state_and_times_in_the_label(self):
        rows = self.first()["timeline"]["rows"]
        self.assertEqual(len(rows), len(self.model["lanes"]))
        explore = next(row for row in rows if row.startswith("Explore"))
        self.assertIn("0:08 – 0:52", explore)
        self.assertIn("44\u00a0s", explore)
        self.assertIn("finished", explore)

    def test_a_lane_without_a_close_is_not_drawn_as_finished_or_given_an_outcome(self):
        rows = self.first()["timeline"]["rows"]
        unknown = next(row for row in rows if row.startswith("Edit ROADMAP"))
        self.assertNotIn("finished", unknown)
        self.assertIn("not observed", unknown)

    def test_every_compression_is_a_labelled_break(self):
        classes = self.first()["timeline"]["classes"]
        self.assertEqual(classes["tl-break"], len(self.model["axis"]["compressions"]))
        self.assertEqual(classes["tl-zigzag"], len(self.model["axis"]["compressions"]))

    def test_the_predicted_conflict_is_drawn_with_its_word_and_no_observed_collision_exists(self):
        timeline = self.first()["timeline"]
        self.assertEqual(timeline["classes"]["cls-predicted"], 1)
        self.assertEqual(timeline["classes"]["tl-cross-word"], 1)
        self.assertFalse(any("observed collision" in label.lower() for label in timeline["legend"]))
        self.assertTrue(any(label.strip().startswith("possible conflict") for label in timeline["legend"]))

    def test_selecting_an_agent_shows_it_in_the_detail_panel_and_the_hash_follows(self):
        results = self.drive([{"row": 1}], hash="")
        self.assertIn("Explore", results[1]["evidence"])
        self.assertIn("Agent", results[1]["evidence"])

    def test_a_legend_chip_filters_the_markers_in_the_timeline_and_the_table_and_is_pressed(self):
        results = self.drive([{"chip": "conflict"}], hash="")
        before, after = results[0], results[1]
        self.assertEqual(after["pressed"], ["conflict"])
        self.assertEqual(after["timeline"]["classes"]["cls-predicted"], 1)
        self.assertNotIn("cls-independent-candidate", after["timeline"]["classes"])
        self.assertLess(len(after["rows"]), len(before["rows"]))
        crossings = {e["seq"] for e in self.model["elements"] if e["element"] == "crossing" and e["classification"] != "conflicting"}
        self.assertFalse(crossings & set(after["rows"]))
        self.assertTrue(any("kd=conflict" in url for url in after["hashes"]))

    def test_selecting_an_agent_is_written_to_the_hash_and_marks_its_row(self):
        results = self.drive([{"row": 1}], hash="")
        self.assertTrue(any("sel=" in url for url in results[1]["hashes"]))
        self.assertEqual(results[1]["timeline"]["selectedRows"], 1)

    def test_switching_to_the_map_and_back_builds_the_scene_once_and_swaps_the_sections(self):
        results = self.drive([{"view": "map3d"}, {"view": "timeline"}], hash="")
        self.assertEqual((results[0]["timeline"]["hidden"], results[0]["scene"]["section"]), (False, True))
        self.assertEqual((results[1]["timeline"]["hidden"], results[1]["scene"]["section"]), (True, False))
        self.assertTrue(results[1]["scene"]["calls"])
        self.assertEqual((results[2]["timeline"]["hidden"], results[2]["scene"]["section"]), (False, True))
        self.assertTrue(any("v=map3d" in url for url in results[1]["hashes"]))

    def test_the_playback_position_limits_what_is_drawn(self):
        results = self.drive([{"click": "pb-start"}], hash="")
        self.assertEqual(results[0]["timeline"]["classes"].get("thread", 0) > 0, True)
        self.assertNotIn("thread", results[1]["timeline"]["classes"])

    def test_choosing_the_map_in_the_hash_builds_the_scene_and_not_the_timeline(self):
        first = self.drive(hash="#v=map3d")[0]
        self.assertTrue(first["timeline"]["hidden"])
        self.assertFalse(first["scene"]["section"])
        self.assertTrue(first["scene"]["calls"])
        self.assertEqual(first["timeline"]["classes"], {})


class LanguageTests(PageBehaviourCase):
    """OD-V1: the page language follows the browser or desktop-app locale, then the server hint, then English."""

    def test_english_is_the_fallback_when_nothing_is_supported(self):
        final = self.drive(languages=["de-DE"])[0]
        self.assertEqual(final["count"], f"{self.total} of {self.total}")

    def test_a_spanish_browser_gets_spanish(self):
        final = self.drive(languages=["es-ES", "en"])[0]
        self.assertEqual(final["count"], f"{self.total} de {self.total}")
        self.assertIn("Selecciona un evento", final["evidence"])

    def test_the_server_hint_is_used_when_the_browser_offers_no_supported_language(self):
        self.assertEqual(self.drive(languages=["fr"], hint="es")[0]["count"], f"{self.total} de {self.total}")

    def test_the_boundary_badge_follows_the_model_and_a_true_value_is_marked(self):
        first = self.drive()[0]
        self.assertEqual(first["authorization"], ["executionAuthorization: false", "badge"])
        self.model = {**self.model, "executionAuthorization": True}
        try:
            self.assertEqual(self.drive()[0]["authorization"], ["executionAuthorization: true", "badge mark unverified"])
        finally:
            self.model = {**self.model, "executionAuthorization": False}


class SseResumeTests(PageBehaviourCase):
    def test_a_reconnect_sends_the_last_event_id_and_data_blocks_refresh_the_snapshot(self):
        final = self.drive([{"wait": 150}], [{"status": 200, "chunks": [block(5), block(7)]}, HANG])[-1]
        self.assertEqual(final["events"][0], {"Accept": "text/event-stream"})
        self.assertEqual(final["events"][1], {"Accept": "text/event-stream", "Last-Event-ID": "7"})
        self.assertEqual(final["connection"], "live")
        self.assertGreaterEqual(final["snapshots"], 2)

    def test_a_block_split_across_chunks_with_crlf_line_ends_is_read_whole(self):
        final = self.drive([{"wait": 150}], [{"status": 200, "chunks": ["id: 1", "2\r\ndata: changed\r", "\n\r\n"]}, HANG])[-1]
        self.assertEqual(final["events"][1]["Last-Event-ID"], "12")

    def test_a_crlf_pair_split_between_chunks_is_read_as_one_line_end(self):
        final = self.drive([{"wait": 150}], [{"status": 200, "chunks": ["id: 9\r\n\r", "\ndata: changed\r\n\r\n"]}, HANG])[-1]
        self.assertEqual(final["events"][1]["Last-Event-ID"], "9")

    def test_a_non_numeric_negative_or_oversized_id_never_replaces_the_resume_point(self):
        chunks = [block(3), block("abc"), block("12345678901234567"), block("-4")]
        final = self.drive([{"wait": 150}], [{"status": 200, "chunks": chunks}, HANG])[-1]
        self.assertEqual(final["events"][1]["Last-Event-ID"], "3")

    def test_a_comment_block_adds_no_refresh_and_no_resume_point(self):
        final = self.drive([{"wait": 100}], [{"status": 200, "chunks": [": keep-alive\n\n"], "hang": True}])[-1]
        self.assertEqual(final["snapshots"], 2)  # the first load and the one on connecting
        self.assertEqual(final["events"], [{"Accept": "text/event-stream"}])

    def test_a_failed_stream_is_retried_and_without_an_id_sends_no_resume_point(self):
        final = self.drive([{"wait": 150}], [{"status": 500}, HANG])[-1]
        self.assertEqual(final["events"], [{"Accept": "text/event-stream"}] * 2)
        self.assertEqual(final["connection"], "live")

    def test_a_closed_session_stops_following_and_is_not_retried(self):
        final = self.drive([{"wait": 150}], [{"status": 404}])[-1]
        self.assertEqual(final["connection"], "not open")
        self.assertEqual(len(final["events"]), 1)


class EvidencePanelTests(PageBehaviourCase):
    def pick(self, with_reference):
        elements = [e for e in self.model["elements"] if bool(e.get("evidenceRef")) is with_reference]
        self.assertTrue(elements)
        return elements[0]

    def test_with_nothing_selected_the_panel_asks_for_a_selection(self):
        self.assertIn("Select an event", self.drive()[0]["evidence"])

    def test_a_selected_event_shows_its_kind_class_verification_and_evidence_path_and_hash(self):
        element = self.pick(True)
        panel = self.drive([{"select": element["seq"]}])[1]["evidence"]
        self.assertIn(f"Event {element['seq']} · {element['kind']}", panel)
        self.assertIn(element["evidenceRef"]["path"], panel)
        self.assertIn(element["evidenceRef"]["sha256"], panel)
        self.assertIn("not a guarantee and not a safety ordering", panel)
        self.assertIn(element["verification"], panel)

    def test_an_event_without_an_artifact_says_there_is_none(self):
        element = self.pick(False)
        panel = self.drive([{"select": element["seq"]}])[1]["evidence"]
        self.assertIn("None: the event is host-reported or derived by the viewer", panel)

    def test_selecting_another_event_replaces_the_panel_and_tells_the_scene(self):
        first, second = self.seqs[0], self.seqs[1]
        results = self.drive([{"select": first}, {"select": second}])
        self.assertIn(f"Event {first} ", results[1]["evidence"])
        self.assertIn(f"Event {second} ", results[2]["evidence"])
        self.assertNotIn(f"Event {first} ", results[2]["evidence"])
        self.assertEqual(results[2]["scene"]["selected"][-1], second)


class SceneFallbackTests(PageBehaviourCase):
    def test_a_working_scene_is_shown_without_a_failure_note(self):
        final = self.drive()[-1]
        self.assertFalse(final["scene"]["section"])
        self.assertFalse(final["scene"]["legend"])
        self.assertNotIn("not available", final["scene"]["note"])

    def test_a_browser_without_webgl2_keeps_the_table_and_says_why(self):
        final = self.drive(noWebgl=True)[-1]
        self.assertIn("The 3D scene is not available: this browser has no WebGL2.", final["scene"]["note"])
        self.assertIn("The table below shows the same events", final["scene"]["note"])
        self.assertTrue(final["scene"]["box"])
        self.assertTrue(final["scene"]["legend"])
        self.assertEqual(final["rows"], self.seqs)

    def test_scene_code_that_cannot_be_loaded_keeps_the_table_and_says_why(self):
        final = self.drive(variant="missing-scene.mjs")[-1]
        self.assertIn("its code could not be loaded or was refused", final["scene"]["note"])
        self.assertTrue(final["scene"]["box"])
        self.assertEqual(final["rows"], self.seqs)

    def test_a_scene_that_throws_on_start_keeps_the_table_and_says_why(self):
        final = self.drive(variant="scene-throws.mjs")[-1]
        self.assertIn("WebGL2 could not be started", final["scene"]["note"])
        self.assertEqual(final["rows"], self.seqs)

    def test_a_scene_that_reports_itself_unavailable_later_falls_back_and_playback_still_works(self):
        results = self.drive([{"unavailable": "the GPU context was lost."}, {"click": "pb-start"}, {"click": "pb-forward"}])
        self.assertIn("The 3D scene is not available: the GPU context was lost.", results[1]["scene"]["note"])
        self.assertTrue(results[1]["scene"]["box"])
        self.assertEqual(results[3]["rows"], self.seqs[:1])


if __name__ == "__main__":
    unittest.main()


UNTIMED_REPORT = Path(__file__).resolve().parent / "fixtures/view/artifacts/analysis-file-edits-conflict.json"
MIXED_REPORT = Path(__file__).resolve().parent / "fixtures/view/artifacts/analysis-mixed.json"


def untimed_model(*reports):
    """The model of analysis reports as the watcher reads them: every event is `sequence-only`."""
    from agent_braid.view_adapters import events_from_analysis
    events = []
    for index, report in enumerate(reports):
        events += events_from_analysis(report.read_bytes(), path=f"r{index}/analysis.json", seq_start=len(events) + 1)
    return json.loads(json.dumps(build_model(events)))


class UntimedTimelineTests(PageBehaviourCase):
    """Real-use bug 2026-11-04: analysis reports state no time, and the 2D timeline drew no bar and no marker."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.untimed = untimed_model(UNTIMED_REPORT, MIXED_REPORT)

    def plan_elements(self, path):
        return [e for e in self.untimed["elements"] if (e.get("evidenceRef") or {}).get("path") == path]

    def test_untimed_reports_go_to_the_plan_map_and_never_to_the_live_loom(self):
        # VIS.1d (REQ-025): plans state no time, so they are drawn as a plan map and the loom keeps a real time axis.
        first = self.drive(hash="", model=self.untimed)[0]
        self.assertEqual(first["timeline"]["rows"], [])
        self.assertNotIn("thread", first["timeline"]["classes"])
        self.assertIn("No live sessions", first["timeline"]["empty"])
        newest = self.plan_elements("r1/analysis.json")
        strands = {e["lanes"][0] for e in newest if e["element"] == "strand"}
        crossings = [e for e in newest if e["element"] == "crossing"]
        plan = first["plan"]["classes"]
        self.assertEqual(plan.get("pm-node"), len(strands))
        self.assertEqual(plan.get("pm-edge"), len(crossings))
        self.assertEqual(plan.get("pm-ring", 0), sum(e["classification"] == "conflicting" for e in crossings))
        self.assertNotIn("ms", " ".join(first["plan"]["nodes"]))  # a plan states no duration

    def test_selecting_a_collision_opens_its_plan_and_highlights_both_endpoints(self):
        older = self.plan_elements("r0/analysis.json")
        crossing = next(e for e in older if e["element"] == "crossing")
        operation = next(e for e in older if e["element"] == "strand")
        first, selected, cleared = self.drive(
            [{"collision": "edit-readme-intro"}, {"select": operation["seq"]}], hash="", model=self.untimed,
        )
        self.assertNotEqual(first["plan"]["title"], selected["plan"]["title"])
        self.assertCountEqual(selected["plan"]["endpoints"], ["edit-readme", "edit-readme-intro"])
        self.assertEqual(selected["plan"]["selectedConnectors"], 1)
        self.assertIn(f'Event {crossing["seq"]} · crossing.classified', selected["evidence"])
        self.assertEqual(cleared["plan"]["endpoints"], [])
        self.assertEqual(cleared["plan"]["selectedConnectors"], 0)

    def test_the_plan_uses_available_width_and_keeps_a_readable_minimum(self):
        narrow, wide, narrow_again = self.drive(
            [{"resizePlan": 1000}, {"resizePlan": 320}], hash="", planWidth=320, model=self.untimed,
        )
        self.assertGreater(narrow["plan"]["width"], 320)
        self.assertGreaterEqual(wide["plan"]["width"], 998)
        self.assertLessEqual(wide["plan"]["width"], 1000)
        self.assertEqual(narrow["plan"]["width"], narrow_again["plan"]["width"])
        self.assertEqual(narrow["plan"]["nodes"], wide["plan"]["nodes"])

    def test_a_plan_with_a_generated_id_is_named_by_its_operations_not_the_id(self):
        # Owner feedback 2026-11-05: the plan selector showed report UUIDs instead of names.
        from agent_braid.view_adapters import events_from_analysis
        folder = "analysis-20261105T101000Z-3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f"
        events = events_from_analysis(UNTIMED_REPORT.read_bytes(), path=folder + "/analysis.json", seq_start=1)
        model = json.loads(json.dumps(build_model(events)))
        title = self.drive(hash="", model=model)[0]["plan"]["title"]
        self.assertNotIn("3f2a9c1e", title)
        self.assertNotIn("7b4d", title)
        self.assertRegex(title, r"\+|“.+”")

    def test_the_empty_loom_is_translated(self):
        first = self.drive(hash="", model=self.untimed, languages=["es-ES"])[0]
        self.assertIn("No hay sesiones en directo", first["timeline"]["empty"])

    def test_the_now_line_counts_predicted_collisions_and_shows_no_collided_tile(self):
        first = self.drive(hash="", model=self.untimed)[0]
        conflicts = sum(e["element"] == "crossing" and e["classification"] == "conflicting" for e in self.untimed["elements"])
        self.assertIn("none observed", first["now"])
        self.assertIn(str(conflicts) + " possible collision", first["now"])
        self.assertNotIn("Collided", first["now"])

    def test_the_map_gets_the_sequence_placement_instead_of_one_slice(self):
        results = self.drive([{"view": "map3d"}], hash="", model=self.untimed)
        self.assertEqual(results[1]["scene"]["distinctX"], len(self.untimed["elements"]))

    def test_a_timed_model_keeps_the_time_axis_and_no_notice(self):
        first = self.drive(hash="")[0]
        self.assertNotIn("tl-axis-label", first["timeline"]["classes"])
        self.assertFalse(first["timeline"]["note"].startswith("No timestamps"))
