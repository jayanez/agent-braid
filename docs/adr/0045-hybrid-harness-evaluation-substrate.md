# ADR 0045: Hybrid harness evaluation substrate (Harbor containers plus a macOS shadow)

- **Status:** Accepted — on 2026-11-30, amended, by the founder in the SPEC-084 T001
  review, after the T002 triage
  (`specs/084-harbor-evaluation-substrate/evidence/review/t002-codex.json`), with
  amendments A1 to A3 (answer "Enmendar A1-A3 y aceptar (Recomendado)";
  [record](../../specs/084-harbor-evaluation-substrate/evidence/t001-owner-review-part2.md)).
  Proposed on 2026-11-22; the owner chose this direction then (F2 in the
  [harnessing benchmark](../strategy/HARNESSING_BENCHMARK.md)). Acceptance authorizes
  no install, job or execution (decision 5).
- **Date:** 2026-11-22
- **Deciders:** Juan Antonio Yáñez García (founder)
- **Constitutional articles:** 0, 4–7, 12–15, 19, 20, 24
- **Specification:** [SPEC-084](../../specs/084-harbor-evaluation-substrate/spec.md)
- **Relation to ADR 0035:** narrows the role of [ADR 0035](0035-native-claude-laboratory-containment.md). Its mechanism and admission rules stay as accepted; it is no longer the primary way to run harness evaluation and becomes the macOS fidelity shadow.

## Context

Today every host needs its own qualified native laboratory before it can be evaluated
natively:

- **Claude:** SPEC-065. Its qualification is pinned to an OS build and a CLI version,
  and a macOS update voided it once.
- **Codex:** refused.
- **OpenCode, Pi and ThinkRail:** nothing.

SPEC-049 T014 ran 15 units on one lineage and was inconclusive under D3.

The field separates two kinds of isolation:

- **For evaluation:** one container per trial, from a pinned image with a fresh
  filesystem. Harbor, Inspect and SWE-bench all work this way.
- **For daily use:** the host's own sandbox.

Harbor already runs claude-code, codex, opencode and pi as black-box adapters. It
offers per-phase network policies, `-k` attempts and ATIF trajectories. Terminal-Bench
2.0 runs on it with at least 5 trials per pair and task QA.

## Decision

1. **Primary substrate.** Agent Braid runs cross-host harness evaluations as Harbor
   jobs. Each job uses one container per trial, a pinned agent version and image
   digest, a recorded resource configuration, and a network policy per phase. The
   policies are: install public; the agent run limited to the provider API host or,
   when a host-side proxy holds the credential, to that proxy alone, whose upstream is
   limited to the provider API host; any further host that authentication needs is
   denied until a recorded owner decision names it; the verifier offline.
2. **Agent Braid keeps its own layer.** Registration, the statistics of SPEC-083 and
   SPEC-049, the promotion pointers of SPEC-085, and human promotion all stay in
   Agent Braid. Harbor's default metric (a mean, with missing rewards counted as 0) is
   never used as a verdict. ATIF trajectories are ingested into the Agent Braid
   evidence format.
3. **macOS shadow.** A small, registered subset runs on the real macOS host under ADR
   0035 containment. It checks fidelity to the user's actual install and adds no
   statistical power. A disagreement between the shadow and the container results
   blocks promotion until it is explained.
4. **Gates before first use.** SPEC-084 must establish each of these before Harbor is
   used for any job:
   - subscription authentication inside containers works with no secret in any image,
     layer, exported config, log, trajectory, or container or proxy state retained
     after the run;
   - the container runtime on the operator machine is pinned by version, and Harbor,
     each agent adapter and each image are pinned by exact version and digest;
   - cash spend stays at EUR 0 and the SPEC-049 D2 quota stops are respected;
   - the per-phase network policy is enforced, shown by evidence from the pinned
     runtime with a positive control.

   If any gate fails, or its evidence is missing or inconclusive, the substrate is
   recorded as infeasible, and evaluation stays on the current laboratory path.
5. **No authority.** Accepting this ADR selects the evaluation architecture only. It
   authorizes no install, credential use, gate run, job, shadow or native session, and
   no promotion or pointer move; each activity needs the owner's own recorded go, and
   every substrate record carries `executionAuthorization: false`. The shadow runs only
   under ADR 0035's admission rules (a current SPEC-065 issuance and the per-session
   checks), which this ADR does not relax.

## Alternatives considered

- **Keep a qualified laboratory per host.** Gives the highest fidelity to the real
  install. But it costs a separate containment and qualification for every host, and
  it breaks on every OS or CLI update. Rejected as the primary substrate.
- **Harbor only.** Simplest. It loses fidelity to macOS and to the user's actual
  install. Rejected; the shadow keeps that check.
- **Inspect AI.** Has stronger built-in statistics and model-call proxying. It does
  not cover Pi, and its adapter catalogue is narrower. Kept as an alternative if
  Harbor fails a gate.

## Consequences

- **Positive:**
  - Every target host can be evaluated through one substrate.
  - Trials get fresh filesystems and pinned images.
  - Infrastructure errors become observable apart from agent failures.
- **Negative:**
  - New dependencies: Harbor, a container runtime and images.
  - The test environment is Linux rather than macOS.
  - Running subscription auth inside containers is an open risk.
- **Compatibility:** SPEC-065 artifacts and the ADR 0035 mechanism are unchanged.
- **Security:**
  - Containers become a new trust boundary.
  - Credentials must never enter an image.
  - Model traffic leaves only through the policy allowlist.
- **Research:** whether results from containers and the shadow agree is itself a
  hypothesis that SPEC-084 tests.

## Validation

SPEC-084 plans:
- the four feasibility gates above (credential, runtime and pinning, cost, network policy);
- one reproducible job, rerun from its exported config;
- a shadow/container agreement check on a registered subset;
- negative controls: blocked network, a missing credential, a stale image.

None had run when this was written. Note of 2026-12-29: the runtime and pinning gate ran and passed on 2026-12-01
([record](../../specs/084-harbor-evaluation-substrate/evidence/t003-runtime-pinning.json)). The other three gates, the job, the agreement check and the
negative controls have not run, and SPEC-084 is in Deferred.

## References

- [Harbor](https://docs.harborframework.com/),
  [network policies](https://docs.harborframework.com/tasks/network-policies.md),
  [Terminal-Bench 2.0](https://arxiv.org/html/2601.11868v1)
- [Inspect agent bridge](https://inspect.aisi.org.uk/agent-bridge.html)
- [Anthropic, infrastructure noise](https://www.anthropic.com/research/infrastructure-noise)
- [ADR 0035](0035-native-claude-laboratory-containment.md),
  [harnessing benchmark](../strategy/HARNESSING_BENCHMARK.md)
