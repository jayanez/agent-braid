<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Reproduce a plugin candidate and the Python package

Written on 2026-12-29. For a person or an agent who wants to check a published tag of the native plugin, `agent-braid--v<version>`, and the
Python package inside it. The page for the research preview `v0.1.0-alpha.1` is [EXTERNAL_REPRODUCTION.md](EXTERNAL_REPRODUCTION.md), and it
does not change.

**What this shows.** That the tag was built from the source that it names, that the build can be repeated, and that some checks pass on it.
Identical bytes say nothing about scientific validity. A run by the project is not an external reproduction, and `independent_validation`
stays `pending` ([policy](VALIDATION_POLICY.md)).

**Record every exit status, failures included.** The commands below do that and do not stop at a failure. A step that you did not run is "not
run", not a pass.

You need: macOS arm64 or Linux x86_64 with glibc 2.28 or later, `bash`, Git 2.31 or later, **CPython 3.12** (the builder refuses every other
version), a network connection and 5 GB of disk. No account, no login and no model host. The builder downloads two pinned CPython runtimes and
wheels with locked hashes. The two builds take some minutes. Run one at a time.

Put the blocks into one file, in this order, and run it with `bash`. Nothing is written outside `WORK`, except temporary files and the cache of `pip`.

## 1. Get the tag and its source

The tag names the **package** commit, which has the built files and no build script. Its `provenance.json` names the **source** commit.

<!-- step: get -->
```sh
TAG=${TAG:-agent-braid--v0.1.0-alpha.10}
REMOTE=${REMOTE:-https://github.com/jayanez/agent-braid.git}
PYTHON=${PYTHON:-python3.12}
WORK=${WORK:?an absolute path of a new directory outside every repository}
mkdir -p "$WORK/log" "$WORK/one" "$WORK/another path" "$WORK/home" || exit 1
cd "$WORK" || exit 1
WORK=$(pwd -P)
unset AGENT_BRAID_HOME XDG_DATA_HOME PYTHONPATH
run() {  # name, command...: keeps the output and writes the exit status down
  name=$1; shift
  "$@" > "$WORK/log/$name.out" 2> "$WORK/log/$name.err"
  printf '%s\t%s\n' "$name" "$?" | tee -a "$WORK/exit-status.tsv"
}
{ uname -sm; git --version; "$PYTHON" -VV; echo "$TAG"; } | tee "$WORK/environment.txt"

run clone-tag git -c advice.detachedHead=false clone --branch "$TAG" --depth 1 "$REMOTE" tag
git -C tag rev-parse HEAD | tee -a environment.txt
mv tag/.git tag.git                                           # it is not a file of the package
if [ -e tag/README.md ]; then mv tag/README.md tag-README.md; fi  # the one file that a build does not have
SOURCE=$(sed -n 's/^  "sourceCommit": "\([0-9a-f]\{40\}\)",*$/\1/p' tag/plugins/agent-braid/provenance.json)
echo "source $SOURCE" | tee -a environment.txt
run clone-one git clone --no-checkout "$REMOTE" one/source
run checkout-one git -C one/source -c advice.detachedHead=false checkout "$SOURCE"
run clone-another git clone --no-checkout "$REMOTE" "another path/source"
run checkout-another git -C "another path/source" -c advice.detachedHead=false checkout "$SOURCE"
```

Git can warn that the tag "is not a commit": it is an annotated tag. Compare the package commit with the one in the release notes.

## 2. Build twice with the locked tools

Two checkouts, two caches and two paths, one of them with a space. `HOME` is a new directory, because the builder refuses a build that has your home path in it.

<!-- step: build -->
```sh
run venv "$PYTHON" -m venv venv
run build-tools venv/bin/python -m pip install --no-cache-dir --require-hashes -r one/source/requirements-build.txt
for place in one "another path"; do
  run "build-${place%% *}" env HOME="$WORK/home" venv/bin/python "$place/source/scripts/build_native_plugin.py" \
    --output "$WORK/$place/build" --cache "$WORK/$place/cache"
done
grep -h '"treeSha256"' log/build-one.out log/build-another.out
run compare-builds diff -r one/build "another path/build"
```

`compare-builds` must be 0, and the two `treeSha256` must be equal.

## 3. Compare with the published tag

`provenance.json` has the version text of the interpreter that ran the build, and `package-inventory.json` has the hash of `provenance.json`. With
another build of CPython 3.12 than the one of the release, those two files differ and the `treeSha256` is not the published one. Every other
file must be equal. `compare-rest` checks that the two files differ in nothing else.

<!-- step: compare -->
```sh
run compare-tag diff -r tag one/build
run compare-files diff -r -x provenance.json -x package-inventory.json tag one/build
cat > compare_rest.py <<'PY'
import json, sys
def load(root, name):
    with open(f'{root}/plugins/agent-braid/{name}', encoding='utf-8') as stream:
        return json.load(stream)
def without_compiler(root):
    value = load(root, 'provenance.json')
    print([entry['bytecode'].pop('compiler') for entry in value['runtimes'].values()])
    return value
def without_provenance(root):
    value = load(root, 'package-inventory.json')
    value['files'].pop('provenance.json')
    return value
sys.exit(any(read(sys.argv[1]) != read(sys.argv[2]) for read in (without_compiler, without_provenance)))
PY
run compare-rest venv/bin/python compare_rest.py tag one/build
```

`compare-tag` is 0 only with the same interpreter build, and 1 otherwise. `compare-files` and `compare-rest` must be 0 on every system.

## 4. Check the package with its own runtime

The doctor and the server run from the published tag, and so does the false-safe corpus. `reproduce_native_plugin.py` starts the packaged server over stdio and analyses in
two workspaces. No host and no model runs.

<!-- step: check -->
```sh
case "$(uname -s) $(uname -m)" in
  'Darwin arm64') platform=macos-arm64 ;;
  'Linux x86_64') platform=linux-x86_64 ;;
  *) echo 'The package has no runtime for this system' >&2; exit 1 ;;
esac
bundled="$WORK/tag/plugins/agent-braid/runtime/$platform/bin/python3.12"
run doctor env HOME="$WORK/home" tag/plugins/agent-braid/launch plugin doctor
grep -A 6 '"package"' log/doctor.out
run false-safe-corpus env HOME="$WORK/home" "$bundled" -I -B one/source/scripts/run_false_safe_corpus.py --installed
grep -E '"(analyzerSource|caseCount|falseSafeCount|mismatchCount|corpusSha256)"' log/false-safe-corpus.out
run server env HOME="$WORK/home" "$bundled" -I -B one/source/scripts/reproduce_native_plugin.py \
  --marketplace "$WORK/tag" --state-root "$WORK/state" --output "$WORK/reproduction.json" --context "no host"
```

All three must be 0. `doctor` says `action-required`, because no repository is registered in the new home; its `package.status` must be `verified`. The corpus must
say `"analyzerSource": "installed"` and `"falseSafeCount": 0`. A corpus covers its cases and nothing else.

## 5. The Python package

The wheel of the source commit, built in both checkouts. The comparison is of what the wheels hold, because the file itself also keeps the file modes
of the checkout. `provenance.json` has the same digest for the wheel inside the plugin.

<!-- step: package -->
```sh
for place in one "another path"; do
  epoch=$(git -C "$place/source" log -1 --format=%ct)
  constraint=$(venv/bin/python -c 'import pathlib, sys; print(pathlib.Path(sys.argv[1]).resolve().as_uri())' "$place/source/requirements-build.txt")
  run "wheel-${place%% *}" env SOURCE_DATE_EPOCH="$epoch" PIP_CONSTRAINT="$constraint" \
    venv/bin/python -m build --wheel --outdir "$place/wheel" "$place/source"
done
cat > compare_wheels.py <<'PY'
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
from scripts.build_native_plugin import wheel_digest
digests = [wheel_digest(next(pathlib.Path(place).glob('*.whl'))) for place in sys.argv[3:]]
digests.append(json.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8'))['wheelContentSha256'])
print(*digests, sep='\n')
sys.exit(len(set(digests)) != 1)
PY
run compare-wheels venv/bin/python -B compare_wheels.py one/source tag/plugins/agent-braid/provenance.json one/wheel "another path/wheel"
cat log/compare-wheels.out
run package-venv "$PYTHON" -m venv package
run package-install package/bin/python -m pip install --no-deps --no-index one/wheel/*.whl
run package-analyze package/bin/agent-braid analyze one/source/examples/analysis/file-edits.json
```

`log/compare-wheels.out` has three equal digests. `package-analyze` prints one report with the class `independent-candidate` and `"executionAuthorization": false`.

## 6. The contract tests

They run on the checkout, with the dependencies of the plugin's own lock.

<!-- step: contracts -->
```sh
run contract-tools venv/bin/python -m pip install --require-hashes -r one/source/requirements-native-plugin.txt
modules="test_spec069_alpha7_replay test_spec069_compatibility test_spec069_differential test_spec069_schema_delivery
  test_plugin_registry test_plugin_mcp test_tooling_mcp"
if [ -e one/source/tests/test_compatibility_statement.py ]; then modules="$modules test_compatibility_statement"; fi
for module in $modules; do
  run "$module" env HOME="$WORK/home" sh -c 'cd one/source && exec "$0" -m unittest "$1"' "$WORK/venv/bin/python" "tests.$module"
  tail -n 3 "log/$module.err"
done
cat exit-status.tsv
```

What each module covers is in the [compatibility statement](../tooling/COMPATIBILITY.md). A tag older than that statement has no `test_compatibility_statement`.

## 7. Report

Send `environment.txt`, `exit-status.tsv`, the two `treeSha256`, the output of the steps that are not 0, and what you did not run or had to change. Remove
your local paths first. A negative or unclear result is as useful as a pass. Say who ran it and what you have to do with the project.

## Trial of this page

On 2026-12-29 the agent that wrote this page ran its commands on `agent-braid--v0.1.0-alpha.10`, on macOS arm64 with Git 2.54.0 and CPython 3.12.13. **It is a run of
the project on its own release and not an external reproduction.**

- 30 steps were run, and 29 have status 0. `compare-tag` has 1, as section 3 says: the release was built on Linux with CPython 3.12.16.
- The package commit was `d5d036186f9dd9d551e0acbdc0aaf701175769f8` and the source commit `10c36e9f445d19c93b0fae83f3f86e82452053f9`.
- Both builds have the `treeSha256` `d1e9deff322b1fca7041e82208c3d5b4cb33d220e885164d3bc90730dab7fcf5`. The published one is
  `8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a`. Only the version text of the interpreter and the hash of its file differ.
- The three wheel digests are `65ce0242ce157e8e75f6948dce6bde85dedda4328e1e9849d76cb2e7072482ac`. The corpus has 157 cases, 0 false-safe and 0 mismatches.
- The new directory was inside the ignored part of a checkout and not outside every repository. After the run, one number was changed in a line that only prints a part of `doctor.out`.
- Not run: Linux, another person, and `test_compatibility_statement`, which this tag does not have.
