// SPDX-License-Identifier: AGPL-3.0-only
// The pending-attention panel: which agents wait for a person (SPEC-061 inbox amendment, REQ-038 to REQ-043).
//
// It reads /pending every few seconds and shows its rows, oldest first. It only notifies: a row is never a control,
// and an answer or an approval is given in the host session the row names. The data stays in the variables below;
// nothing here writes to browser storage or puts them in a URL. The text of a question goes as soon as an answer of the viewer is missing. Question text appears in its row and nowhere else:
// not in the page title, not in the announcement and not in a system notification.
//
// With no row the panel stays, in a compact form: it says that nothing reported is waiting, or that no session has
// reported yet, and what the inbox cannot see, so an empty inbox is never presented as proof that no agent waits.
// Until a server answers /pending the panel is hidden and nothing on the page changes.

import { ask, sessionOver } from "./session.js";
import { formatDuration } from "./state.js";

const POLL_MS = 5000;
const MAX_POLL_MS = 60000;
const ANSWER_MS = 10000; // the viewer itself ends a request after this time
const MAX_SESSIONS_LISTED = 8;
const NOTIFICATION_TAG = "agent-braid-inbox"; // one notice at a time: a new one replaces the last

// `h`, `$`, `t` and `tn` are the page's own helpers; `sessionLabel(id)` names a session as the loom does and
// `onCount(n)` receives the number of pending rows, for the page title and the "Waiting" tile.
export function createInbox({ h, $, t, tn, sessionLabel, onCount }) {
  let inbox = null; // the last document /pending answered
  let stale = false;
  let notifying = false;
  let refused = false;
  let drawn = "";
  let times = [];

  function countText() {
    const pending = inbox.rows.filter((row) => row.state === "pending").length;
    const unconfirmed = inbox.rows.length - pending;
    return tn("inbox.pending", pending) + (unconfirmed ? " · " + tn("inbox.unconfirmed", unconfirmed) : "");
  }

  function limits() {
    const sessions = inbox.sessionsWithoutInbox;
    const lines = inbox.statements.map((code) => t("inbox.say." + code));
    lines.push(...sessions.slice(0, MAX_SESSIONS_LISTED).map((id) => t("inbox.noConnection", { session: sessionLabel(id) })));
    if (sessions.length > MAX_SESSIONS_LISTED) lines.push(tn("inbox.noConnectionMore", sessions.length - MAX_SESSIONS_LISTED));
    if (inbox.sessionsNotTracked) lines.push(t("inbox.sessionsNotTracked"));
    lines.push(...inbox.notObservedRowTypes.map((type) => t("inbox.notObserved", { type: t("inbox.type." + type), version: inbox.observedHostVersion })));
    lines.push(...inbox.hostsNotReported.map((host) => t("inbox.hostAbsent", { host: t("inbox.host." + host) })));
    lines.push(t(inbox.questionText ? "inbox.textOn" : "inbox.textOff"));
    if (inbox.notHeld) lines.push(tn("inbox.notHeld", inbox.notHeld, { limit: inbox.maxRows }));
    if (inbox.refused) lines.push(tn("inbox.refused", inbox.refused));
    return lines;
  }

  function rowNode(row) {
    const time = h("span", { class: "inbox-time" });
    times.push(time);
    return h("li", { class: "inbox-row", "data-state": row.state },
      h("div", { class: "inbox-facts" },
        h("strong", null, t("inbox.type." + row.type)), " ",
        row.toolName ? [h("span", { class: "inbox-tool" }, row.toolName), " "] : null,
        h("span", null, sessionLabel(row.sessionId)), " ", time, " ",
        row.state === "unconfirmed" ? h("span", { class: "mark uncertain inbox-mark" }, t("inbox.notConfirmed")) : null),
      // An agent wrote it: a fixed line says so, and no translation service of the browser gets it.
      row.text ? h("p", { class: "inbox-where" }, t("inbox.agentAsks")) : null,
      row.text ? h("p", { class: "inbox-text", translate: "no" }, row.text) : null,
      row.textNotKept ? h("p", { class: "inbox-where" }, t("inbox.textNotKept")) : null,
      h("p", { class: "inbox-where" }, row.branch ? t("inbox.where", { branch: row.branch }) : t("inbox.whereUnknown")));
  }

  function render() {
    const notify = $("inbox-notify");
    notify.hidden = typeof Notification !== "function";
    notify.disabled = sessionOver() !== null; // a page that has ended reads nothing, so it could give no notice
    if (notify.disabled) notifying = false;
    notify.setAttribute("aria-pressed", notifying ? "true" : "false");
    const note = stale ? "inbox.stale" : refused ? "inbox.notifyRefused" : null;
    $("inbox-note").hidden = note === null;
    $("inbox-note").textContent = note === null ? "" : t(note);
    $("inbox").hidden = inbox === null;
    $("inbox-help").hidden = inbox === null;
    if (inbox === null) return;
    const empty = inbox.rows.length === 0;
    const none = empty ? t(inbox.reported ? "inbox.noneWaiting" : "inbox.say.noneReported") : "";
    $("inbox").setAttribute("data-empty", empty ? "true" : "false");
    $("inbox-rows").hidden = empty;
    $("inbox-empty").hidden = !empty;
    $("inbox-empty").textContent = none;
    const lines = limits();
    // Rebuilt only when something other than the waiting time changed, so a selection in the text survives a poll.
    const facts = JSON.stringify([inbox.rows.map((row) => ({ ...row, waitingMs: 0, label: sessionLabel(row.sessionId) })), lines]);
    if (facts !== drawn) {
      drawn = facts;
      times = [];
      $("inbox-rows").replaceChildren(...inbox.rows.map(rowNode));
      $("inbox-help-say").replaceChildren(...lines.map((line) => h("li", null, line)));
      $("inbox-say").replaceChildren(...lines.filter((line) => line !== none).map((line) => h("li", null, line))); // said once
    }
    inbox.rows.forEach((row, index) => { times[index].textContent = t("inbox.waiting", { time: formatDuration(row.waitingMs) }); });
    $("inbox-count").textContent = empty ? "" : countText();
    // The live region sits outside the panel and changes only with the counts, so a screen reader hears each change once.
    // A page that opens with no row announces nothing.
    const announced = $("inbox-announce").textContent;
    const announcement = empty && !announced ? "" : t("inbox.title") + ": " + (empty ? none : countText());
    if (announced !== announcement) $("inbox-announce").textContent = announcement;
  }

  function update(next) {
    if (!next || !Array.isArray(next.rows)) throw new Error("not an inbox document");
    const known = new Set(inbox === null ? [] : inbox.rows.map((row) => row.id));
    const pending = next.rows.filter((row) => row.state === "pending");
    const added = pending.filter((row) => !known.has(row.id));
    inbox = next;
    stale = false;
    render();
    onCount(pending.length);
    if (notifying && added.length) {
      const types = [...new Set(added.map((row) => t("inbox.type." + row.type)))];
      const body = types.join(", ") + " · " + tn("inbox.pending", pending.length);
      try {
        new Notification(t("inbox.notifyTitle"), { body, tag: NOTIFICATION_TAG });
      } catch (error) { // some browsers have the constructor and refuse it on a page: the read itself did not fail
        notifying = false;
        refused = true;
        render();
      }
    }
  }

  async function toggleNotifications() {
    if (sessionOver()) return;
    refused = false;
    if (notifying) notifying = false;
    else {
      try {
        notifying = await Notification.requestPermission() === "granted";
      } catch (error) {
        notifying = false;
      }
      refused = !notifying;
    }
    render();
  }

  // The page has the text only while the viewer has it. A viewer that does not answer may have stopped.
  function lose() {
    stale = inbox !== null;
    if (inbox !== null) inbox = { ...inbox, rows: inbox.rows.map(({ text, ...row }) => row) };
    render();
  }

  async function follow() {
    let delay = POLL_MS;
    for (;;) {
      try {
        const response = await ask("/pending", { signal: AbortSignal.timeout(ANSWER_MS) });
        if (response.status === 404) { // no inbox on this server: asking again cannot help
          lose();
          return;
        }
        if (!response.ok) throw new Error("status " + response.status);
        const next = await response.json();
        if (sessionOver()) throw new Error("this page has ended"); // meanwhile: its end does not stop a request with a limit of its own
        update(next);
        delay = POLL_MS;
      } catch (error) {
        lose();
        if (sessionOver()) return;
        delay = Math.min(delay * 2, MAX_POLL_MS);
      }
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }

  $("inbox-notify").addEventListener("click", toggleNotifications);
  return { follow, render, lose };
}
