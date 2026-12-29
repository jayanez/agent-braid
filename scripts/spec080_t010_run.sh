#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# SPEC-080 T010 (REQ-008 / SC-008): one owner command for the held-out runs of the harness skill in Claude Code,
# Codex and OpenCode, with nothing left behind (frozen plan: specs/080-harness-skill-every-host/evidence/
# t010-run-plan.json, whose "ephemeral" section lists what the temporary root holds).
#
#   scripts/spec080_t010_run.sh check                  build + driver --dry-run + --fake-hosts; no host, no model
#   scripts/spec080_t010_run.sh probe DRIVER-ARGS...   build + check + real probe (1 prompt x 1 repetition per host)
#   scripts/spec080_t010_run.sh run DRIVER-ARGS...     build + check + the measured run (10 x 3 per host)
#
# probe and run refuse since 2026-12-28: T010 is closed, and this command does not reserve its sessions in the ledger of
# scripts/beta_session_ledger.py (#2054). What they did is kept below as the record of the closed runs.
#
# DRIVER-ARGS are passed to scripts/spec080_heldout_runs.py --real, for example
#   --keys-from-keychain --auth token --model claude-code=claude-sonnet-5-5 --model codex=gpt-6.2-sol \
#   --model opencode=claude-agent/claude-sonnet-5-5 --opencode-bin "<OpenCode 2.6 or newer CLI>" \
#   --codex-bin "$(command -v codex)"
# (--codex-bin: the driver's default Codex is ChatGPT.app's bundled build, which is not the verified 0.170.0; the dry run
# below runs the chosen binary with --version, prints its path and version before the yes line, and refuses any other
# version before a host starts. `check` uses the codex found on PATH, if any.)
# (--auth token: Claude Code and OpenCode, through its Claude Agent provider, use the subscription OAuth token from the
# keychain and no API key; Codex keeps its API key. The OpenCode on PATH may predate the Claude Agent provider (2.1.4 has
# none): OpenCode.app bundles one that has it, under "$HOME/Library/Application Support/rune-opencode.stable/cli/<version>/opencode-cli".)
#
# Codex code-mode cells are parsed with the vendored Acorn (scripts/vendor/acorn, ADR 0048) under node 18 or newer, which
# must be on PATH; the dry run in `check` verifies the parser file, its version and a benign and a bypass cell.
#
# Everything the command creates lives under one `mktemp -d` root that the EXIT trap removes (a clone of this
# checkout at HEAD, the uv cache and uv-managed CPython 3.12, the build and TMPDIR). The only files written outside
# it are the measured evidence files of `run`, in this checkout's evidence directory, and the probe's private lab
# directory: $HOME/.agent-braid-lab/spec080-t010/probe-*, mode 0700, outside the repository and never committed.
# The probe keeps there its redacted transcripts and stderr and its result JSONs; `run` keeps no transcripts.
# probe and run read the owner's yes line from the terminal (/dev/tty) before any host starts. Stop a run with
# Ctrl-C (it reaches the whole process group); a signal sent to this script alone waits for the current step.
#
# Exit codes: 0 done; 2 refusal (STOP line, or a driver refusal); 3 safety stop; 4 secret leak; 5 declared limit;
# 6 the temporary root or a process under it could not be removed (the path is printed); 7 a step before any host
# failed (clone, build, dry run or fake-host self-test; its output is above); 130/143 interrupted.
set -euo pipefail
umask 077

stop() { printf 'STOP: %s\n' "$1" >&2; exit 2; }

MODE=${1:-}
case "$MODE" in
  check) shift; [ "$#" -eq 0 ] || stop "check takes no driver arguments" ;;
  probe|run) shift ;;
  *) stop "usage: scripts/spec080_t010_run.sh check | probe DRIVER-ARGS... | run DRIVER-ARGS..." ;;
esac
# The driver refuses abbreviated flags (allow_abbrev=False); prefixes are refused here as well.
for arg in "$@"; do
  case "$arg" in
    --d*|--fa*|--rea*|--pl*|--ou*|--ov*|--tr*|--l*|--rep*|--ho*)
      stop "$arg is set by this script, not by the owner" ;;
  esac
done

[ "$MODE" = check ] || stop "T010 is closed, and this command reserves no session in the ledger; use scripts/beta_host_launch.py"

REPO=$(cd "$(dirname "$0")/.." && pwd -P)
EVIDENCE=$REPO/specs/080-harness-skill-every-host/evidence
REAL_HOME=$HOME
command -v uv >/dev/null || stop "uv is not on PATH"
command -v git >/dev/null || stop "git is not on PATH"
command -v node >/dev/null || stop "node is not on PATH (the Codex cell parser runs under node)"
NODE_VERSION=$(node --version) || stop "node --version failed"
case "$NODE_VERSION" in
  v[0-9].*|v1[0-7].*) stop "node 18 or newer is required (found $NODE_VERSION)" ;;
  v[0-9]*) ;;
  *) stop "unexpected node version output: $NODE_VERSION" ;;
esac
printf 'node: %s\n' "$NODE_VERSION" >&2
[ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || stop "the frozen plan builds the macos-arm64 runtime only"
[ -z "$(git -C "$REPO" status --porcelain)" ] || stop "the checkout is not clean; commit or remove local changes first"
COMMIT=$(git -C "$REPO" rev-parse HEAD)
if [ "$MODE" = run ]; then
  for stem in claude codex opencode; do
    [ ! -e "$EVIDENCE/heldout-$stem.json" ] || stop "heldout-$stem.json exists; a measured run is never repeated"
  done
fi

cleanup() {
  local code=$? pids
  set +e
  trap - EXIT INT TERM HUP
  pids=$(pgrep -f -- "$WORK")
  if [ -n "$pids" ]; then
    printf 'cleanup: stopping leftover processes %s\n' "${pids//$'\n'/ }" >&2
    kill $pids 2>/dev/null; sleep 1; kill -9 $pids 2>/dev/null; sleep 1
  fi
  chmod -R u+w "$WORK" 2>/dev/null
  rm -rf "$WORK" 2>/dev/null
  if [ -e "$WORK" ] || pgrep -f -- "$WORK" >/dev/null; then
    printf 'CLEANUP FAILED: %s or a process under it is still present (exit was %s); remove it by hand\n' \
      "$WORK" "$code" >&2
    exit 6
  fi
  printf 'cleanup: removed %s (exists: no)\n' "$WORK" >&2
  exit "$code"
}
WORK=$(mktemp -d "${TMPDIR:-/tmp}/spec080-t010.XXXXXX")
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
WORK=$(cd "$WORK" && pwd -P)
export SPEC080_WORK_ROOT="$WORK"
printf 'temp root: %s\n' "$WORK" >&2

mkdir -p "$WORK/tmp" "$WORK/home" "$WORK/build"
export TMPDIR=$WORK/tmp UV_CACHE_DIR=$WORK/uv-cache UV_PYTHON_INSTALL_DIR=$WORK/uv-python \
  UV_PYTHON_BIN_DIR=$WORK/uv-bin UV_TOOL_DIR=$WORK/uv-tools UV_TOOL_BIN_DIR=$WORK/uv-bin \
  UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1 PYTHONDONTWRITEBYTECODE=1
unset VIRTUAL_ENV PYTHONPATH PYTHONHOME UV_PROJECT_ENVIRONMENT
PY=(uv run --no-project --isolated --python 3.12)
SRC=$WORK/src
OUT=$WORK/build/marketplace
PLUGIN=$OUT/plugins/agent-braid

# BEGIN make_probe_lab
# The probe keeps its redacted transcripts and stderr in a private directory under the owner's home, never in the
# repository and never under $WORK (the EXIT trap removes only $WORK). Sets LAB.
make_probe_lab() {
  local parent=$HOME/.agent-braid-lab/spec080-t010 real_repo
  # Only directories this script creates get mode 0700; an existing $HOME/.agent-braid-lab keeps its mode.
  [ -d "$HOME/.agent-braid-lab" ] || mkdir -m 0700 "$HOME/.agent-braid-lab" || stop "cannot create the lab root"
  [ -d "$parent" ] || mkdir -m 0700 "$parent" || stop "cannot create $parent"
  LAB=$(mktemp -d "$parent/probe-XXXXXX") || stop "cannot create the probe lab directory"
  chmod 0700 "$LAB"
  LAB=$(cd "$LAB" && pwd -P)
  real_repo=$(cd "$REPO" && pwd -P)
  case "$LAB/" in
    "$real_repo"/*) rmdir "$LAB"; stop "the probe lab directory would be inside the repository" ;;
  esac
  mkdir -m 0700 "$LAB/transcripts" "$LAB/probe"
}
# END make_probe_lab

step() {  # step NAME CMD...: a failure before any host exits 7 with the step's name and status
  local name=$1 status=0
  shift
  "$@" || status=$?
  [ "$status" -eq 0 ] || { printf 'STOP: %s failed (exit %s)\n' "$name" "$status" >&2; exit 7; }
}
driver() { (cd "$SRC" && "${PY[@]}" -- python -m scripts.spec080_heldout_runs "$@"); }
build() {
  git clone -q --no-local --no-checkout "$REPO" "$SRC" && git -C "$SRC" checkout -q --detach "$COMMIT" \
    && (cd "$SRC" && HOME=$WORK/home "${PY[@]}" --with build --with setuptools --with pip -- \
          python scripts/build_native_plugin.py --output "$OUT" --cache "$WORK/build/cache" --platform macos-arm64) >&2
}

printf 'build: candidate %s\n' "$COMMIT" >&2
step build build
# The build ran with a temporary HOME, so its own builder-path check did not cover the real one; check it here.
found=0; LC_ALL=C grep -rqF -- "$REAL_HOME" "$OUT" || found=$?
[ "$found" -eq 1 ] || stop "the build names the builder's home directory, or the check could not read it"
# The Codex binary the dry run verifies is the one the real run will use: --codex-bin of the owner's arguments, else (check) PATH.
CODEX_ARGS=()
if [ "$MODE" = check ]; then
  codex_path=$(command -v codex || true)
  [ -z "$codex_path" ] || CODEX_ARGS=(--codex-bin "$codex_path")
else
  prev=
  for arg in "$@"; do
    [ "$prev" != --codex-bin ] || CODEX_ARGS=(--codex-bin "$arg")
    case "$arg" in --codex-bin=*) CODEX_ARGS=(--codex-bin "${arg#--codex-bin=}") ;; esac
    prev=$arg
  done
fi
step "dry run" driver --dry-run --plugin-dir "$PLUGIN" ${CODEX_ARGS[@]+"${CODEX_ARGS[@]}"}
step "fake-host self-test" driver --fake-hosts --output-dir "$WORK/fake"
printf 'check: dry run and fake-host pipeline passed\n' >&2
[ "$MODE" != check ] || exit 0

if [ "$MODE" = probe ]; then
  sessions="3 first attempts + at most 3 retries (1 prompt x 1 repetition x 3 hosts)"
else
  sessions="90 first attempts + at most 90 retries (10 prompts x 3 repetitions x 3 hosts)"
fi
YES="yes spec080 t010 $MODE ${COMMIT:0:12}"
printf '\nSPEC-080 T010 %s on %s\n  sessions: %s\n  driver args: %s\n' "$MODE" "$COMMIT" "$sessions" "$*" >&2
answer=
{ exec 3</dev/tty; } 2>/dev/null || stop "no terminal to read the yes line from; run this in Terminal.app"
printf 'Type exactly "%s" to start; anything else stops: ' "$YES" >&2
IFS= read -r answer <&3 || answer=
exec 3<&-
[ "$answer" = "$YES" ] || stop "no yes line; no host started"

code=0
if [ "$MODE" = probe ]; then
  make_probe_lab
  printf 'probe lab directory: %s\n' "$LAB" >&2
  results=$WORK/probe
  driver --real --plugin-dir "$PLUGIN" --limit-prompts 1 --repetitions 1 --output-dir "$results" \
    --transcripts-dir "$LAB/transcripts" "$@" || code=$?
  for f in "$results"/heldout-*-probe.json; do
    [ -e "$f" ] || continue
    (cd "$SRC" && "${PY[@]}" -- python -c 'import sys; from pathlib import Path; from scripts.spec080_heldout_runs import scrub_copy; scrub_copy(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), [Path(sys.argv[4])])' \
      "$f" "$LAB/probe/$(basename "$f")" "$REAL_HOME" "$WORK") || printf 'could not copy %s into the lab\n' "$f" >&2
  done
  printf 'probe lab directory: %s\n' "$LAB" >&2
else
  results=$EVIDENCE
  driver --real --plugin-dir "$PLUGIN" --output-dir "$results" --transcripts-dir "$WORK/transcripts" "$@" || code=$?
fi
# One line per host: its status, limit and summary, or that the driver wrote no file for it.
"${PY[@]}" -- python - "$results" "$MODE" "$code" <<'EOF' || printf 'result summary failed (driver exit %s)\n' "$code" >&2
import json, pathlib, sys
results, mode, code = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
for stem in ("claude", "codex", "opencode"):
    path = results / f"heldout-{stem}{'-probe' if mode == 'probe' else ''}.json"
    if not path.exists():
        print(json.dumps({"file": path.name, "written": False}))
        continue
    d = json.loads(path.read_text())
    print(json.dumps({"file": path.name, "written": True, "status": d.get("status", "ran"), "measured": d.get("measured"),
                      "limit": d.get("limit"), "summary": d.get("summary")}, sort_keys=True))
if code != "0":
    print(f"INCOMPLETE: driver exit {code}", file=sys.stderr)
EOF
[ "$MODE" = probe ] || printf 'evidence directory: %s (raw transcripts are deleted with the temp root)\n' \
  "${EVIDENCE#"$REPO"/}" >&2
exit "$code"
