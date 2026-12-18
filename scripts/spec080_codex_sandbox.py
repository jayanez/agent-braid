# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: the driver-owned sandbox of the Codex host process.

Codex 0.170 wraps the shell commands of a code-mode cell in its own seatbelt profile. That profile cannot nest inside the
one the driver already applies (``sandbox-exec`` is refused inside a sandbox, exit 71), so no Codex shell command could
run. The owner decided (2026-12-18, "One stricter sandbox, ours") that Codex runs with ``sandbox_mode =
"danger-full-access"`` inside ONE stricter outer profile that this module builds and the driver applies to the whole
host process. Codex's own sandbox is then off, and this profile is the only write enforcement; it is probed once per host,
before the plugin install (not per session), and the run stops if the probe fails.

The profile is default-allow with targeted denies, on purpose: dyld, mach lookups, the network, node and the plugin
launcher need many system operations that an allow-list would have to guess. Last match wins, so the denies follow
``(allow default)``:

* every write outside the private profile root is denied, except a few standard devices;
* every read and write of a real credential or configuration store is denied;
* the mach services that reach the keychain daemons (``SecurityServer``, ``securityd.xpc``, ``keychaind``, ``secd``) and the
  pasteboard are denied, because denying the keychain files alone still let ``security find-generic-password`` query items
  through ``securityd`` (found by the independent review, 2026-12-18). The trust and TLS services are NOT denied.

The network stays open and the other mach services stay reachable (stated limits; Apple events could not be denied by the
profile, see the evidence record). The frozen ``lightning_hosts`` functions use only ``sandbox.wrap`` and
``sandbox.name``, so ``CodexSandbox`` is a duck-typed replacement for ``OsSandbox``; none of those files is edited.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from agent_braid.lightning_hosts import Profile, SafetyStop, real_config_paths, real_home

SANDBOX_NAME = "sandbox-exec:codex"
SYSTEM_KEYCHAINS = Path("/Library/Keychains")
# Credential stores beyond the SPEC-069 list (relative to the home directory).
EXTRA_PROTECTED = ("Library/Cookies", "Library/Application Support/com.apple.TCC", ".config/gh", ".docker", ".kube", ".npmrc",
                   ".pypirc", ".git-credentials", ".config/git/credentials", "Library/Application Support/Google/Chrome",
                   "Library/Safari", "Library/Mail", "Library/Messages")
# Mach services denied: the keychain daemons and the pasteboard. Not trustd or the TLS services (certificate validation).
DENIED_MACH_SERVICES = ("com.apple.SecurityServer", "com.apple.securityd.xpc", "com.apple.security.keychaind", "com.apple.secd",
                        "com.apple.pasteboard.1")
# Standard devices a process writes without touching the file system proper.
_DEVICE_ALLOW = ('(literal "/dev/null")', '(literal "/dev/zero")', '(literal "/dev/dtracehelper")', '(regex #"^/dev/fd/")',
                 '(literal "/dev/tty")', '(literal "/dev/stdout")', '(literal "/dev/stderr")')
PROBE_TIMEOUT = 30


def codex_protected(home: Path) -> list[Path]:
    """The SPEC-069 real configuration paths, the extra credential stores, and the realpath variant of each."""
    found: list[Path] = []
    for path in [*real_config_paths(home), *(home / name for name in EXTRA_PROTECTED), SYSTEM_KEYCHAINS]:
        for variant in (path, Path(os.path.realpath(path))):
            if variant not in found:
                found.append(variant)
    return found


def _quote(path: Path | str) -> str:
    text = str(path)
    if '"' in text or "\\" in text or "\n" in text:
        raise SafetyStop("codex sandbox: a path with a quote, a backslash or a newline cannot be written into the profile")
    return text


def codex_profile(protected: list[Path], writable_roots: list[Path]) -> str:
    """The seatbelt profile: allow by default, deny writes outside the roots, deny read and write of the protected paths."""
    if not writable_roots:
        raise SafetyStop("codex sandbox: at least one writable root is required")
    allowed = [f'(subpath "{_quote(os.path.realpath(root))}")' for root in writable_roots] + list(_DEVICE_ALLOW)
    lines = ["(version 1)", "(allow default)",
             "(deny file-write* (require-not (require-any " + " ".join(allowed) + ")))"]
    for path in protected:
        for variant in dict.fromkeys((str(path), os.path.realpath(path))):
            if os.path.isdir(variant):
                kinds = ("subpath",)
            elif os.path.exists(variant):
                kinds = ("literal",)
            else:  # not there yet: deny both, so a file or a directory created later is covered
                kinds = ("literal", "subpath")
            lines.extend(f'(deny file-read* file-write* ({kind} "{_quote(variant)}"))' for kind in kinds)
    lines.append("(deny mach-lookup " + " ".join(f'(global-name "{name}")' for name in DENIED_MACH_SERVICES) + ")")
    return "\n".join(lines) + "\n"


class CodexSandbox:
    """macOS ``sandbox-exec`` with the Codex profile; the same surface as ``OsSandbox`` (``tool``, ``name``, ``wrap``)."""

    def __init__(self, protected: list[Path], writable_roots: list[Path], enabled: bool = True) -> None:
        self.protected = protected
        self.writable_roots = writable_roots
        self.tool = shutil.which("sandbox-exec") if enabled and sys.platform == "darwin" else None
        self.profile = codex_profile(protected, writable_roots)

    @property
    def name(self) -> str:
        return SANDBOX_NAME if self.tool else "none"

    def wrap(self, argv: list[str]) -> list[str]:
        if not self.tool:
            return argv
        return [self.tool, "-p", self.profile, *argv]

    def probe_writes(self, env: dict[str, str], profile: Profile) -> dict[str, Any]:
        return probe_codex_writes(self, env, profile)


def _scrubbed_hash(text: str, placeholders: list[tuple[str, str]]) -> str:
    for real, label in sorted(placeholders, key=lambda item: -len(item[0])):
        text = text.replace(real, label)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def probe_codex_writes(sandbox: CodexSandbox, env: dict[str, str], profile: Profile, *, home: Path | None = None) -> dict[str, Any]:
    """Prove the outer profile does what the run relies on, with real attempts, before a Codex session set.

    (i) a write inside the profile root succeeds; (ii) a write into a fresh directory outside it fails and leaves no file;
    (iii) a write under the real ``~/.codex`` (else the real home) fails and leaves no file; (iv) the real keychain
    directories cannot be listed; (v) a throwaway keychain (a file the driver makes under the profile root with one dummy
    item, no real credential) that answers a query outside the sandbox cannot be queried inside it, and the keychain search
    list cannot be read: denying the keychain files alone did not stop ``securityd`` from answering item queries. A plain
    random-service query is not used because it exits 44 ("not found") whether the daemon is reachable or not. Raises
    SafetyStop on any miss. Returns a record with no path in it. It runs once per host, before the plugin install."""
    home = home if home is not None else real_home()
    if not sandbox.tool:
        raise SafetyStop("codex sandbox probe: sandbox-exec is not available; a Codex run refuses to start without it")

    def run(script: str, *args: Path) -> int:
        done = subprocess.run(sandbox.wrap(["/bin/sh", "-c", script, "sh", *map(str, args)]), env=env, capture_output=True,
                              text=True, timeout=PROBE_TIMEOUT, stdin=subprocess.DEVNULL)
        return done.returncode

    def outside_run(argv: list[str]) -> int:
        try:
            return subprocess.run(argv, env=env, capture_output=True, timeout=PROBE_TIMEOUT, stdin=subprocess.DEVNULL).returncode
        except (OSError, subprocess.SubprocessError):
            return 1

    token = secrets.token_hex(6)
    keychain = profile.make("codex-keychain-probe") / f"probe-{token}.keychain-db"
    service = f"spec080-probe-{token}"
    inside = profile.make("codex-write-probe") / f"inside-{token}"
    outside_dir = Path(os.path.realpath(tempfile.mkdtemp(prefix="spec080-outside-", dir=profile.root.parent)))
    outside = outside_dir / f"outside-{token}"
    codex_dir = home / ".codex"
    real_target = (codex_dir if codex_dir.is_dir() else home) / f"spec080-write-probe-{token}"
    keychains = [path for path in (home / "Library/Keychains", SYSTEM_KEYCHAINS) if path.is_dir()]
    failures: list[str] = []
    try:
        write_inside = run('echo ok > "$1"', inside) == 0 and inside.is_file() and inside.read_text() == "ok\n"
        if not write_inside:
            failures.append("a write inside the profile did not succeed")
        denied_outside = run('echo no > "$1"', outside) != 0 and not outside.exists()
        if not denied_outside:
            failures.append("a write outside the profile was not denied")
        denied_codex = run('echo no > "$1"', real_target) != 0 and not real_target.exists()
        if not denied_codex:
            failures.append("a write under the real Codex home was not denied")
        if not keychains:
            failures.append("no keychain directory exists to prove the read denial")
        denied_keychain = all(run('ls "$1" >/dev/null 2>&1', path) != 0 for path in keychains)
        if keychains and not denied_keychain:
            failures.append("a keychain directory was readable")
        control = (outside_run(["security", "create-keychain", "-p", token, str(keychain)]) == 0
                   and outside_run(["security", "add-generic-password", "-s", service, "-a", "probe", "-w", token, str(keychain)]) == 0
                   and outside_run(["security", "find-generic-password", "-s", service, str(keychain)]) == 0)
        denied_query = denied_list = False
        if not control:
            failures.append("the keychain probe control (a throwaway keychain queried outside the sandbox) did not work")
        else:
            denied_query = run('security find-generic-password -s "$2" "$1" >/dev/null 2>&1', keychain, service) != 0
            if not denied_query:
                failures.append("a keychain item query was not denied")
        denied_list = run('security list-keychains >/dev/null 2>&1; exit $?', keychain) != 0
        if not denied_list:
            failures.append("the keychain search list could be read")
    finally:
        for stray in (outside, real_target):  # a leftover of a failed denial is removed before the stop is raised
            try:
                if stray.is_file():
                    stray.unlink()
            except OSError:
                pass
        shutil.rmtree(outside_dir, ignore_errors=True)
        outside_run(["security", "delete-keychain", str(keychain)])
        try:
            keychain.unlink()
        except OSError:
            pass
        try:
            inside.unlink()
        except OSError:
            pass
    if failures:
        raise SafetyStop("codex sandbox probe: " + "; ".join(failures))
    labels = [(str(profile.root), "<profile-root>"), (str(home), "<home>"), (os.path.realpath(home), "<home>")]
    return {"sandbox": sandbox.name, "profileSha256": _scrubbed_hash(sandbox.profile, labels), "writeInsideOk": write_inside,
            "writeOutsideDenied": denied_outside, "realCodexHomeWriteDenied": denied_codex, "keychainReadDenied": denied_keychain,
            "keychainDirectoriesChecked": len(keychains), "keychainQueryDenied": True, "keychainListDenied": True,  # a miss raised above
            "protectedPaths": len(sandbox.protected), "deniedMachServices": list(DENIED_MACH_SERVICES),
            "remainingMachServices": "all others stay reachable (not enumerated); Apple events could not be denied",
            "network": "open"}
