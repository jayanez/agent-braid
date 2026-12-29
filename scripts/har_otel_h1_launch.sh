#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
#
# SPEC-086 T018 (REQ-011 / SC-012) lab launcher for the T017 H1 driver (owner decisions of 2026-12-16 and 2026-12-17,
# specs/086-harness-otel-telemetry/evidence/owner-decisions-20261216.md).
#
# Root-owned launcher that starts the H1 driver (scripts/har_otel_h1_run.py) as the dedicated account in that
# account's OWN audit session without a graphical login: `launchctl asuser <uid>` (launchd manager `Background`), the
# session kind of the SPEC-065 issuance of 2026-12-15. It is a sibling of the SPEC-048 T008 launcher
# (scripts/har_t008_launch.sh), which stays unchanged: the shared helpers and the root half are byte-identical to it
# (after the names), and tests/test_har_otel_h1_launch.py keeps them so. The driver starts from the root-owned code copy
# with the pinned interpreter under `-B -I`, so the SPEC-065 pre-flight passes (supervisor, root-owned code tree).
#
# It is NOT an authorization and it decides nothing: every check stays in the driver and the backend (window of the
# issuance, D2 caps, issued-record expiry, session-own, environment hash, MDRV-04 guard).
# This repository copy is a template. scripts/har_otel_h1_install.sh installs a copy with the pins below filled in,
# as root:wheel 0755, at /usr/local/libexec/braid/h1-launch.sh. The installed copy reads no other file for its
# configuration (no source, no environment), and refuses to run from any other path. The code copy it starts is
# attested by that install chain (the commit pinned below names the copy, `repo-<7 hex>`); the driver is given the
# pinned commit (--commit) because the copy has no .git.
#
# Usage (as root, through sudo, from any Terminal of the operator):
#   sudo /usr/local/libexec/braid/h1-launch.sh check ATTEMPT    driver --dry-run, then `claude auth status` with
#                                                                the token and an empty config (no model, no quota)
#   sudo /usr/local/libexec/braid/h1-launch.sh run ATTEMPT      the H1 run: 20 serial Haiku attempts; asks only for
#                                                                the yes line (the orchestrator supplies the usage
#                                                                readings, owner decision OD-9 of 2026-12-17)
#   sudo /usr/local/libexec/braid/h1-launch.sh export ATTEMPT   the metadata-only capture of the laboratory root of
#                                                                ATTEMPT, published as records-ATTEMPT
# check and export may be allowed without a password by a narrow sudoers rule; run is never in that rule.
# One lab step at a time: every mode holds an exclusive lock (lockf(1)) for its whole life on the SAME root-owned
# file as the T008 and T009 launchers, so no other lab step can start beside it on the shared lab account.
# Results are published by the lab account into its own directory /Users/Shared/braid-h1-lab (dry-run.json, auth.txt,
# run-ATTEMPT.txt, export-ATTEMPT.json, records-ATTEMPT/): owned by braidlab, mode 755, every file written to a fresh
# temporary name there and renamed into place, so no path another user can plant is ever followed. The raw laboratory
# root (observations) stays in the lab account's home; only the redacted records leave it, after a token screen.
# Exit codes: 2 for a refusal of this launcher (STOP line); otherwise the driver's own exit code.
set -u -o pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
umask 077

# --- pins, filled in at install time (scripts/har_otel_h1_install.sh); a placeholder left here refuses -------
COMMIT='@COMMIT@'
CLAUDE_SHA256='@CLAUDE_SHA256@'
PYTHON_SHA256='@PYTHON_SHA256@'
SANDBOX_EXEC_SHA256='@SANDBOX_EXEC_SHA256@'
OPERATOR_ACCOUNT='@OPERATOR_ACCOUNT@'

ACCOUNT=braidlab
BRAID=/usr/local/libexec/braid
INSTALLED=$BRAID/h1-launch.sh
LAB_HOME=/Users/$ACCOUNT
PUB=/Users/Shared/braid-h1-lab
LOCK=$BRAID/.t009-launch.lock  # shared with the T008, T009 and T014 launchers: one lab step at a time on the lab account

stop() { printf 'STOP: %s\n' "$1" >&2; exit 2; }

valid_mode() { case "$1" in check|run|export) return 0 ;; *) return 1 ;; esac; }
valid_attempt() { [[ "$1" =~ ^h1-[0-9]{8}[a-z]$ ]]; }

check_pins() {
  [[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || stop "pins not installed (COMMIT); install the launcher with har_otel_h1_install.sh"
  local h
  for h in "$CLAUDE_SHA256" "$PYTHON_SHA256" "$SANDBOX_EXEC_SHA256"; do
    [[ "$h" =~ ^[0-9a-f]{64}$ ]] || stop "pins not installed (a SHA-256); install the launcher with har_otel_h1_install.sh"
  done
  [[ "$OPERATOR_ACCOUNT" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] && [ "$OPERATOR_ACCOUNT" != "$ACCOUNT" ] \
    || stop "pins not installed (OPERATOR_ACCOUNT); install the launcher with har_otel_h1_install.sh"
}

# root-owned, not writable by group or other: the file and every directory above it
root_owned() {
  local path=$1 owner mode
  while :; do
    [ -e "$path" ] && [ ! -L "$path" ] || return 1
    owner=$(stat -f '%u' "$path") && mode=$(stat -f '%Lp' "$path") || return 1
    [ "$owner" = 0 ] && (( (8#$mode & 8#022) == 0 )) || return 1
    [ "$path" = / ] && return 0
    path=$(dirname "$path")
  done
}

# `claude auth status` with config dir $1 and the token of $2/oauth-token. The token is read and exported by bash
# builtins only, so it never appears in a process's arguments; only the exit code is kept.
auth_status() {
  (
    for name in $(compgen -e); do unset "$name"; done
    export HOME=$LAB_HOME PATH=/usr/bin:/bin CLAUDE_CONFIG_DIR=$1 DISABLE_AUTOUPDATER=1
    CLAUDE_CODE_OAUTH_TOKEN=$(< "$2/oauth-token") || exit 1
    export CLAUDE_CODE_OAUTH_TOKEN
    exec "$3" auth status
  ) >/dev/null 2>&1
}

# The publish directory: a real directory (no symlink) owned by the running account, not writable by group or
# other. Created when missing. /Users/Shared is sticky, so nobody else can rename or replace it once it is ours.
prepare_pub() {
  if [ ! -e "$PUB" ] && [ ! -L "$PUB" ]; then
    mkdir -m 755 "$PUB" || stop "cannot create $PUB"
  fi
  [ -d "$PUB" ] && [ ! -L "$PUB" ] || stop "$PUB is not a real directory (remove it and run again)"
  local owner mode
  owner=$(stat -f '%u' "$PUB") && mode=$(stat -f '%Lp' "$PUB") || stop "cannot inspect $PUB"
  [ "$owner" = "$(id -u)" ] && (( (8#$mode & 8#022) == 0 )) \
    || stop "$PUB is not owned by $(id -un) or is writable by others (remove it and run again)"
}

# Copy file $1 to $PUB/$2 (mode 644): written to a fresh mktemp name in $PUB, then renamed into place. A target
# that exists as anything but a regular file (a symlink, a directory) refuses.
publish() {
  local name=$PUB/$2 tmp
  if [ -L "$name" ] || { [ -e "$name" ] && [ ! -f "$name" ]; }; then stop "$name is not a regular file"; fi
  tmp=$(mktemp "$PUB/.publish-XXXXXX") || stop "cannot publish $2"
  if cat "$1" > "$tmp" && chmod 644 "$tmp" && mv -f "$tmp" "$name"; then return 0; fi
  rm -f "$tmp"; stop "cannot publish $2"
}

# Copy directory $1 to $PUB/$2 (world-readable) the same way: a fresh mktemp directory, then a rename.
publish_tree() {
  local name=$PUB/$2 tmp
  if [ -L "$name" ] || { [ -e "$name" ] && [ ! -d "$name" ]; }; then stop "$name is not a directory"; fi
  tmp=$(mktemp -d "$PUB/.publish-XXXXXX") || stop "cannot publish $2"
  if cp -R "$1/" "$tmp/" && chmod -R a+rX "$tmp" && rm -rf "$name" && mv "$tmp" "$name"; then return 0; fi
  rm -rf "$tmp"; stop "cannot publish $2"
}

# Refuse to publish file $1 (world-readable in $PUB) if it holds the token of file $2 or an Anthropic key prefix.
no_token() {
  local tok=""
  IFS= read -r tok < "$2" || [ -n "$tok" ] || stop "cannot read the token to screen $1"
  if { [ "${#tok}" -ge 16 ] && grep -qF -- "$tok" "$1"; } || grep -q 'sk-ant-' "$1"; then
    stop "$1 holds a credential; not published (kept only in the lab account's home)"
  fi
}

# The lab half of `export`: run the capture (scripts/har_otel_capture.py, metadata-only redaction by allowlist) over the
# laboratory root of $1 as the lab account, screen every redacted file and the capture's own output for the token of
# $3/oauth-token, then publish the records as a tree. $2 is the work directory, $4 the pinned interpreter and $5 the
# capture script of the root-owned code copy. A nonzero capture exit (a refusal) publishes no records.
export_records() {
  local attempt=$1 work=$2 cfg=$3 py=$4 capture=$5 rc f
  [ -d "$work/lab/$attempt" ] && [ ! -L "$work/lab/$attempt" ] || stop "no laboratory root for $attempt"
  [ ! -e "$work/redacted/$attempt" ] && [ ! -L "$work/redacted/$attempt" ] \
    || stop "$attempt already exported (its redacted records are kept)"
  "$py" -B -I "$capture" --lab-root "$work/lab/$attempt" --out "$work/redacted/$attempt" > "$work/export-$attempt.json"
  rc=$?
  no_token "$work/export-$attempt.json" "$cfg/oauth-token"
  publish "$work/export-$attempt.json" "export-$attempt.json"
  if [ "$rc" -ne 0 ]; then
    rm -rf "$work/redacted/$attempt"  # a refused capture leaves nothing to publish and may be retried
    echo "== capture refused (exit $rc); no records published"; exit "$rc"
  fi
  [ -z "$(find "$work/redacted/$attempt" -mindepth 1 \( ! -type f -o -name '.*' \) -print)" ] \
    || stop "unexpected entry in the redacted records of $attempt; not published"
  for f in "$work/redacted/$attempt"/*; do
    [ -f "$f" ] && [ ! -L "$f" ] || stop "no redacted records for $attempt; not published"
    no_token "$f" "$cfg/oauth-token"
  done
  publish_tree "$work/redacted/$attempt" "records-$attempt"
  echo "== records published to $PUB/records-$attempt"
}

# Run mode: remove a stale $PUB/request.json left by an earlier run, so the orchestrator's `watch` (which counts from the
# first request it sees, and the driver's sequence starts at 1) is not offset. Only a regular file is removed; a
# symlink or anything else refuses and is never followed. The orchestrator starts `watch` after the launcher starts, so
# the file `watch` first sees is this run's own first request.
clear_stale_request() {
  local name=$PUB/request.json
  if [ -L "$name" ] || { [ -e "$name" ] && [ ! -f "$name" ]; }; then stop "$name is not a regular file"; fi
  rm -f -- "$name" || stop "cannot remove the stale $name"
}

# Export mode: true when nothing under directory $1 is owned by anyone but $2 or is writable by group or other.
# A missing directory or a find error (an unreadable subdirectory) is never clean.
code_copy_clean() {
  local out
  [ -d "$1" ] && out=$(find "$1" \( ! -user "$2" -o -perm -g+w -o -perm -o+w \) -print -quit 2>/dev/null) && [ -z "$out" ]
}

# --- the lab half: runs as the dedicated account inside its own session -----------------------------------
lab() {
  local mode=$1 attempt=$2
  [ "$(id -un)" = "$ACCOUNT" ] && [ "$(id -u)" -ne 0 ] || stop "the lab half runs only as $ACCOUNT"
  cd "$LAB_HOME" || stop "no home for $ACCOUNT"
  local short=${COMMIT:0:7}
  local py=$BRAID/python312/bin/python3.12
  local driver=$BRAID/repo-$short/scripts/har_otel_h1_run.py
  local capture=$BRAID/repo-$short/scripts/har_otel_capture.py
  local cfg=$LAB_HOME/t009/config  # the SPEC-065 lab state (login, token, run and arena roots) is reused as is
  local claude=$BRAID/claude-2.1.292
  local work=$LAB_HOME/h1
  [ -f "$driver" ] || stop "missing $driver (install the code copy with har_otel_h1_install.sh)"
  root_owned "$driver" || stop "$driver or a directory above it is not root-owned or is writable by others"
  [ -f "$capture" ] || stop "missing $capture (install the code copy with har_otel_h1_install.sh)"
  root_owned "$capture" || stop "$capture or a directory above it is not root-owned or is writable by others"
  [ -f "$cfg/oauth-token" ] || stop "no token in the lab config directory (SPEC-065 quickstart step 9b)"
  mkdir -p "$work/out" "$work/lab" "$work/redacted" && chmod 700 "$work" "$work/out" "$work/lab" "$work/redacted" \
    || stop "cannot create $work"
  local args=(--attempt "$attempt" --operator-account "$OPERATOR_ACCOUNT"
    --claude "$claude" --claude-sha256 "$CLAUDE_SHA256"
    --interpreter "$py" --interpreter-sha256 "$PYTHON_SHA256"
    --interpreter-root "$BRAID/python312" --sandbox-exec-sha256 "$SANDBOX_EXEC_SHA256"
    --config-dir "$cfg" --run-root "$LAB_HOME/t009/run"
    --arena-parent "$LAB_HOME/t009/arena" --out-dir "$work/out/$attempt"
    --lab-root "$work/lab/$attempt" --commit "$COMMIT")
  local run=("$py" -B -I -u "$driver" "${args[@]}")
  local scratch
  prepare_pub
  case "$mode" in
    check)
      scratch=$(mktemp -d "$work/scratch-XXXXXX") || stop "no temporary directory"
      echo "== dry-run ($attempt, $short, headless own session)"
      "${run[@]}" --dry-run --scratch-root "$scratch" > "$work/dry-run.json"; local dry=$?
      rm -rf "$scratch"
      no_token "$work/dry-run.json" "$cfg/oauth-token"
      publish "$work/dry-run.json" dry-run.json
      grep -o '"verdict": "[a-z-]*"' "$work/dry-run.json" | tail -1
      [ "$dry" -eq 0 ] || { echo "== dry-run refused (exit $dry)"; exit "$dry"; }
      # outside the sandbox, no model: does `claude auth status` accept the token of the file? exit code only;
      # an empty temporary config directory, so the lab's real config directory is not touched
      echo "== auth status (token, empty config; no model, no quota)"
      local out tmp
      out=$(mktemp "$work/auth-XXXXXX") || stop "no temporary file"
      tmp=$(mktemp -d "$work/auth-XXXXXX") || stop "no temporary directory"
      auth_status "$tmp" "$cfg" "$claude"; local auth=$?
      rm -rf "$tmp"
      echo "token-env-empty-config exit=$auth" | tee "$out"
      publish "$out" auth.txt; rm -f "$out"
      echo "== done (auth status exit $auth)"; exit "$auth"
      ;;
    run)
      # The lab account cannot open the ledger of scripts/beta_session_ledger.py, so its sessions cannot be counted (#2054).
      stop "run is refused: this command reserves no session in the shared ledger"
      [ -t 0 ] || stop "run needs your terminal: it asks for the yes line"
      [ ! -e "$work/run-$attempt.txt" ] && [ ! -L "$work/run-$attempt.txt" ] \
        && [ ! -e "$work/lab/$attempt" ] && [ ! -L "$work/lab/$attempt" ] \
        || stop "label used: $attempt already ran (its transcript and laboratory root are kept); the orchestrator names a new label"
      clear_stale_request
      scratch=$(mktemp -d "$work/scratch-XXXXXX") || stop "no temporary directory"
      echo "== H1 RUN $attempt (20 serial Haiku attempts). Type only the yes line; the orchestrator supplies the usage readings."
      # Ctrl-C reaches the driver, which prints its aborted report (evidence). tee ignores it, so the transcript
      # keeps that report; this shell only notes it (a handler, not an ignore: the driver keeps its default) and
      # publishes the transcript whatever happened.
      trap ':' INT
      "${run[@]}" --scratch-root "$scratch" 2>&1 | (trap '' INT; exec tee "$work/run-$attempt.txt"); local rc=${PIPESTATUS[0]}
      rm -rf "$scratch"
      no_token "$work/run-$attempt.txt" "$cfg/oauth-token"
      publish "$work/run-$attempt.txt" "run-$attempt.txt"
      echo "== done (driver exit $rc; the transcript ends with the driver's JSON report)"; exit "$rc"
      ;;
    export)
      code_copy_clean "$BRAID/repo-$short" root || stop "code copy is not root-owned"
      export_records "$attempt" "$work" "$cfg" "$py" "$capture"
      echo "== done (export)"; exit 0
      ;;
  esac
}

# --- entry -------------------------------------------------------------------------------------------------
if [ "${1:-}" = "__lab" ]; then
  [ "$#" -eq 3 ] && valid_mode "$2" && valid_attempt "$3" || stop "internal entry misused"
  check_pins
  lab "$2" "$3"
  exit 0
fi

[ "$#" -eq 2 ] || stop "usage: h1-launch.sh check|run|export ATTEMPT"
valid_mode "$1" || stop "mode must be check, run or export"
valid_attempt "$2" || stop "ATTEMPT must match h1-YYYYMMDDx (one lowercase letter)"
MODE=$1
ATTEMPT=$2
check_pins
[ "$(id -u)" -eq 0 ] || stop "run it with sudo (it starts the lab account's own session as root)"
[ "$0" = "$INSTALLED" ] || stop "run the installed copy $INSTALLED, not $0"
root_owned "$INSTALLED" || stop "$INSTALLED or a directory above it is not root-owned or is writable by others"
LAB_UID=$(id -u "$ACCOUNT" 2>/dev/null) || stop "no account $ACCOUNT"
OPERATOR_UID=$(id -u "$OPERATOR_ACCOUNT" 2>/dev/null) || stop "no account $OPERATOR_ACCOUNT"
[[ "$LAB_UID" =~ ^[0-9]+$ ]] && [ "$LAB_UID" -ge 500 ] && [ "$LAB_UID" -ne "$OPERATOR_UID" ] \
  || stop "$ACCOUNT must be a human account (uid >= 500) other than $OPERATOR_ACCOUNT"
cd / || stop "cannot leave the caller's directory"
# One lab step at a time, as in t009-launch.sh: the first call only tests (-t 0: never wait) so the refusal has a
# clear line; the second holds the kernel lock for the whole step and the kernel drops it when lockf exits.
# Residual shared with t009-launch.sh: a SIGTERM sent by root to lockf itself frees the lock while the step goes on.
if [ -L "$LOCK" ] || { [ -e "$LOCK" ] && [ ! -f "$LOCK" ]; }; then stop "$LOCK is not a regular file"; fi
/usr/bin/lockf -k -s -t 0 "$LOCK" /usr/bin/true || stop "another lab step is running (T008, T009, T014 or H1)"
echo "== $MODE $ATTEMPT as $ACCOUNT (uid $LAB_UID) in its own session (launchctl asuser)"
# launchctl asuser: a new audit session for the account (auid = its uid) and its own launchd domain;
# sudo -u drops root inside it (and closes every descriptor above 2); env -i: nothing of the caller's
# environment reaches the lab half.
exec /usr/bin/lockf -k -t 0 "$LOCK" /bin/launchctl asuser "$LAB_UID" /usr/bin/sudo -u "$ACCOUNT" /usr/bin/env -i \
  HOME="$LAB_HOME" USER="$ACCOUNT" LOGNAME="$ACCOUNT" PATH=/usr/bin:/bin LANG=en_US.UTF-8 \
  CLAUDE_CONFIG_DIR="$LAB_HOME/t009/config" DISABLE_AUTOUPDATER=1 \
  /bin/bash "$INSTALLED" __lab "$MODE" "$ATTEMPT"
