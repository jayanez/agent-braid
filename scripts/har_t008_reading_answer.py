#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Operator-side helper for the SPEC-048/T008 usage readings (founder decision T008-14, 2026-12-16).

NOT an authorization. The cohort driver ``scripts/har_t008_unit.py`` asks for each usage reading by writing
``request.json`` into the lab's published directory (default ``/Users/Shared/braid-t008-lab``, mode 0600, owned by
the lab account, so it cannot be read here) and waits up to 15 minutes for ``answer.json`` in the drop directory
(default ``/Users/Shared/braid-t008-reading``), which ``har_t014_cohort.DropReader`` accepts only if the directory
and the file belong to the operator and are closed to group/other writes. This helper, run as the operator
account, covers both ends:

* ``watch [--requests DIR]``: prints ``request <n> <iso mtime>`` each time the mtime of ``request.json`` changes
  (``stat`` only; the file is never read). ``n`` counts from 1 and equals the request ``seq`` of the attempt.
* ``answer --seq N --usage-json FILE [--drop DIR]``: turns the JSON that the desktop ``get_usage`` tool returns
  into ``answer.json`` with exactly the keys of ``har_t014_cohort._ANSWER_KEYS``. Reset instants are rounded to the
  nearest whole minute in UTC (the usage API reports ``...:59.519Z``; T014 attempt 21c lost its cohort to an
  18:10:00 against 18:09:59 jitter between two readings). Take a fresh ``get_usage`` for every request.

Only the standard library and the constants of the T014 cohort module are used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import stat
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import har_t014_cohort as t14  # noqa: E402

DROP = "/Users/Shared/braid-t008-reading"
REQUESTS = "/Users/Shared/braid-t008-lab"
FIVE_HOUR = "5-hour limit"
WEEKLY = "Weekly · all models"
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


class AnswerRefused(Exception):
    """The usage JSON or the drop directory cannot back a reading; nothing is written."""


def round_minute(value: str) -> str:
    """Nearest whole minute (UTC) of an ISO instant: ``:59.519Z`` goes to the next minute, ``:00.000Z`` stays."""
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise AnswerRefused(f"bad instant: {value!r}") from exc
    if instant.tzinfo is None:
        raise AnswerRefused(f"instant without a zone: {value!r}")
    instant = instant.astimezone(timezone.utc)
    floor = instant.replace(second=0, microsecond=0)
    if instant - floor >= timedelta(seconds=30):
        floor += timedelta(minutes=1)
    return floor.strftime(_STAMP)


def _window(plan: dict, label: str) -> dict:
    for item in plan.get("windows", ()):
        if isinstance(item, dict) and item.get("label") == label:
            if type(item.get("percentUsed")) is not int or not isinstance(item.get("resetsAt"), str):
                raise AnswerRefused(f"window {label!r} is malformed")
            return item
    raise AnswerRefused(f"window {label!r} missing")


def build_answer(usage: object, seq: int, now: datetime) -> dict:
    plan = usage.get("plan") if isinstance(usage, dict) else None
    if not isinstance(plan, dict) or plan.get("status") != "ok":
        raise AnswerRefused("usage status is not ok")
    five, weekly = _window(plan, FIVE_HOUR), _window(plan, WEEKLY)
    extra = plan.get("extraUsage")
    if not isinstance(extra, dict) or type(extra.get("enabled")) is not bool or not isinstance(plan.get("plan"), str):
        raise AnswerRefused("plan name or extraUsage missing")
    answer = {"seq": seq, "source": t14.AGENT_SOURCE, "observedAt": now.astimezone(timezone.utc).strftime(_STAMP),
              "plan": plan["plan"].lower(), "fiveHourPercent": five["percentUsed"],
              "fiveHourResetsAt": round_minute(five["resetsAt"]), "weeklyPercent": weekly["percentUsed"],
              "weeklyResetsAt": round_minute(weekly["resetsAt"]), "extraUsageEnabled": extra["enabled"]}
    if set(answer) != t14._ANSWER_KEYS:
        raise AnswerRefused("answer keys drifted from the cohort's")
    return answer


def _prepare_drop(drop: Path) -> None:
    try:
        info = os.lstat(drop)
    except FileNotFoundError:
        drop.mkdir(mode=0o755, parents=True)
        os.chmod(drop, 0o755)  # the umask must not narrow it: the lab account reads the answer
        return
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise AnswerRefused(f"{drop} is a symlink or not a directory")
    if info.st_uid != os.getuid():
        raise AnswerRefused(f"{drop} is not owned by this account")
    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise AnswerRefused(f"{drop} is writable by group or others")


def write_answer(drop: Path, answer: dict) -> Path:
    _prepare_drop(drop)
    tmp, target = drop / ".answer.json.tmp", drop / "answer.json"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w") as handle:
        handle.write(json.dumps(answer, sort_keys=True))
    os.chmod(tmp, 0o644)
    os.replace(tmp, target)
    return target


def cmd_answer(args, now=None) -> int:
    try:
        usage = json.loads(Path(args.usage_json).read_text())
        answer = build_answer(usage, args.seq, now or datetime.now(timezone.utc))
        target = write_answer(Path(args.drop), answer)
    except (AnswerRefused, OSError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {target}: {json.dumps(answer, sort_keys=True)}")
    return 0


def cmd_watch(args, sleep=time.sleep, out=sys.stdout, stop=lambda: False) -> int:
    path, last, count = Path(args.requests) / "request.json", None, 0
    try:
        while not stop():
            try:
                mtime = os.stat(path).st_mtime_ns
            except OSError:
                mtime = None
            if mtime is not None and mtime != last:
                last, count = mtime, count + 1
                stamp = datetime.fromtimestamp(mtime / 1e9, timezone.utc).strftime(_STAMP)
                print(f"request {count} {stamp}", file=out, flush=True)
            sleep(1)
    except KeyboardInterrupt:
        pass
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("answer", help="write answer.json from the desktop get_usage JSON")
    a.add_argument("--seq", type=int, required=True)
    a.add_argument("--usage-json", required=True)
    a.add_argument("--drop", default=DROP)
    w = sub.add_parser("watch", help="print one line per new reading request")
    w.add_argument("--requests", default=REQUESTS)
    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    return cmd_answer(args) if args.command == "answer" else cmd_watch(args)


if __name__ == "__main__":
    raise SystemExit(main())
