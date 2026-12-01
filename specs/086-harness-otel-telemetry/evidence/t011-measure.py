"""SPEC-086 T011 overhead measurement (procedure_010). Local, synthetic, temporary HOME."""
# Run from the repository root: REPEATS=200 python specs/086-harness-otel-telemetry/evidence/t011-measure.py
from contextlib import redirect_stdout
import io, json, os, statistics, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
from unittest import mock  # noqa: E402

from agent_braid.cli import main  # noqa: E402
from agent_braid.harness_trials import PINNED_RULE_SHA256  # noqa: E402
from agent_braid.system_one import canonical  # noqa: E402
import test_harness_task_schemas as S  # noqa: E402

REPEATS = int(os.environ.get("REPEATS", "30"))


def run(argv):
    out = io.StringIO()
    start = time.perf_counter_ns()
    with redirect_stdout(out):
        code = main(argv)
    return time.perf_counter_ns() - start, code, out.getvalue()


def median_ms(samples):
    return round(statistics.median(samples) / 1e6, 4)


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    os.chmod(base, 0o700)
    home = base / "home"
    home.mkdir(mode=0o700)
    with mock.patch.dict(os.environ, {"HOME": str(home)}):
        trials = []
        for n in range(50):
            path = base / f"trial-{n}.json"
            path.write_bytes(canonical(S.trial(classificationRuleSha256=PINNED_RULE_SHA256, trialId=f"trial-{n}")))
            trials.append(path)
        args = [a for t in trials for a in ("--trial", str(t))]
        # Derivation command: wall time per record (50 trial records, one span file per run).
        derive = []
        for _ in range(REPEATS):
            run(["trace", "purge"])
            elapsed, code, _ = run(["trace", "derive", *args])
            assert code == 0
            derive.append(elapsed / len(trials))
        # Harness commands with and without span files present (emission-off run = empty store).
        from test_harness_manifest import make_manifest
        manifest = base / "manifest.json"
        manifest.write_bytes(canonical(make_manifest()))
        spec = Path(os.getcwd()) / "specs" / "086-harness-otel-telemetry"
        # Commands that read real records and succeed; one runs under SPEC-047 --telemetry local.
        commands = {"capabilities": ["harness", "capabilities"],
                    "capabilities-telemetry-local": ["harness", "--telemetry", "local", "capabilities"],
                    "inspect-manifest": ["harness", "inspect", str(manifest)],
                    "evidence": ["harness", "evidence", str(spec)]}
        result = {}
        for name, argv in commands.items():
            run(["trace", "purge"])
            off = [run(argv) for _ in range(REPEATS)]
            run(["trace", "derive", *args])
            on = [run(argv) for _ in range(REPEATS)]
            assert all(c == 0 for _, c, _ in off), name
            assert {(c, o) for _, c, o in off} == {(c, o) for _, c, o in on}, name
            result[name] = {"medianMsWithoutSpanFiles": median_ms([e for e, _, _ in off]),
                            "medianMsWithSpanFiles": median_ms([e for e, _, _ in on]),
                            "outputAndExitIdentical": True}
        print(json.dumps({"repeats": REPEATS, "records": len(trials),
                          "deriveMedianMsPerRecord": median_ms(derive),
                          "harnessCommands": result}, indent=2, sort_keys=True))
