# SPDX-License-Identifier: AGPL-3.0-only
"""The environment of every Git command a Git analysis runs.

``analysis_environment()`` builds the environment from an allowlist. Nothing
else is inherited, so a ``GIT_DIR``, ``GIT_WORK_TREE``, ``GIT_INDEX_FILE`` or
``GIT_OBJECT_DIRECTORY`` set by a hook or a parent process cannot point the
analysis at another repository.

What the environment does
-------------------------

- Inherits only the variables in ``INHERITED`` (the program search path and
  the temporary-directory variables).
- Reads no system or user configuration and no user attributes file: ``HOME``
  and ``XDG_CONFIG_HOME`` are the null device, ``GIT_CONFIG_GLOBAL`` is the
  null device, and ``GIT_CONFIG_NOSYSTEM`` and ``GIT_ATTR_NOSYSTEM`` are set.
  A filter, external diff, textconv or merge driver defined at user level is
  therefore not defined for the analysis.
- Overrides repository configuration through ``GIT_CONFIG_COUNT``:
  ``core.fsmonitor=false``, ``core.hooksPath`` and ``core.attributesFile`` set
  to the null device.
- Treats every pathspec literally (``GIT_LITERAL_PATHSPECS=1``), ignores
  replace refs, fetches no missing object, takes no optional lock (the index
  is not refreshed on disk) and never prompts.

What it does not do
-------------------

The repository's own configuration is still read. A clean or process filter
defined there would run when Git reads working-tree files, so the adapter
refuses a worktree source of such a repository (``git_adapter``); commit
sources never read the working tree. A repository that Git accepts only
through a user-level ``safe.directory`` entry fails its first command.

Because user configuration is not read, a filter or a line-ending setting
defined only there (a standard Git LFS installation, a user-level
``core.autocrlf``) is not applied: a working-tree file it would normalize
compares as changed when Git has to read its content.

The user's ignore file
----------------------

``user_excludes_file()`` is the one value taken from user configuration. It
runs ``git config --global --includes`` once, outside the analysis
environment, and returns the path of the user's ignore file
(``core.excludesFile``, or Git's default location) when that file exists.
``--includes`` is needed because Git follows no ``include`` directive when a
single configuration file is named; with it, a setting in a file that the
user configuration includes unconditionally (``include.path``) is found.

Conditional includes (``includeIf``) are a known difference from Git. The
command runs in the temporary directory, not in the analysed repository, so
a condition is evaluated there: ``gitdir:`` and ``onbranch:`` have no
repository to match and ``hasconfig:remote.*.url:`` sees no remote. Such a
condition normally does not match, and an ignore file named only in a
conditionally included file is then not applied, although Git would apply it
inside a matching repository. A file ignored only there is reported as a
change.

The adapter passes the path to the command that lists untracked files, and
only when the repository configuration names no ignore file of its own, as
Git does. No other user setting reaches the analysis.
"""

from __future__ import annotations

import os
import subprocess
import tempfile

INHERITED = ("PATH", "TMPDIR", "TEMP", "TMP", "SystemRoot", "PATHEXT")

CONFIG_OVERRIDES = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", os.devnull),
    ("core.attributesFile", os.devnull),
)

FIXED = {
    "HOME": os.devnull,
    "XDG_CONFIG_HOME": os.devnull,
    "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_LITERAL_PATHSPECS": "1",
    "GIT_ALLOW_PROTOCOL": "file",
    "GIT_PROTOCOL_FROM_USER": "0",
}

USER_LOCATION = ("HOME", "XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")


def user_excludes_file() -> str | None:
    """Absolute path of the user's Git ignore file, or ``None`` when there is none to apply."""
    env = {name: os.environ[name] for name in (*INHERITED, *USER_LOCATION) if name in os.environ}
    env.setdefault("PATH", os.defpath)
    env.update({"LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    try:
        process = subprocess.run(
            ["git", "config", "--global", "--includes", "--type=path", "--get", "core.excludesFile"],
            cwd=tempfile.gettempdir(), env=env, capture_output=True, check=False, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if process.returncode == 0:
        path = os.fsdecode(process.stdout).rstrip("\n")
    elif process.returncode == 1 and (env.get("XDG_CONFIG_HOME") or env.get("HOME")):
        # Unset: Git's default is $XDG_CONFIG_HOME/git/ignore, or ~/.config/git/ignore.
        path = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(env["HOME"], ".config"),
                            "git", "ignore")
    else:
        return None
    return path if os.path.isabs(path) and os.path.isfile(path) else None


def analysis_environment() -> dict[str, str]:
    """Return a new environment for the Git commands of one analysis."""
    env = {name: os.environ[name] for name in INHERITED if name in os.environ}
    env.setdefault("PATH", os.defpath)
    env.update(FIXED)
    env["GIT_CONFIG_COUNT"] = str(len(CONFIG_OVERRIDES))
    for index, (key, value) in enumerate(CONFIG_OVERRIDES):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
