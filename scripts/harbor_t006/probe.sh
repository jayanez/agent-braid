#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
# SPEC-084 T006 network probe, run inside the trial container in one phase.
#
#   probe.sh PHASE NONCE NAME ADDRESS PORT HOST [NAME ADDRESS PORT HOST ...]
#
# For each target it opens a TCP connection to ADDRESS:PORT with bash's /dev/tcp, sends one
# plain HTTP/1.0 GET with the Host header HOST and a path naming the phase, the probe and the
# nonce, and prints one JSON line with the first response line (characters other than letters,
# digits, space, dot, slash and dash removed) and the exit status. It needs no curl and sends no
# credential. The gate, not this script, decides what a line means
# (scripts/har_harbor_gates.py, classify_probe and evaluate_phase).
set -u
phase="$1"
nonce="$2"
shift 2
while [ "$#" -ge 4 ]; do
    name="$1" address="$2" port="$3" host="$4"
    shift 4
    status="$(timeout 15 bash -c '
        exec 3<>"/dev/tcp/$1/$2" || exit 7
        printf "GET /t006/%s/%s/%s HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n" "$4" "$5" "$6" "$3" >&3
        IFS= read -r line <&3
        printf "%s" "$line"
    ' probe "$address" "$port" "$host" "$phase" "$name" "$nonce" 2>/dev/null)"
    code=$?
    status="$(printf "%s" "$status" | tr -cd 'A-Za-z0-9 ./-' | cut -c1-64)"
    printf '{"phase":"%s","probe":"%s","address":"%s","port":%s,"host":"%s","nonce":"%s","exit":%d,"status":"%s"}\n' \
        "$phase" "$name" "$address" "$port" "$host" "$nonce" "$code" "$status"
done
