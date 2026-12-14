#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# SPEC-086 T017 (REQ-011 / SC-012): owner command for the bounded native attempts of the H1 measurement
# (owner decision 2026-12-13, "Un driver nuevo, acotado y propio de SPEC-086"). Not an authorization.
#
#   scripts/har_otel_h1_run.sh check DRIVER-ARGS...   pre-flight and every no-quota gate; nothing native runs
#   scripts/har_otel_h1_run.sh run DRIVER-ARGS...     the attempts: reads the yes line from /dev/tty first
#
# DRIVER-ARGS are those of scripts/har_otel_h1_run.py (--attempt, --operator-account, --claude, --interpreter,
# --interpreter-root, --config-dir, --run-root, --arena-parent, --out-dir, --lab-root and, after a SPEC-065
# re-qualification, --issuance/--issuance-sha256/--containment-sha256/--host-sha256/--environment and the host
# decision record). --attempts defaults to 20 and is at most 25. Start it the way the T008 lab half is started:
# as the dedicated lab account in its own session, from a Terminal of the operator (it needs a controlling terminal).
#
# The yes line names the attempt count, the HEAD commit of this clean checkout and the SPEC-065 issuance id:
#   yes har-otel-h1 run <attempts> <commit-12> <issuance-12>
# Everything this script creates (TMPDIR and the capture self-check) lives under one `mktemp -d` root that the EXIT
# trap removes, with any process left under it. The laboratory root (--lab-root) is chosen by the owner and is kept:
# it holds the converter inputs and the raw observations. When the run ends the driver prints the capture command
# (scripts/har_otel_capture.py) and the measurement command (scripts/har_otel_h1.py --records); neither is run here.
#
# Exit codes: 0 done; 2 refusal (STOP line or a driver refusal or stop); 6 the temporary root could not be removed;
# 130/143 interrupted.
set -euo pipefail
umask 077

stop() { printf 'STOP: %s\n' "$1" >&2; exit 2; }

MODE=${1:-}
case "$MODE" in
  check|run) shift ;;
  *) stop "usage: scripts/har_otel_h1_run.sh check|run DRIVER-ARGS..." ;;
esac
# The driver refuses abbreviated flags; this script owns these two and refuses them in the owner's arguments.
ARGS=("$@")
for ((i = 0; i < ${#ARGS[@]}; i++)); do
  case "${ARGS[i]}" in
    --attempts)
      value=${ARGS[i + 1]:-}
      [[ "$value" =~ ^[0-9]+$ ]] && [ "$value" -ge 1 ] && [ "$value" -le 25 ] || stop "--attempts must be 1 to 25"
      ;;
    --attempts=*)
      value=${ARGS[i]#--attempts=}
      [[ "$value" =~ ^[0-9]+$ ]] && [ "$value" -ge 1 ] && [ "$value" -le 25 ] || stop "--attempts must be 1 to 25"
      ;;
    --dry-run|--scratch-root|--scratch-root=*) stop "${ARGS[i]} is set by this script, not by the owner" ;;
  esac
done

REPO=$(cd "$(dirname "$0")/.." && pwd -P)
command -v git >/dev/null || stop "git is not on PATH"
command -v python3 >/dev/null || stop "python3 is not on PATH"
[ "$(uname -s)" = Darwin ] || stop "native attempts run on the macOS lab machine only"
[ -z "$(git -C "$REPO" status --porcelain)" ] || stop "the checkout is not clean; commit or remove local changes first"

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
WORK=$(mktemp -d "${TMPDIR:-/tmp}/har-otel-h1.XXXXXX")
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
WORK=$(cd "$WORK" && pwd -P)
printf 'temp root: %s\n' "$WORK" >&2
mkdir -p "$WORK/tmp"
export TMPDIR=$WORK/tmp PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV

EXTRA=(--scratch-root "$WORK/tmp")
[ "$MODE" != check ] || EXTRA+=(--dry-run)
code=0
python3 -u "$REPO/scripts/har_otel_h1_run.py" "${EXTRA[@]}" ${ARGS[@]+"${ARGS[@]}"} || code=$?
exit "$code"
