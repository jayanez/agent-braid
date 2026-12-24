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
sources never read the working tree. Because user configuration is not read,
a user-level ignore file is not applied: an untracked file ignored only there
is observed as a change of a worktree source. A repository that Git accepts
only through a user-level ``safe.directory`` entry fails its first command.
"""

from __future__ import annotations

import os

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
