#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# SPEC-080 cycle 2 (T020): the only command that starts a T021 or T023 batch. One authorization record, one batch.
#
#   scripts/spec080_cycle2_run.sh --authorization RECORD [--check] [--claude-bin P] [--codex-bin P] [--opencode-bin P]
#   scripts/spec080_cycle2_run.sh --authorization RECORD --verify-results
#
# The conditions C0 to C9 of evidence/delegated-decisions-20261222.md are enforced by scripts/spec080_cycle2.py, before the
# build (gate), after it (dry-run) and again right before the first session (run). Any refusal starts no host. The
# record is committed and pushed, so there is no yes line. --check stops after the dry run. --verify-results checks the
# committed results before their push and starts nothing.
#
# The build runs in a clone of HEAD under one `mktemp -d` root that the EXIT trap removes, with the Python, pip and setuptools of
# the record. Written outside it: the ledger, the evidence and the batch record in this checkout (commit them as one commit
# and run --verify-results), and the start marker, a cleanup-failed marker and the redacted development and probe transcripts in
# $HOME/.agent-braid-lab/spec080-cycle2, which is never committed.
#
# Exit codes: 0 done; 1 driver exception; 2 refusal; 3 safety stop; 4 secret leak; 5 declared limit; 6 the temporary root
# could not be removed; 7 a step before any host failed; 8 budget stop; 130/143 interrupted.
set -euo pipefail
umask 077

stop() { printf 'STOP: %s\n' "$1" >&2; exit 2; }

ACTION=batch AUTHORIZATION='' BINS=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --authorization) [ "$#" -ge 2 ] && [ -z "$AUTHORIZATION" ] || stop "--authorization takes one record, once"; AUTHORIZATION=$2; shift 2 ;;
    --claude-bin|--codex-bin|--opencode-bin) [ "$#" -ge 2 ] || stop "$1 takes a path"; BINS+=("$1" "$2"); shift 2 ;;
    --check|--verify-results) [ "$ACTION" = batch ] || stop "one of --check and --verify-results"; ACTION=${1#--}; shift ;;
    *) stop "unknown argument $1; the record sets everything else" ;;
  esac
done
[ -n "$AUTHORIZATION" ] || stop "--authorization RECORD is required"
[ -f "$AUTHORIZATION" ] || stop "no such record: $AUTHORIZATION"
AUTHORIZATION=$(cd "$(dirname "$AUTHORIZATION")" && pwd -P)/${AUTHORIZATION##*/}

REPO=$(cd "$(dirname "$0")/.." && pwd -P)
REAL_HOME=$HOME
LAB=$HOME/.agent-braid-lab/spec080-cycle2
for tool in uv git node; do command -v "$tool" >/dev/null || stop "$tool is not on PATH"; done
NODE_VERSION=$(node --version) || stop "node --version failed"
case "$NODE_VERSION" in
  v[0-9].*|v1[0-7].*) stop "node 18 or newer is required (found $NODE_VERSION)" ;;
  v[0-9]*) ;;
  *) stop "unexpected node version output: $NODE_VERSION" ;;
esac
[ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || stop "only the macos-arm64 runtime is built"
[ -z "$(git -C "$REPO" status --porcelain --untracked-files=all)" ] || stop "the checkout is not clean"
COMMIT=$(git -C "$REPO" rev-parse HEAD)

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
    printf 'CLEANUP FAILED: %s or a process under it is still present (exit was %s)\n' "$WORK" "$code" >&2
    # S080-D12: the ledger is closed by now, so a marker stops this record, and the measured run after a probe.
    if [ -n "${RUN_CALLED:-}" ]; then
      mkdir -p "$LAB/cleanup-failed" && printf '%s\n' "$COMMIT" >"$LAB/cleanup-failed/$(basename "$AUTHORIZATION" .json)"
    fi
    exit 6
  fi
  exit "$code"
}
WORK=$(mktemp -d "${TMPDIR:-/tmp}/spec080-cycle2.XXXXXX")
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
WORK=$(cd "$WORK" && pwd -P)
export SPEC080_WORK_ROOT=$WORK
mkdir -p "$WORK/tmp" "$WORK/home" "$WORK/build"
export TMPDIR=$WORK/tmp UV_CACHE_DIR=$WORK/uv-cache UV_PYTHON_INSTALL_DIR=$WORK/uv-python \
  UV_PYTHON_BIN_DIR=$WORK/uv-bin UV_TOOL_DIR=$WORK/uv-tools UV_TOOL_BIN_DIR=$WORK/uv-bin \
  UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1 PYTHONDONTWRITEBYTECODE=1
unset VIRTUAL_ENV PYTHONPATH PYTHONHOME UV_PROJECT_ENVIRONMENT
PY=(uv run --no-project --isolated --python 3.12)
SRC=$WORK/src
OUT=$WORK/build/marketplace

driver() {  # driver COMMAND ARGS...: the checks run from the clone and read refs, ledger and evidence in this checkout
  local command=$1
  shift
  cd "$SRC" && exec "${PY[@]}" -- python -m scripts.spec080_cycle2 "$command" --authorization "$AUTHORIZATION" \
    --repository "$REPO" --lab-dir "$LAB" "$@"
}
cycle2() { (driver "$@"); }
build() {
  (cd "$SRC" && HOME=$WORK/home PIP_CONSTRAINT=$WORK/constraints.txt "${PY[@]}" --with build -- \
    python scripts/build_native_plugin.py --output "$OUT" --cache "$WORK/build/cache" --platform macos-arm64) >&2
}

git clone -q --no-local --no-checkout "$REPO" "$SRC" && git -C "$SRC" checkout -q --detach "$COMMIT" || exit 7
if [ "$ACTION" = verify-results ]; then
  cycle2 verify-results
  exit
fi

GATE=$(cycle2 gate) || { code=$?; printf '%s\n' "$GATE"; exit "$code"; }
printf '%s\n' "$GATE"
FIELDS=$("${PY[@]}" -- python -c '
import json, sys
gate = json.loads(sys.argv[1])
print(*(gate["toolchain"][k] for k in ("python", "pip", "setuptools")), gate["mode"] + ":" + ",".join(gate["hosts"]))' "$GATE") || exit 7
read -r PYTHON PIP SETUPTOOLS BATCH <<<"$FIELDS"
printf 'pip==%s\nsetuptools==%s\n' "$PIP" "$SETUPTOOLS" >"$WORK/constraints.txt"
PY=(uv run --no-project --isolated --python "$PYTHON" --with "pip==$PIP" --with "setuptools==$SETUPTOOLS")
build || { printf 'STOP: build failed\n' >&2; exit 7; }
# The build ran with a temporary HOME, so its own builder-path check did not cover the real one.
found=0; LC_ALL=C grep -rqF -- "$REAL_HOME" "$OUT" || found=$?
[ "$found" -eq 1 ] || stop "the build names the builder's home directory, or the check could not read it"

ARGS=(--plugin-dir "$OUT/plugins/agent-braid" --receipt "$WORK/receipt.json" ${BINS[@]+"${BINS[@]}"})
cycle2 dry-run "${ARGS[@]}"
(cd "$SRC" && "${PY[@]}" -- python -m scripts.spec080_heldout_runs --fake-hosts --output-dir "$WORK/fake") >&2 \
  || { printf 'STOP: fake-host self-test failed\n' >&2; exit 7; }
[ "$ACTION" = batch ] || exit 0

[ "$BATCH" != dev:codex ] || ARGS+=(--no-retry)  # S080-D2 item 7
RUN_CALLED=1
# bash runs a trap only after a foreground child has ended, so the driver runs in the background and the launcher waits for it.
# The first signal is forwarded as SIGTERM, which uv passes on. The driver then closes the ledger and its exit code is returned.
# A launcher that was itself started with a signal ignored (nohup, or SIGINT in a shell background job) cannot trap it: use SIGTERM.
# The trap comes before the start and reads $!, which bash sets with the start: no signal finds a driver that it cannot reach.
FORWARDED=''
forward() {
  trap '' INT TERM HUP
  set +u  # $! is unset before the start
  [ -n "$!" ] || exit 143
  ! kill -TERM "$!" 2>/dev/null || FORWARDED=1
}
trap forward INT TERM HUP
driver run "${ARGS[@]}" &
DRIVER=$!
code=0
wait "$DRIVER" || code=$?
if [ -n "$FORWARDED" ]; then  # the signal ended the first wait
  code=0
  wait "$DRIVER" || code=$?
fi
exit "$code"
