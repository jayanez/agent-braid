# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T021 (S080-D2, cache-write tier): what the installed Codex binary sends, seen by a loopback stub. No model, no spend.

    python -m scripts.beta_host_launch --ledger <ledger> --purpose other --route api --worst-case-eur 0.000001 -- \\
        scripts.spec080_codex_offline_check --codex-bin <native binary> --work-dir <directory> --output <record.json>

The placeholder key is a credential for the ledger, so its sessions count on the api route, at the smallest amount.

It runs ``codex exec`` and ``codex exec resume`` with the driver's own ``RealSession`` (same flags, environment builder and
sandbox profile), a temporary home and a placeholder key. The sandbox profile gets extra rules that deny every outbound
connection except the port of the stub. ``probe_network`` proves the denial before the first start of the binary and again after
the last one; if it does not hold, the binary is not started. This file is not part of the driver (``DRIVER_FILES``).

Variants: the provider is reached at its own address through a loopback proxy that ends TLS with a throwaway certificate
(``proxy-*``: the command line is exactly the driver's and no configuration is written), or at a loopback base address set in the
temporary ``config.toml`` (``base-*``). The WebSocket is served (``*-ws``) or refused, so that Codex falls back to HTTPS (``*-http``).

The answers and token counts are invented. They show request fields and accounting, never a price.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from agent_braid.lightning_hosts import HostConfig, Profile, real_home, run_process
from scripts import spec069_native_runs as n69
from scripts import spec080_heldout_runs as driver
from scripts.beta_host_launch import require
from scripts.spec080_codex_sandbox import CodexSandbox, codex_protected

MODEL = "gpt-6.2-sol"
PLACEHOLDER_KEY = "placeholder-not-a-key"
PROVIDER = "api.openai.com"
# Other names that Codex asks the proxy for. They are answered here too (404), so that a model request to one of them is seen.
OTHER_HOSTS = ("chatgpt.com", "ab.chatgpt.com", "github.com", "api.github.com")
VARIANTS = ("proxy-ws", "proxy-http", "base-ws", "base-http")
CELL = "const r = await tools.exec_command({cmd: 'pwd'}); text(r.output);"
CACHE_KEY = re.compile(r"cache|ttl|retention", re.I)
# Searched in the raw request bytes as well, so that a field in an unexpected place is still found.
CACHE_WORDS = ("prompt_cache_options", "prompt_cache_breakpoint", "prompt_cache_retention", "cache_control", '"ttl"', '"12h"', '"30m"',
               '"24h"')
SPLIT_KEYS = ("cache_write_tokens_details", "ttl_30m_tokens", "ttl_12h_tokens")
# Services that could open a connection for the process, outside its own sandbox.
NETWORK_MACH = ("com.apple.nsurlsessiond", "com.apple.dnssd.service", "com.apple.trustd", "com.apple.trustd.agent")


def usage(total: int, cached: int, short: int, long: int, output: int) -> dict:
    """A usage object in the shape of the provider's prompt-caching page, with the cache writes split by lifetime."""
    return {"input_tokens": total, "output_tokens": output, "total_tokens": total + output,
            "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": short + long,
                                     "cache_write_tokens_details": {"ttl_30m_tokens": short, "ttl_12h_tokens": long}},
            "output_tokens_details": {"reasoning_tokens": 0}}


WARM_UP = usage(9110, 0, 7517, 1253, 0)
ANSWERS = (  # the first turn takes two answers, the resumed turn one; unusual numbers, so that a copy is found by value
    {"turn": "first", "cell": True, "usage": usage(40100, 10000, 20693, 8307, 41)},
    {"turn": "first", "cell": False, "usage": usage(61000, 40000, 13711, 5289, 61)},
    {"turn": "resumed", "cell": False, "usage": usage(73000, 50000, 11903, 5097, 53)})


def split_values() -> list[int]:
    return [value for d in written() for value in d["cache_write_tokens_details"].values()]


def written() -> list[dict]:
    return [u["input_tokens_details"] for u in [WARM_UP, *(a["usage"] for a in ANSWERS)]]


def cache_paths(value: Any, path: str = "") -> set[str]:
    """Every key in a JSON body whose name speaks of a cache, a ttl or a retention, as a path; list indexes become ``[]``."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{path}.{key}" if path else key
            found |= ({here} if CACHE_KEY.search(key) else set()) | cache_paths(item, here)
    elif isinstance(value, list):
        for item in value:
            found |= cache_paths(item, path + "[]")
    return found


def describe(raw: bytes, transport: str, headers: Any) -> dict:
    """The facts of one model request. No text of the request is kept."""
    body = json.loads(raw)
    return {"transport": transport, "bytes": len(raw), "model": body.get("model"), "warmUp": body.get("generate") is False,
            "continuesResponse": bool(body.get("previous_response_id")), "fields": sorted(body),
            "cachePaths": sorted(cache_paths(body)), "cacheWords": [w for w in CACHE_WORDS if w.encode() in raw],
            "cacheHeaders": sorted(k.lower() for k in headers.keys() if CACHE_KEY.search(k)),
            "serviceTier": body.get("service_tier"), "cacheKeySha256": hashlib.sha256(str(body.get("prompt_cache_key")).encode()).hexdigest()}


class Stub(ThreadingHTTPServer):
    """One loopback port: a provider endpoint (HTTP and WebSocket) and a proxy that sends the provider's name to itself."""

    daemon_threads = True

    def __init__(self, websocket: bool, tls: ssl.SSLContext | None = None) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.websocket, self.tls, self.lock = websocket, tls, threading.Lock()
        self.requests: list[dict] = []
        self.other: list[str] = []
        self.served = 0

    def handle_error(self, request: Any, client_address: Any) -> None:
        with self.lock:
            self.other.append(f"connection error {type(sys.exception()).__name__}")

    def answer(self, raw: bytes, transport: str, headers: Any) -> list[dict]:
        with self.lock:
            row = describe(raw, transport, headers)
            self.requests.append(row)
            if row["warmUp"]:
                return events(f"resp_warm_{len(self.requests)}", None, WARM_UP)
            step, self.served = self.served, self.served + 1
            if step >= len(ANSWERS):
                raise RuntimeError("more model requests than scripted answers")
            row["turn"] = ANSWERS[step]["turn"]
        item = ({"type": "custom_tool_call", "call_id": f"call_{step}", "name": "exec", "input": CELL} if ANSWERS[step]["cell"] else
                {"type": "message", "id": f"msg_{step}", "role": "assistant", "content": [{"type": "output_text", "text": "Done."}]})
        return events(f"resp_{step}", item, ANSWERS[step]["usage"])


def events(identifier: str, item: dict | None, used: dict) -> list[dict]:
    rows: list[dict] = [{"type": "response.created", "response": {"id": identifier}}]
    if item:
        rows.append({"type": "response.output_item.done", "output_index": 0, "item": item})
    return rows + [{"type": "response.completed", "response": {"id": identifier, "usage": used}}]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Stub
    host = PROVIDER  # the name asked for in the CONNECT of this connection

    def log_message(self, *args: Any) -> None:
        pass

    def note(self, text: str) -> None:
        with self.server.lock:
            self.server.other.append(text)

    def reply(self, status: int, body: bytes = b"{}", kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_CONNECT(self) -> None:
        name = self.path.removesuffix(":443")
        if name not in (PROVIDER, *OTHER_HOSTS) or self.server.tls is None:
            self.note(f"CONNECT {self.path} refused")
            return self.reply(403)
        self.host = name
        self.send_response(200)
        self.end_headers()
        self.wfile.flush()
        self.connection = self.server.tls.wrap_socket(self.connection, server_side=True)
        self.rfile, self.wfile = self.connection.makefile("rb"), self.connection.makefile("wb", buffering=0)
        self.close_connection = False  # the loop of ``handle`` reads the next request inside the tunnel

    def body(self) -> bytes:
        if self.headers.get("Transfer-Encoding"):
            raise RuntimeError("chunked request body")
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_POST(self) -> None:
        raw, path = self.body(), self.path.split("?")[0]
        if self.host != PROVIDER or path != "/v1/responses" or self.headers.get("Content-Encoding"):
            words = [w for w in CACHE_WORDS if w.encode() in raw]
            self.note(f"POST {self.host}{path} encoding={self.headers.get('Content-Encoding')} cacheWords={words} refused")
            return self.reply(404)
        rows = self.server.answer(raw, "https", self.headers)
        text = "".join(f"event: {r['type']}\ndata: {json.dumps(r)}\n\n" for r in rows)
        self.reply(200, text.encode(), "text/event-stream")

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if self.host != PROVIDER or path != "/v1/responses" or self.headers.get("Upgrade", "").lower() != "websocket":
            self.note(f"GET {self.host}{path} refused")
            return self.reply(404)
        if not self.server.websocket:
            self.note("WebSocket refused")
            return self.reply(426)
        accept = hashlib.sha1((self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        self.send_response(101)
        for name, value in (("Upgrade", "websocket"), ("Connection", "Upgrade"),
                            ("Sec-WebSocket-Accept", base64.b64encode(accept).decode())):
            self.send_header(name, value)
        self.end_headers()
        self.close_connection = True
        message = b""
        while True:
            frame = self.frame()
            if frame is None or frame[1] == 8:
                return
            final, code, data = frame
            if code == 9:
                self.send_frame(10, data)
            if code not in (0, 1, 2):
                continue
            message += data
            if final:
                raw, message = message, b""
                for row in self.server.answer(raw, "websocket", self.headers):
                    self.send_frame(1, json.dumps(row).encode())

    def frame(self) -> tuple[bool, int, bytes] | None:
        head = self.rfile.read(2)
        if len(head) < 2:
            return None
        size = head[1] & 127
        if size > 125:
            size = int.from_bytes(self.rfile.read(2 if size == 126 else 8), "big")
        mask = self.rfile.read(4) if head[1] & 128 else bytes(4)
        data = self.rfile.read(size)
        return bool(head[0] & 128), head[0] & 15, bytes(b ^ mask[i % 4] for i, b in enumerate(data))

    def send_frame(self, code: int, data: bytes) -> None:
        size = len(data)
        head = bytes([128 | code]) + (bytes([size]) if size < 126 else b"\x7e" + size.to_bytes(2, "big") if size < 65536
                                      else b"\x7f" + size.to_bytes(8, "big"))
        self.wfile.write(head + data)
        self.wfile.flush()


class OfflineSandbox(CodexSandbox):
    """The driver's Codex profile plus the network rules. The last matching rule wins, so these come last."""

    def __init__(self, protected: list[Path], roots: list[Path], port: int) -> None:
        super().__init__(protected, roots)
        self.profile += ("(deny network-outbound)\n" f'(allow network-outbound (remote tcp "localhost:{port}"))\n'
                         "(deny mach-lookup " + " ".join(f'(global-name "{name}")' for name in NETWORK_MACH) + ")\n")


PROBE = r"""
import errno, json, socket, sys
stub, other, path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
def attempt(family, kind, address):
    s = socket.socket(family, kind)
    s.settimeout(3)
    try:
        s.connect(address)
        if kind == socket.SOCK_DGRAM:
            s.send(b"x")
        return "open"
    except OSError as error:
        return errno.errorcode.get(error.errno, type(error).__name__)
    finally:
        s.close()
T, U = socket.SOCK_STREAM, socket.SOCK_DGRAM
out = {"stub": attempt(socket.AF_INET, T, ("127.0.0.1", stub)), "otherLoopbackPort": attempt(socket.AF_INET, T, ("127.0.0.1", other)),
       "tcp4": attempt(socket.AF_INET, T, ("192.0.2.1", 443)), "udp4": attempt(socket.AF_INET, U, ("192.0.2.1", 53)),
       "tcp6": attempt(socket.AF_INET6, T, ("2001:db8::1", 443)), "udp6": attempt(socket.AF_INET6, U, ("2001:db8::1", 53)),
       "unixSocket": attempt(socket.AF_UNIX, T, path)}
try:
    socket.getaddrinfo("example.invalid", 443); out["nameLookup"] = "open"
except socket.gaierror:
    out["nameLookup"] = "failed"
print(json.dumps(out))
"""
DENIED = ("otherLoopbackPort", "tcp4", "udp4", "tcp6", "udp6", "unixSocket")


def denial_holds(inside: dict, control: dict) -> bool:
    """Only the stub is reachable inside; the same loopback and Unix listeners answer outside, so EPERM comes from the rule."""
    return (inside.get("stub") == "open" and all(inside.get(name) == "EPERM" for name in DENIED)
            and inside.get("nameLookup") == "failed" and control == {"otherLoopbackPort": "open", "unixSocket": "open"})


def probe_network(sandbox: OfflineSandbox, env: dict[str, str], profile: Profile, port: int) -> dict:
    """Real attempts inside the sandbox. The addresses are reserved for documentation, so no real host is ever addressed."""
    path = f"/tmp/s080-{os.getpid()}.sock"  # a Unix socket path has a short length limit
    with socket.create_server(("127.0.0.1", 0)) as other, socket.socket(socket.AF_UNIX) as unix:
        try:
            unix.bind(path)
            unix.listen()
            with socket.create_connection(("127.0.0.1", other.getsockname()[1]), 3), socket.socket(socket.AF_UNIX) as client:
                client.connect(path)
                control = {"otherLoopbackPort": "open", "unixSocket": "open"}
            done = subprocess.run(sandbox.wrap([sys.executable, "-I", "-c", PROBE, str(port), str(other.getsockname()[1]), path]),
                                  env=env, cwd=profile.root, capture_output=True, text=True, timeout=60)
        finally:
            Path(path).unlink(missing_ok=True)
    inside = json.loads(done.stdout) if done.returncode == 0 else {"error": f"exit {done.returncode}"}
    if not denial_holds(inside, control):
        raise SystemExit(f"STOP: the network denial does not hold, Codex is not started: {inside}")
    return {"insideSandbox": inside, "controlOutsideSandbox": control}


def throwaway_tls(directory: Path) -> tuple[ssl.SSLContext, Path]:
    """A one-day authority and a certificate for the provider's name, trusted only through SSL_CERT_FILE of the child."""
    def run(*args: str) -> None:
        subprocess.run(["openssl", *args], cwd=directory, check=True, capture_output=True)
    names = ",".join(f"DNS:{name}" for name in (PROVIDER, *OTHER_HOSTS))
    (directory / "ext").write_text(f"basicConstraints=CA:FALSE\nsubjectAltName={names}\nextendedKeyUsage=serverAuth\n")
    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=throwaway", "-keyout", "ca.key", "-out", "ca.pem")
    run("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={PROVIDER}", "-keyout", "leaf.key", "-out", "leaf.csr")
    run("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "1", "-sha256",
        "-extfile", "ext", "-out", "leaf.pem")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / "leaf.pem", directory / "leaf.key")
    return context, directory / "ca.pem"


def reported(stdout: str) -> list[dict]:
    rows = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    return [row["usage"] for row in rows if row.get("type") == "turn.completed"]


def split_traces(text: str) -> dict:
    """Which split keys and values occur in a text. The unsplit totals are the control: they show that the search can find a value."""
    def seen(values: list[int]) -> list[int]:
        return [v for v in values if re.search(rf"(?<!\d){v}(?!\d)", text)]
    return {"keys": [k for k in SPLIT_KEYS if k in text], "values": seen(split_values()),
            "controlTotals": seen([d["cache_write_tokens"] for d in written()])}


def rollout_usage(rollout: str) -> list[dict]:
    """The usage objects that a rollout segment keeps, with the row type that holds them."""
    found = []
    for line in rollout.splitlines():
        row = json.loads(line)
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if "input_tokens" in line and (payload.get("type") == "token_count" or "usage" in payload):
            info = payload.get("info") or payload
            found.append({"row": payload.get("type") or row.get("type"),
                          "usage": info.get("last_token_usage") or info.get("usage")})
    return found


def run_variant(variant: str, binary: Path, work: Path, trace: bool) -> dict:
    route, transport = variant.split("-")
    profile = Profile(parent=work, prefix="s080-offline-")
    stub = None
    try:
        tls, authority = throwaway_tls(profile.make("tls")) if route == "proxy" else (None, None)
        stub = Stub(transport == "ws", tls)
        port = stub.server_address[1]
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        host = HostConfig("codex", binary, *n69.key_spec("codex", MODEL), model=MODEL)
        url = f"http://127.0.0.1:{port}"
        extra = {"HTTPS_PROXY": url, "HTTP_PROXY": url, "ALL_PROXY": url, "SSL_CERT_FILE": str(authority)} if authority else {}
        if trace:
            extra["CODEX_ROLLOUT_TRACE_ROOT"] = str(profile.make("trace"))
        env = n69.build_host_env(profile, host, PLACEHOLDER_KEY, n69.agent_braid_home(profile, host), extra)
        if route == "base":
            (Path(env["CODEX_HOME"]) / "config.toml").write_text(f'openai_base_url = "{url}/v1"\n')
        protected = codex_protected(real_home())
        sandbox = OfflineSandbox(protected, [profile.root], port)
        if not sandbox.tool:
            raise SystemExit("STOP: no sandbox-exec, so the network cannot be denied; Codex is not started")
        before = probe_network(sandbox, env, profile, port)
        workspace = profile.make("workspace")
        version = run_process([str(binary), "--version"], env, workspace, profile, protected, sandbox, 60, "codex version").stdout.strip()
        driver.check_codex_version(version)
        session = driver.RealSession(host, {"env": env, "profile": profile, "protected": protected, "sandbox": sandbox,
                                            "timeout": 120, "max_turns": 1})
        heldout = driver.load_heldout()
        flags = [part.replace(str(binary), "<codex>") for part in session._argv("<message>", None)]
        first = session.start(heldout["prompts"][0]["prompt"], workspace)
        turns = {"first": first}
        if first.session_id:
            turns["resumed"] = session.resume(first, heldout["retryMessage"], workspace)
        after = probe_network(sandbox, env, profile, port)
        home = Path(env["CODEX_HOME"])
        kept = {}
        for area, root in (("codexHome", home), ("traceBundle", profile.root / "trace")):
            texts = [p.read_bytes().decode("utf-8", "replace") for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()]
            if root.exists():
                kept[area] = {"files": len(texts), **split_traces("\n".join(texts))}
        key_is_thread = hashlib.sha256(str(first.session_id).encode()).hexdigest()
        requests = [{**{k: v for k, v in r.items() if k != "cacheKeySha256"}, "cacheKeyIsThreadId": r["cacheKeySha256"] == key_is_thread}
                    for r in stub.requests]
        return {"variant": variant, "rolloutTrace": trace, "version": version, "arguments": flags,
                "environment": sorted(env), "networkBefore": before, "networkAfter": after,
                "requests": requests, "otherContacts": {t: stub.other.count(t) for t in sorted(set(stub.other))},
                "turns": {name: {"exit": t.returncode, "timedOut": t.timed_out, "rollout": t.rollout_status, "reportedUsage": reported(t.stdout),
                                 "rolloutUsage": rollout_usage(t.rollout or ""),
                                 "splitInRollout": split_traces(t.rollout or ""), "splitInStdout": split_traces(t.stdout)}
                          for name, t in turns.items()},
                "splitInFiles": kept}
    finally:
        if stub:
            stub.shutdown()
            stub.server_close()
        profile.teardown()


def summary(runs: list[dict]) -> dict:
    requests = [r for run in runs for r in run["requests"]]
    turns = [t for run in runs for t in run["turns"].values()]
    return {"requests": len(requests), "warmUps": sum(r["warmUp"] for r in requests),
            "cachePaths": sorted({p for r in requests for p in r["cachePaths"]}),
            "cacheWords": sorted({w for r in requests for w in r["cacheWords"]}),
            "cacheHeaders": sorted({h for r in requests for h in r["cacheHeaders"]}),
            "serviceTiers": sorted({str(r["serviceTier"]) for r in requests}),
            "completedTurns": sum(t["exit"] == 0 and len(t["reportedUsage"]) == 1 for t in turns), "turns": len(turns),
            "splitInAnyRollout": any(t["splitInRollout"]["keys"] or t["splitInRollout"]["values"] for t in turns)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--codex-bin", type=Path, required=True, help="the native binary, not the npm wrapper script")
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant", action="append", choices=VARIANTS)
    parser.add_argument("--rollout-trace", action="store_true", help="also set CODEX_ROLLOUT_TRACE_ROOT, which the driver never sets")
    args = parser.parse_args(argv)
    require(run_process)
    digest = hashlib.sha256(args.codex_bin.read_bytes()).hexdigest()
    runs = [run_variant(v, args.codex_bin.resolve(), args.work_dir, args.rollout_trace) for v in args.variant or VARIANTS]
    result = {"schema": "spec080-codex-offline-check/v1", "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
              "binarySha256": digest, "model": MODEL, "summary": summary(runs), "runs": runs}
    args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
