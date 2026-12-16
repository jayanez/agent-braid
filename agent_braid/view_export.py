# SPDX-License-Identifier: AGPL-3.0-only
"""`agent-braid view export`: explicit local export of an existing loom replay (SPEC-061 T021, REQ-008).

The export reads a recorded or replay loom stream that must validate as a whole, then writes a new
replay to an explicitly named destination file:

* `effort.sample` events are always omitted (T035 scope: no effort pack, no `--include-effort`);
* every absolute-path-like substring in an event's `data` strings is replaced by `PATH_MARKER`, so paths
  seeded in free text (labels, shared resources, reasons) do not leave the machine. A quoted path is replaced
  up to the last matching quote on its line, so a quote character inside the name does not end it early; a
  path glued to a one-letter option (`-I/x`) keeps only the option; an unquoted path has no reliable end (a
  name may hold spaces), so it is replaced up to the end of its line. Redaction errs on the side of
  removing text;
* `toolDurationMs` is dropped from `strand.update` (contract v0.2, OD-V4: process memory only, never in a
  recording or export);
* `source` is kept as it is: its `evidenceRef` path is relative by contract and its hash is retained;
* each kept event is written in the canonical serialisation, so the output is byte-identical for the same
  input, and the result is a valid loom stream that the viewer can load with `serve --replay`.

The destination follows the SPEC-043 private destination rules: an explicit file name whose parent is an
existing directory owned by the user with no group or other permission bits, reached without any symbolic
link, outside every Git working tree and bare repository, that does not exist yet (a symbolic link counts
as existing). The file is created exclusively with
owner-only permissions and without following a link. An invalid replay or a refused destination raises
`ExportError` before anything is created. The export grants no execution authority and contacts nothing.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from typing import Any

from .view_loom import LoomError, canonical_bytes, parse_stream

PATH_MARKER = "<path>"
OMITTED_KINDS = frozenset({"effort.sample"})

# A path starts as a POSIX absolute or home-relative path (`/x`, `~/x`), a Windows drive path (`C:\x`,
# `C:/x`) or a UNC path (`\\server\x`). The look-behind keeps relative paths such as `runs/a.json` intact;
# a URL path (`https://host/x`) is redacted too, which errs on the side of removing a location.
_START = r"(?:~?/|[A-Za-z]:[\\/]|\\\\)"
_STOP = r"\s\"'`<>|,;()\[\]{}"
# A quoted path runs to the last matching quote on its line; an unquoted one to the end of its line.
_QUOTED_PATH = re.compile(rf"(?P<quote>[\"'`]){_START}[^\r\n]*(?P=quote)")
_ABSOLUTE_PATH = re.compile(rf"(?<![\w.~-])(?P<option>-[A-Za-z])?{_START}[^{_STOP}][^\r\n]*")


class ExportError(ValueError):
    """The replay is invalid or the destination is refused; nothing was written."""


class InvalidReplay(ExportError):
    """The input stream is not a valid loom replay (CLI exit code 1, like `validate`)."""


def redact(value: Any) -> Any:
    """`value` with every absolute-path-like substring of every string replaced by `PATH_MARKER`."""
    if isinstance(value, str):
        value = _QUOTED_PATH.sub(lambda match: f"{match['quote']}{PATH_MARKER}{match['quote']}", value)
        return _ABSOLUTE_PATH.sub(lambda match: f"{match['option'] or ''}{PATH_MARKER}", value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    return value


def export_bytes(data: bytes) -> tuple[bytes, int, int]:
    """Validate a whole stream and return (exported stream, kept events, omitted effort events)."""
    try:
        events = parse_stream(data)
    except LoomError as exc:
        raise InvalidReplay(f"invalid replay: {exc}") from exc
    kept = []
    for event in events:
        if event["kind"] in OMITTED_KINDS:
            continue
        data = redact(event["data"])
        if event["kind"] == "strand.update":
            data.pop("toolDurationMs", None)  # contract v0.2, OD-V4: live only, never exported
        kept.append(dict(event, data=data))
    try:
        body = b"".join(canonical_bytes(event) for event in kept)
    except LoomError as exc:  # a redaction made a field invalid (for example longer than its bound)
        raise ExportError(f"the redacted replay is invalid: {exc}") from exc
    return body, len(kept), len(events) - len(kept)


def _is_repository(directory: Path) -> bool:
    bare = (directory / "HEAD").is_file() and (directory / "objects").is_dir() and (directory / "refs").is_dir()
    return bare or (directory / ".git").exists()


def check_destination(destination: str | os.PathLike[str]) -> Path:
    """Return the absolute destination file, or raise `ExportError` for a refused destination."""
    target = Path(destination).expanduser()
    if not target.name or target.name in (".", ".."):
        raise ExportError("the destination must name a file")
    parent = target.absolute().parent
    try:
        canonical = parent.resolve(strict=True)
        info = canonical.stat()
    except OSError as exc:
        raise ExportError(f"the destination directory is unavailable: {exc.strerror}") from exc
    if canonical != parent:
        raise ExportError("the destination directory must be reached without a symbolic link or `..` (give its real path)")
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ExportError("the destination directory must be a private directory owned by you (no group or other access)")
    if any(_is_repository(candidate) for candidate in (parent, *parent.parents)):
        raise ExportError("the destination must be outside every Git repository")
    return parent / target.name  # an existing file or link is refused by the exclusive, no-follow create


def write_private(target: Path, body: bytes) -> None:
    """Create `target` exclusively, owner-only, without following a link; remove it again on failure."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(target, flags, 0o600)
    except FileExistsError as exc:
        raise ExportError("the destination already exists") from exc
    except OSError as exc:
        raise ExportError(f"cannot create the destination: {exc.strerror}") from exc
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            target.unlink()
        except OSError:
            pass
        raise


def export_replay(data: bytes, destination: str | os.PathLike[str]) -> dict[str, Any]:
    """Export a validated stream to a new private file; nothing is created when anything is refused."""
    body, kept, omitted = export_bytes(data)
    target = check_destination(destination)
    write_private(target, body)
    return {"destination": str(target), "events": kept, "omittedEffortEvents": omitted}


__all__ = ["ExportError", "InvalidReplay", "OMITTED_KINDS", "PATH_MARKER", "check_destination", "export_bytes", "export_replay",
           "redact", "write_private"]
