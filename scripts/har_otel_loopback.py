#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T013 (REQ-006 / SC-007, REQ-014 / SC-015): loopback OTLP receipt.

Standard-library listeners bound to ``127.0.0.1`` on an ephemeral port, in this process only:
nothing leaves the machine. A listener records attribute NAMES, counts, content type and
status, and span ids only to count duplicates; it never keeps or prints a span value, name,
time or body. One mode withholds the acknowledgement (it reads the body, then closes the
connection with no response), which is the receiver that stores a body without acknowledging it.
The sender is the existing export path, ``harness_otel_export.export``.

    python3 scripts/har_otel_loopback.py [--base-commit SHA]
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import harness_otel as otel  # noqa: E402
from agent_braid.harness_otel_export import export  # noqa: E402
from agent_braid.harness_otel_store import ExportStopped, SpanStore, StoreError  # noqa: E402
from scripts import har_otel_h1  # noqa: E402

MODES = ("ack", "withhold", "refuse", "redirect")


class Receiver:
    """A loopback OTLP listener that keeps names and counts, never values."""

    def __init__(self, mode: str = "ack"):
        if mode not in MODES:
            raise ValueError(mode)
        self.mode = mode
        self.requests = 0
        self.statuses: list[int | None] = []
        self.content_types: set[str] = set()
        self.resource_attribute_names: set[str] = set()
        self.span_attribute_names: set[str] = set()
        self.span_ids_seen = 0
        self._span_ids: set[str] = set()
        self.bodies_stored = 0
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:  # silent: nothing printed
                pass

            def do_POST(self) -> None:  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                receiver._take(body, self.headers.get("Content-Type", ""))
                if receiver.mode == "withhold":
                    self.close_connection = True
                    receiver.statuses.append(None)
                    return  # body stored, no acknowledgement
                status = {"ack": 200, "refuse": 503, "redirect": 307}[receiver.mode]
                receiver.statuses.append(status)
                self.send_response(status)
                if status == 307:
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def _take(self, body: bytes, content_type: str) -> None:
        self.requests += 1
        self.content_types.add(content_type)
        self.bodies_stored += self.mode == "withhold"
        document = json.loads(body)
        for group in document["resourceSpans"]:
            self.resource_attribute_names.update(a["key"] for a in group["resource"]["attributes"])
            for scope in group["scopeSpans"]:
                for span in scope["spans"]:
                    self.span_attribute_names.update(a["key"] for a in span["attributes"])
                    self.span_ids_seen += 1
                    self._span_ids.add(span["spanId"])

    @property
    def duplicate_span_ids(self) -> int:
        return self.span_ids_seen - len(self._span_ids)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/v1/traces"

    def __enter__(self) -> "Receiver":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def summary(self) -> dict:
        return {"mode": self.mode, "requests": self.requests, "statuses": list(self.statuses),
                "contentTypes": sorted(self.content_types),
                "resourceAttributeNames": sorted(self.resource_attribute_names),
                "spanAttributeNames": sorted(self.span_attribute_names),
                "spanIdsReceived": self.span_ids_seen, "distinctSpanIds": len(self._span_ids),
                "duplicateSpanIds": self.duplicate_span_ids, "bodiesStored": self.bodies_stored}


def _fixture_bytes() -> bytes:
    fixtures = har_otel_h1.synthetic_fixtures()
    kwargs = {k: fixtures[k] for k in ("journal_attempts", "evaluations", "trials")}
    return otel.convert(service_version=har_otel_h1.SERVICE_VERSION, **kwargs)[0]


def _export(url: str, store: SpanStore) -> dict:
    try:
        return {"outcome": "ok", **export(url, store)["export"]}
    except ExportStopped as exc:
        return {"outcome": "stopped", "reason": exc.reason, **exc.counts}
    except StoreError as exc:
        return {"outcome": "refused", "reason": exc.reason}


def _pending(store: SpanStore) -> int:
    return store.summary()["pendingExportFiles"]


def receipt() -> dict:
    """Run the receipt procedure; returns counts and names only."""
    steps: dict[str, Any] = {}
    data = _fixture_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        store = SpanStore(Path(tmp) / "spans")
        store.write(data)
        steps["fileBytes"] = len(data)
        steps["spansInFile"] = sum(len(s["spans"]) for g in json.loads(data)["resourceSpans"]
                                   for s in g["scopeSpans"])

        with Receiver("ack") as listener:
            steps["deriveOnlySendsNothing"] = {"requests": listener.requests, "pending": _pending(store)}
            first = _export(listener.url, store)
            second = _export(listener.url, store)
            steps["ackExport"] = {"firstPass": first, "secondPass": second, "pending": _pending(store),
                                  "receiver": listener.summary()}

        with tempfile.TemporaryDirectory() as tmp2:
            store2 = SpanStore(Path(tmp2) / "spans")
            store2.write(data)
            with Receiver("withhold") as withheld:
                attempts = [_export(withheld.url, store2) for _ in range(2)]
                steps["withheldAcknowledgement"] = {"attempts": attempts, "pending": _pending(store2),
                                                    "receiver": withheld.summary()}
            with Receiver("ack") as later:
                retry = _export(later.url, store2)
                steps["retryAfterWithheld"] = {"pass": retry, "pending": _pending(store2),
                                               "receiver": later.summary(),
                                               "sameSpanIdsAsWithheld": sorted(later._span_ids)
                                               == sorted(withheld._span_ids)}

        for mode in ("refuse", "redirect"):
            with tempfile.TemporaryDirectory() as tmp3:
                store3 = SpanStore(Path(tmp3) / "spans")
                store3.write(data)
                with Receiver(mode) as other:
                    result = _export(other.url, store3)
                    steps[f"{mode}Listener"] = {"pass": result, "pending": _pending(store3),
                                                "receiver": other.summary()}

        with tempfile.TemporaryDirectory() as tmp4:
            store4 = SpanStore(Path(tmp4) / "spans")
            store4.write(data)
            with Receiver("ack") as bystander:
                name_url = bystander.url.replace("127.0.0.1", "localhost")
                steps["hostNameRefused"] = {"pass": _export(name_url, store4), "pending": _pending(store4),
                                            "receiverRequests": bystander.requests}
    return steps


def evidence(base_commit: str) -> dict:
    steps = receipt()
    artifacts = [Path("scripts/har_otel_loopback.py"), Path("agent_braid/harness_otel_export.py"),
                 Path("tests/test_har_otel_loopback.py")]
    return {
        "artifacts": [{"path": str(p), "sha256": sha256((ROOT / p).read_bytes()).hexdigest()}
                      for p in artifacts],
        "baseCommit": base_commit,
        "command": "python3 scripts/har_otel_loopback.py --base-commit " + base_commit,
        "executionAuthorization": False, "format": "braid-har-task-evidence/v0.1",
        "limits": [
            "Standard-library listeners bound to 127.0.0.1 in this process; nothing leaves the machine.",
            "Listeners keep attribute names and counts; span ids are held only to count duplicates; "
            "no span value, name, time or body is kept or printed.",
            "The span file is derived from synthetic test fixtures, not from committed SPEC-048/049 records.",
            "A 2xx is the success marker; an OTLP partial-success body is not parsed in v0.1.",
        ],
        "steps": steps, "task": "T013"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-commit", default=None)
    args = parser.parse_args(argv)
    commit = args.base_commit or subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=True,
                                                capture_output=True, text=True).stdout.strip()
    print(json.dumps(evidence(commit), indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
