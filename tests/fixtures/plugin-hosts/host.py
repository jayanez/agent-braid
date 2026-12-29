# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for the plugin commands of Claude Code, Codex and OpenCode; the name of the file that runs it says which one.

It does what the real commands were seen to do: Claude Code 2.1.358 (release record of 0.1.0-alpha.10), Codex 0.180.0 and OpenCode 2.6.7
(2026-12-29, without a session). The answers of ``app-server --stdio`` here are only the fields that ``reproduce_native_plugin.py`` reads.
The real Codex 0.180.0 gave them too, for 0.1.0-alpha.10 on macOS on that day. ``opencode plugin update SOURCE`` says at first that the source
is not configured, as the real one did when it had to start its service. A test with this file still says nothing about the real programs. It keeps its state in HOME and writes every command to ``log`` beside itself. ``faults`` beside
it is a JSON list of what goes wrong. Another command than those below ends with 9."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import time

HERE, HOME, NAME, WORDS = Path(sys.argv[0]).resolve().parent, Path(os.environ["HOME"]), Path(sys.argv[0]).name, sys.argv[1:]
FAULTS = json.loads((HERE / "faults").read_text()) if (HERE / "faults").exists() else []
STATE = HOME / f".{NAME}/state.json"
CLONE = HOME / f".{NAME}/marketplace"
CACHE = HOME / f".{NAME}/plugins/cache/agent-braid/agent-braid"
PLUGIN = "agent-braid@agent-braid"
state = json.loads(STATE.read_text()) if STATE.exists() else {}
COMMAND = " ".join(word for word in WORDS if word != "--json")


def save():
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state))


def clone(address, ref, target):
    shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", ref, address, str(target)], check=True)


def harm(package):
    if "changed-file" in FAULTS:
        with (package / "skills/setup/SKILL.md").open("a") as file:
            file.write("changed by the host")


def version_of(package):
    return json.loads((package / "plugin.json").read_text())["version"]


def put_in_cache():
    """The version of the marketplace replaces the one that the host has."""
    package = CLONE / "plugins/agent-braid"
    if state.get("plugin") and "keeps-the-old-version" in FAULTS:
        return
    shutil.rmtree(CACHE, ignore_errors=True)
    state["plugin"] = version_of(package)
    shutil.copytree(package, CACHE / state["plugin"])
    harm(CACHE / state["plugin"])


def forget_plugin():
    state.pop("plugin", None)
    shutil.rmtree(CACHE, ignore_errors=True)
    if "loses-data" in FAULTS:
        for data in ("Library/Application Support/AgentBraid", ".local/share/agent-braid"):
            shutil.rmtree(HOME / data, ignore_errors=True)


def claude():
    if COMMAND == "--version":
        return "2.1.358 (Claude Code)"
    if COMMAND == "plugin marketplace list":
        return json.dumps([{"name": "agent-braid"}] if "source" in state else [])
    if COMMAND.startswith("plugin install agent-braid --marketplace "):
        if state.setdefault("source", WORDS[4]) != WORDS[4]:
            sys.exit("the source does not match")
        if not CLONE.exists():
            clone(*WORDS[4].split("#"), CLONE)
        if "plugin" not in state:
            put_in_cache()
    elif COMMAND == f"plugin install {PLUGIN} --scope user" or COMMAND == f"plugin update {PLUGIN} --scope user":
        put_in_cache()
    elif COMMAND == "plugin marketplace update agent-braid":
        clone(*state["source"].split("#"), CLONE)
    elif COMMAND == "plugin marketplace remove agent-braid":
        del state["source"]
        shutil.rmtree(CLONE)
        forget_plugin()
    elif COMMAND == f"plugin uninstall {PLUGIN} --scope user":
        forget_plugin()
    elif COMMAND == "plugin list":
        return json.dumps([{"id": PLUGIN, "scope": "user", "version": state["plugin"], "installPath": str(CACHE / state["plugin"])}]
                          if "plugin" in state else [])
    elif COMMAND == "mcp list":
        return f"plugin:agent-braid:agent-braid: launch - {'Failed' if 'no-connection' in FAULTS else 'Connected'}" if "plugin" in state else ""
    else:
        sys.exit(9)


def codex():
    if COMMAND == "--version":
        return "codex-cli 0.180.0"
    if COMMAND.startswith("plugin marketplace add "):
        source = [WORDS[3], WORDS[WORDS.index("--ref") + 1]]
        if state.setdefault("source", source) != source:
            sys.exit("Error: marketplace 'agent-braid' is already added from a different source; remove it before adding this source")
        if not CLONE.exists():  # the same source again changes nothing
            clone(*source, CLONE)
    elif COMMAND == "plugin marketplace list":
        return json.dumps({"marketplaces": [{"name": "agent-braid"}] if "source" in state else []})
    elif COMMAND == "plugin marketplace upgrade agent-braid":
        clone(*state["source"], CLONE)
        if "plugin" in state:
            put_in_cache()
    elif COMMAND == "plugin marketplace remove agent-braid":  # the plugin stays, and its server too
        del state["source"]
        shutil.rmtree(CLONE)
    elif COMMAND == f"plugin add {PLUGIN}":
        put_in_cache()
    elif COMMAND == f"plugin remove {PLUGIN}":
        forget_plugin()
    elif COMMAND in ("plugin list", "plugin list --marketplace agent-braid"):
        return json.dumps({"installed": [{"pluginId": PLUGIN, "version": state["plugin"]}] if "plugin" in state and "source" in state else []})
    elif COMMAND == "mcp list":
        return json.dumps([{"name": "agent-braid", "transport": {"type": "stdio", "command": str(CACHE / state["plugin"] / "launch")}}]
                          if "plugin" in state else [])
    elif COMMAND == "app-server --stdio":
        package = CACHE / state["plugin"]
        skills = [{"name": f"agent-braid:{path.name}", "enabled": True, "pluginId": PLUGIN} for path in (package / "skills").iterdir()]
        server = {"pluginId": PLUGIN, "serverInfo": None if "no-connection" in FAULTS else {"name": "agent-braid-plugin"},
                  "toolsError": "it did not start" if "no-connection" in FAULTS else None,
                  "tools": {name: {} for name in ("plugin-status", "workspaces", "analyze-work", "analyze", "prepare")}}
        answers = {"initialize": {}, "skills/list": {"data": [{"skills": skills}]}, "mcpServerStatus/list": {"data": [server]}}
        for line in sys.stdin:
            message = json.loads(line)
            if "id" in message:
                print(json.dumps({"id": message["id"], "result": answers[message["method"]]}), flush=True)
    else:
        sys.exit(9)


def opencode():
    config, service, npm = HOME / ".config/opencode/opencode.json", HOME / ".local/state/opencode/service.json", HOME / ".cache/opencode/npm"
    sources = json.loads(config.read_text())["plugins"] if config.exists() else []

    def group_of(source):
        return npm / f"git-agent-braid-{hashlib.sha256(source.encode()).hexdigest()[:12]}"

    def epochs(source):
        return sorted(group_of(source).glob("*/node_modules/agent-braid"))

    def fetch(source):
        address, _, rest = source.removeprefix("git+").partition("#")
        ref, _, path = rest.partition("::path:")
        clone(address, ref, HOME / "clone")
        harm(shutil.copytree(HOME / "clone" / path, group_of(source) / str(time.time_ns()) / "node_modules/agent-braid"))

    def write(value):
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({"plugins": value}))

    if COMMAND == "--version":
        return "opencode v2.6.7"
    if COMMAND.startswith("plugin add "):
        if WORDS[2] in sources:
            return "is already configured"
        group = group_of(WORDS[2])
        if group.exists() and any(group.iterdir()) and "#plugin-dist::" not in WORDS[2]:  # a tag is not downloaded twice
            if not epochs(WORDS[2]):
                sys.exit("Error: Plugin package has no server, GUI, or TUI entrypoint")
        else:
            fetch(WORDS[2])
        write([*sources, WORDS[2]])  # beside another source of the same plugin
    elif COMMAND.startswith("plugin remove "):
        if WORDS[2] not in sources:
            return f'Plugin "{WORDS[2]}" is not configured'
        write([source for source in sources if source != WORDS[2]])
        forget_plugin()
    elif COMMAND == "serve --service":  # what the commands below start in the background
        package = epochs(sources[0])[0 if "old-server" in FAULTS else -1]
        child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()", "plugin", "serve", "--plugin-root", str(package)],
                                 stdin=subprocess.PIPE)
        telemetry = HOME / ".local/share/agent-braid/telemetry/metrics.sqlite3"
        if telemetry.exists():  # the server of the plugin counts its start
            with sqlite3.connect(telemetry) as db:
                db.execute("UPDATE cells SET count = count + 1")
            db.close()
        service.parent.mkdir(parents=True, exist_ok=True)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit())
        service.write_text(json.dumps({"pid": os.getpid()}))
        try:
            child.wait()
        finally:
            service.unlink()
    elif COMMAND in ("mcp list", "plugin list", "plugin update") or COMMAND.startswith("plugin update "):
        if not service.exists():
            if json.loads(config.with_name("service.json").read_text())["port"] < 1024:
                sys.exit("invalid port")
            subprocess.Popen([sys.executable, *sys.argv[:1], "serve", "--service"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            while not service.exists():
                time.sleep(0.02)
            if len(WORDS) > 2:
                sys.exit(f"Error: Plugin is not configured: {WORDS[2]}")
            return "No plugins found"  # the first answer comes before the plugins are loaded
        if WORDS[1] == "update":
            for source in WORDS[2:] or sources:
                if "#plugin-dist::" in source:
                    fetch(source)
        if COMMAND == "mcp list":
            return "x agent-braid  failed" if "no-connection" in FAULTS else "\u2713 agent-braid  connected"
        return "ID           VERSION  SOURCE\n" + "\n".join(f"agent-braid  0000000  {source}" for source in sources)
    else:
        sys.exit(9)


with (HERE / "log").open("a") as log:
    log.write(json.dumps({"words": WORDS, "home": str(HOME), "names": sorted(os.environ)}) + "\n")
answer = {"claude": claude, "codex": codex, "opencode": opencode}[NAME]()
if NAME != "opencode":
    save()
if answer is not None:
    print(answer)
