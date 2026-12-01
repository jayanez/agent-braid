# SPEC-084 owner decisions, 2026-12-01

The owner answered two questions in the HAR orchestrator session on 2026-12-01. The
labels are the owner's chosen answers, verbatim.

## 1. Which T003 pins to set now

Answer: "Solo claude-code + imagen (Recomendado)"

Effects:

- `scripts/har_harbor_gates.py` pins claude-code `2.1.333` with the linux-arm64 binary
  checksum `sha256:98fbb6645712107686cffc5813b1cf9048611ebf5b7dcc2fe843cebf95ff75b2` from
  `https://downloads.claude.ai/claude-code-releases/2.1.333/manifest.json` (read
  2026-12-01; the local Docker Desktop server reports `linux/arm64`). The linux-x64
  checksum `sha256:d8b4eb85b7df544a72d690779048ec5eff60c1475f00cdd4f73d0c473634967b` is
  kept as the recorded alternative.
- The base image is pinned as
  `docker.io/library/ubuntu@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b`
  (the ubuntu:24.04 multi-arch index; digest read 2026-12-01 from `registry-1.docker.io`
  by HEAD, no layer pulled).
- codex, opencode and pi are out of scope until their OD-5 turn: the gate reports them
  with reason "OD-5 later host" instead of failing as UNPINNED, and refuses any job
  config that names them.
- The installer `https://downloads.claude.ai/claude-code-releases/bootstrap.sh` is
  unversioned and stays unpinned; only the binary checksum from the release manifest is
  verified. Its sha256 seen on 2026-12-01
  (`2c5506d110560bf618bbe88f678f2c2a0047c86a9c6585fc84976120b1de0b44`) is recorded for
  information only.
- `evidence/t003-runtime-pinning.json` stays `planned` until the owner runs the gate.

## 2. Whether a verified image is required before results count

Answer: "Sí, antes de contar evidencia (Recomendado)"

Effects:

- A custom image with claude-code preinstalled and verified against the pinned checksum
  is a required step before any Harbor result counts as evidence. No verdict may use
  trials with an unverified network install.
- Recorded in `plan.md` and in the T008 (job config builder builds the image) and T010
  (first job uses it) entries of `tasks.md`, and in the gate record's limits.
