// SPDX-License-Identifier: AGPL-3.0-only
// The two keys of this tab, and the only way in which the page asks the viewer for something.
//
// The view key is what the page must send, beside the cookie, to read what the viewer observed: a browser sends the cookie of
// 127.0.0.1 to every port, so another local web server can receive it. The answer key is for the other direction. When the
// viewer has stopped, any program can take its port and answer a page that is still open. The page never sends the answer key,
// so only the viewer that opened the page can put it in a header of its answers, and nothing of any other answer is used.
//
// Both are only in the answer to the open link. This file takes them out of the page and the used code out of the address, and
// keeps them for the tab in sessionStorage, which belongs to one origin with its port, so that a reload works. A new tab has
// none: it needs a new link from `agent-braid view open`. They are worth nothing once the viewer has stopped.

const VIEW = { element: "view-key", header: "Agent-Braid-View-Key", stored: "agent-braid-view.key" };
const ANSWER = { element: "answer-key", header: "Agent-Braid-Answer-Key", stored: "agent-braid-view.answer" };

let viewKey = null;
let answerKey = null;
let over = null; // once this page asks no more: "notOpen" without its keys, "ended" after an answer without the answer key
let tell = () => {};
const requests = new AbortController();

function take({ element, stored }) {
  const place = document.querySelector(`meta[name="${element}"]`);
  const given = (place && place.getAttribute("content")) || null;
  if (given) place.setAttribute("content", "");
  try {
    if (given) sessionStorage.setItem(stored, given);
    return given || sessionStorage.getItem(stored);
  } catch (error) { // storage is blocked: the key lives until the next reload
    return given;
  }
}

function finish(reason) {
  over = reason;
  requests.abort(); // what is still open, such as the event stream, ends too
  tell();
}

// Called once, before anything else reads the address or asks the server. `whenOver` is called once, when the page asks no more.
export function openSession(whenOver) {
  tell = whenOver;
  viewKey = take(VIEW);
  answerKey = take(ANSWER);
  if (location.pathname !== "/") history.replaceState(null, "", "/" + location.hash);
  if (!viewKey || !answerKey) finish("notOpen");
}

// Why this page asks no more, or null while it does.
export function sessionOver() {
  return over;
}

// `fetch` for everything that the page asks. It gives only answers of the viewer that opened this page; it fails for any other
// one, which also ends the page for good. The one exception is 503, which a viewer with too many connections answers before it
// has read the request: like no answer at all, it is not used and the caller may ask again. The end of the page stops what is still
// open. A caller that gives its own `signal` looks at `sessionOver` before it uses the answer.
export async function ask(path, options = {}) {
  if (over) throw new Error("this page has ended");
  const response = await fetch(path, { cache: "no-store", credentials: "same-origin", signal: requests.signal, ...options,
    headers: { ...options.headers, [VIEW.header]: viewKey } });
  if (response.headers.get(ANSWER.header) === answerKey) return response;
  if (response.status !== 503) finish("ended");
  throw new Error("not an answer of the viewer that opened this page");
}
