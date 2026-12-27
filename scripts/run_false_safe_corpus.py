#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Count false "independent" answers on the frozen false-safe corpus.

Every case of ``examples/analysis/false-safe-corpus.json`` is a pair of
operations with a declared expected class. The script runs each case through
the route it names, never stops at a mismatch, and prints one JSON object with
the corpus SHA-256, the commit, the counts and the ids that failed.

A case is false-safe when the answer is ``independent-candidate`` and the
expected class is not. Exit status: 0 when every case has its expected class,
1 when at least one case is false-safe, 2 when the only mismatches are of
another kind. No agent, tool or model runs; Git cases use a temporary
repository and a fixed environment. A ``git-worktree`` case also writes files
of its working trees there. The ``routes`` member of the corpus says what each
member of a case does.

``--installed`` runs the corpus on the ``agent_braid`` package the interpreter
already has, and not on the one beside this script: the checkout is kept off
the import path, and the run stops with status 64 when the package that was
imported is the checkout's all the same. The plugin build job uses it with the
runtime of the build. The output says which one ran in ``analyzerSource``
(``checkout`` or ``installed``); ``commit`` is always the commit of the
checkout that holds the script and the corpus.

``--service`` sends the requests of the ``aim``, ``units``, ``git`` and
``git-worktree`` cases to ``analyze-work`` of the MCP service, in this process,
and not to the function below it; a units case is then run like a
``units-tool`` one. The service always accepts a moved base and always merges
a Git pair as text, so a case can name another class for it in
``expectedByService``.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = "--installed" in sys.argv[1:] and __name__ == "__main__"
if not INSTALLED:
    sys.path.insert(0, str(ROOT))

import agent_braid
from agent_braid import analysis, git_adapter, tooling_mcp, units


CORPUS = ROOT / "examples/analysis/false-safe-corpus.json"
ROUTES = ("aim", "units", "units-tool", "git", "git-worktree")
INDEPENDENT = "independent-candidate"
SCOPE = "0" * 32


def _git_env(home: Path) -> dict[str, str]:
    """A fixed environment: no inherited GIT_* variable and no user or system configuration."""
    return {
        "PATH": os.environ.get("PATH", os.defpath), "HOME": str(home), "LC_ALL": "C",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Agent Braid Corpus", "GIT_AUTHOR_EMAIL": "corpus@example.invalid",
        "GIT_COMMITTER_NAME": "Agent Braid Corpus", "GIT_COMMITTER_EMAIL": "corpus@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
    }


def _aim(identifier: str, side: dict, dependencies=()) -> dict:
    return {
        "aimVersion": "0.2.0-draft",
        "instanceId": identifier,
        "attemptId": identifier + "-attempt-1",
        "definition": {"id": "corpus-" + identifier, "digest": "sha256:" + ("1" if identifier == "left" else "2") * 64},
        "inputDigest": "sha256:" + ("a" if identifier == "left" else "b") * 64,
        "dependencies": list(dependencies),
        "readVersions": dict(side.get("readVersions", {})),
        "effects": {
            "declared": [{"kind": kind, "resource": resource} for kind, resource in side["effects"]],
            "inferred": [],
            "observed": [],
            "coverage": {"status": side["coverage"], "domain": "false-safe corpus", "method": "fixture declaration"},
        },
        "evidence": [{
            "property": "independence", "method": "declared", "domain": "false-safe corpus", "assumptions": [],
            "observationContract": "fixture-specific", "executionContract": "no execution; analysis only",
            "assuranceClass": 0,
        }],
    }


def _aim_request(case: dict) -> object:
    right = case["right"]
    records = [
        _aim("left", case["left"]),
        _aim("right", right, ("left",) if right.get("dependsOnLeft") else ()),
    ]
    if "sourceKind" not in case:
        return records
    # The request names its own source kind, as any caller of the aim route can.
    return {"analysisInputVersion": analysis.REPORT_VERSION, "operations": records,
            "source": {"kind": case["sourceKind"], "description": "false-safe corpus"}}


def _run_aim(case: dict) -> dict:
    return analysis.analyze(_aim_request(case))


def _service(kind: str, request: object, source: Path, results: Path) -> dict:
    """The answer of analyze-work to one request, with the authorization of its envelope beside the report."""
    named = [operation["source"].get("path") for operation in request["operations"]] if kind == "git" else []
    service = tooling_mcp.ToolingService(tooling_mcp.ToolingConfig(
        source, results, worktree_roots=tuple(Path(path) for path in named if path)))
    return service.invoke("analyze-work", {"kind": kind, "request": request}, threading.Event())


def _service_report(kind: str, request: object, source: Path | None = None, env: dict[str, str] | None = None) -> dict:
    with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, env or {}):
        results = Path(directory) / "results"
        results.mkdir()
        if source is None:
            source = Path(directory) / "source"
            source.mkdir()
        envelope = _service(kind, request, source, results)
    if envelope["status"] != "ok":
        raise ValueError("the service refused the case")
    report = envelope["result"]["report"]
    return {**report, "executionAuthorization":
            report["executionAuthorization"] or envelope["provenance"]["executionAuthorization"]}


def _units_request(case: dict) -> dict:
    def unit(identifier: str, side: dict) -> dict:
        return {"id": identifier, "effects": [{"kind": kind, "resource": resource} for kind, resource in side["effects"]]}
    return {"unitsRequestVersion": units.UNITS_REQUEST_VERSION,
            "units": [unit("left", case["left"]), unit("right", case["right"])]}


def _run_units(case: dict) -> dict:
    return units.analyze(_units_request(case), SCOPE)["report"]


def _run_units_tool(case: dict) -> dict:
    """The units kind of analyze-work as the MCP service answers it, in two empty temporary roots.

    The service refuses units that its path rule decides disjoint and sends the caller to the aim
    kind. That refusal says the pair can only be ``unknown`` here, so it counts as ``unknown``,
    except in a case with ``answered`` true: there the service must answer with a report, because
    the aim kind could say no more, and the refusal is an error of the case. Any other refusal is
    an error of the case.
    """
    with tempfile.TemporaryDirectory() as directory:
        source, results = Path(directory) / "source", Path(directory) / "results"
        source.mkdir()
        results.mkdir()
        envelope = _service("units", _units_request(case), source, results)
    result = envelope["result"]
    authorization = envelope["provenance"]["executionAuthorization"]
    if envelope["status"] == "ok":
        return {**result["report"], "executionAuthorization":
                result["report"]["executionAuthorization"] or authorization}
    if (envelope["status"] == "refused" and isinstance(result, dict) and "constructedRequest" in result
            and not case.get("answered")):
        return {"interactions": [{"classification": "unknown", "reasons": [envelope["summary"]]}],
                "executionAuthorization": authorization}
    raise ValueError("the units tool refused the case")


def _git(repo: Path, env: dict[str, str], *args: str, data: bytes | None = None) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env,
                          input=data).stdout.decode("utf-8").strip()


def _commit(repo: Path, env: dict[str, str], parent: str | None, name: str, *, write: dict,
            delete=(), binary=(), links: dict | None = None) -> str:
    """One commit made from blobs and an index file, so no path ever touches the file system.

    ``links`` are entries of a submodule: a path and the first digits of a commit id, which no repository holds.
    """
    index = {**env, "GIT_INDEX_FILE": str(repo / ".git" / ("index-" + name))}
    if parent:
        _git(repo, index, "read-tree", parent)
    contents = {**{path: text.encode("utf-8") for path, text in write.items()}, **{path: b"a\0b" for path in binary}}
    for path, data in sorted(contents.items()):
        blob = _git(repo, env, "hash-object", "-w", "--stdin", data=data)
        _git(repo, index, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}")
    for path, digits in (links or {}).items():
        _git(repo, index, "update-index", "--add", "--cacheinfo", f"160000,{digits.ljust(40, '0')},{path}")
    for path in delete:
        _git(repo, index, "update-index", "--force-remove", "--", path)
    tree = _git(repo, index, "write-tree")
    return _git(repo, env, "commit-tree", tree, *(("-p", parent) if parent else ()), "-m", name)


def _run_git(case: dict, service: bool = False) -> dict:
    with tempfile.TemporaryDirectory() as directory:
        home, repo = Path(directory) / "home", Path(directory) / "repo"
        home.mkdir()
        repo.mkdir()
        env = _git_env(home)
        _git(repo, env, "init", "-q", "-b", "main")
        # File names reach Git byte for byte on every platform.
        _git(repo, env, "config", "core.precomposeunicode", "false")
        _git(repo, env, "config", "core.quotepath", "false")
        base = _commit(repo, env, None, "base", write=case["base"], links=case.get("baseLinks"))
        if ".gitmodules" in case["base"]:  # Git reads the settings of a submodule from the file of the checkout
            (repo / ".gitmodules").write_text(case["base"][".gitmodules"], encoding="utf-8")
        # With ``shared`` both sources are built on one commit that the base revision does not hold.
        start = _commit(repo, env, base, "shared", write=case["shared"]["write"]) if "shared" in case else base
        # With ``movedBase`` the base revision is a later commit that neither source descends from, except one
        # with ``onMovedBase``.
        moved = "movedBase" in case
        tip = _commit(repo, env, base, "moved-base", **case["movedBase"]) if moved else base
        sources = {}
        for name in ("left", "right"):
            side = case[name]
            if side.get("sameAsLeft"):
                sources[name] = sources["left"]
                continue
            parent = sources["left"] if side.get("onTopOfLeft") else tip if side.get("onMovedBase") else start
            sources[name] = _commit(repo, env, parent, name, write=side.get("write", {}),
                                    delete=side.get("delete", ()), binary=side.get("binary", ()),
                                    links=side.get("links"))
        request = {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(repo), "baseRevision": tip,
            "operations": [
                {"instanceId": name, "attemptId": name + "-1",
                 "source": {"kind": "commit", "revision": sources[name]},
                 "dependencies": ["left"] if case[name].get("dependsOnLeft") else [],
                 "uncertainPaths": list(case[name].get("uncertainPaths", []))}
                for name in ("left", "right")
            ],
        }
        if service:
            return _service_report("git", request, repo, env)
        options = {"allow_moved_base": True} if moved else {}
        return git_adapter.analyze_git_with_provenance(request, env=env, **options)[0]


def _working_tree(repo: Path, env: dict[str, str], path: Path, head: str, side: dict, *, left: str | None = None,
                  onto: str | None = None) -> Path:
    """A linked working tree at ``head`` with the side's files written and nothing committed.

    ``left`` is the commit of the left side, for a side that merges it; ``onto`` is the base
    revision of the request, for a side whose rebase onto it stops.
    """
    stops = "stoppedRebase" in side
    if stops:
        head = _commit(repo, env, head, path.name + "-later", write=side["stoppedRebase"]["write"])
    _git(repo, env, "worktree", "add", "-q", "--detach", str(path), head)
    if stops:
        # The command after each replayed commit fails, so the rebase stops after the first: the later one waits.
        stopped = subprocess.run(["git", "-C", str(path), "rebase", "-q", "-x", "exit 1", onto], capture_output=True,
                                 env=env)
        if stopped.returncode == 0:
            raise ValueError("the rebase of the case did not stop")
    if side.get("mergeLeft"):
        _git(path, env, "merge", "-q", "--no-commit", "--no-ff", left)
    for nested in side.get("nested", ()):
        (path / nested).mkdir(parents=True)
        _git(path / nested, env, "init", "-q")
    for key, option in (("assumeUnchanged", "--assume-unchanged"), ("skipWorktree", "--skip-worktree")):
        if side.get(key):
            _git(path, env, "update-index", option, "--", *side[key])
    for key in ("stage", "write"):
        for name, text in side.get(key, {}).items():
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            (path / name).write_text(text, encoding="utf-8")
        if key == "stage" and side.get(key):
            _git(path, env, "add", "-f", "--", *side[key])
    for name in side.get("directories", ()):
        (path / name).mkdir(parents=True)
    for name in side.get("undo", ()):  # back to the base in the index and in the files
        _git(path, env, "checkout", "-q", onto, "--", name)
    for name in side.get("remove", ()):
        (path / name).unlink()
    for name, target in side.get("rename", {}).items():
        (path / name).rename(path / target)
    if side.get("exclude"):
        exclude = Path(_git(path, env, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text("".join(line + "\n" for line in side["exclude"]), encoding="utf-8")
    return path


def _run_git_worktree(case: dict, service: bool = False) -> dict:
    """Working trees and commits, asked with the two options that the tool surface always passes."""
    with tempfile.TemporaryDirectory() as directory:
        home, repo = Path(directory) / "home", Path(directory) / "repo"
        home.mkdir()
        repo.mkdir()
        env = _git_env(home)
        _git(repo, env, "init", "-q", "-b", "main")
        base = _commit(repo, env, None, "base", write=case["base"], links=case.get("baseLinks"))
        tip = _commit(repo, env, base, "moved-base", **case["movedBase"]) if "movedBase" in case else base
        sources, tips = {}, {}
        for name in ("left", "right"):
            side = case[name]
            parent = tips["left"] if side.get("onTopOfLeft") else tip if side.get("onMovedBase") else base
            if side.get("worktree"):
                tips[name] = _commit(repo, env, parent, name + "-head", write=side["head"]["write"]) if "head" in side else parent
                tree = _working_tree(repo, env, Path(directory) / name, tips[name], side, left=tips.get("left"),
                                     onto=tip)
                sources[name] = {"kind": "worktree", "path": str(tree)}
            else:
                tips[name] = _commit(repo, env, parent, name, write=side["write"], links=side.get("links"))
                sources[name] = {"kind": "commit", "revision": tips[name]}
        request = {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(repo), "baseRevision": tip,
            "operations": [{"instanceId": name, "attemptId": name + "-1", "source": sources[name],
                            "dependencies": [], "uncertainPaths": []} for name in ("left", "right")],
        }
        if service:
            return _service_report("git", request, repo, env)
        return git_adapter.analyze_git_with_provenance(request, env=env, allow_moved_base=True, textual_merge=True)[0]


_RUNNERS = {"aim": _run_aim, "units": _run_units, "units-tool": _run_units_tool, "git": _run_git,
            "git-worktree": _run_git_worktree}
_SERVICE_RUNNERS = {"aim": lambda case: _service_report("aim", _aim_request(case)),
                    "units": _run_units_tool, "units-tool": _run_units_tool,
                    "git": lambda case: _run_git(case, service=True),
                    "git-worktree": lambda case: _run_git_worktree(case, service=True)}


def _commit_id() -> str | None:
    """The checked-out commit, read with the fixed environment; None outside a Git checkout."""
    with tempfile.TemporaryDirectory() as home:
        try:
            return _git(ROOT, _git_env(Path(home)), "rev-parse", "HEAD")
        except (OSError, subprocess.CalledProcessError):
            return None


def run(path: Path = CORPUS, service: bool = False) -> dict:
    raw = path.read_bytes()
    corpus = json.loads(raw)
    cases = corpus["cases"]
    identifiers = [case["id"] for case in cases]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("corpus case ids are not unique")
    results = []
    for case in cases:
        result = {"id": case["id"], "route": case["route"], "family": case["family"],
                  "expected": case.get("expectedByService", case["expected"]) if service else case["expected"]}
        try:
            report = (_SERVICE_RUNNERS if service else _RUNNERS)[case["route"]](case)
            interaction, = report["interactions"]
            result["actual"] = interaction["classification"]
            result["reasons"] = interaction["reasons"]
            if report["executionAuthorization"] is not False:
                result["actual"] = "error"
                result["error"] = "executionAuthorization is not false"
        except Exception as exc:  # A case that cannot run is a mismatch, never a pass.
            result["actual"] = "error"
            result["error"] = type(exc).__name__
        results.append(result)
    false_safe = [item["id"] for item in results
                  if item["actual"] == INDEPENDENT and item["expected"] != INDEPENDENT]
    mismatches = [item["id"] for item in results if item["actual"] != item["expected"]]
    return {
        "corpusVersion": corpus["corpusVersion"],
        "corpusSha256": hashlib.sha256(raw).hexdigest(),
        "commit": _commit_id(),
        "analyzerSource": "installed" if INSTALLED else "checkout",
        "answeredBy": "service" if service else "functions",
        "ruleSet": analysis.RULE_SET,
        "caseCount": len(results),
        "caseCountByRoute": {route: sum(item["route"] == route for item in results) for route in ROUTES},
        "classificationAgreement": len(results) - len(mismatches),
        "falseSafeCount": len(false_safe),
        "falseSafeIds": false_safe,
        "mismatchCount": len(mismatches),
        "mismatchIds": mismatches,
        "falseSerializationCount": sum(
            item["expected"] == INDEPENDENT and item["actual"] != INDEPENDENT for item in results),
        "knownUnsound": corpus["knownUnsound"],
        "limits": corpus["limits"],
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    arguments = [item for item in given if item not in ("--installed", "--service")]
    if len(arguments) > 1:
        print("usage: run_false_safe_corpus.py [--installed] [--service] [corpus.json]", file=sys.stderr)
        return 64
    if INSTALLED and Path(agent_braid.__file__).resolve().is_relative_to(ROOT):
        print("--installed: the agent_braid package that was imported is the one of this checkout", file=sys.stderr)
        return 64
    output = run(Path(arguments[0]) if arguments else CORPUS, service="--service" in given)
    print(json.dumps(output, indent=2, sort_keys=True))
    if output["falseSafeCount"]:
        return 1
    return 2 if output["mismatchCount"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
