# SPDX-License-Identifier: AGPL-3.0-only
"""Copy canonical product assets into installed package resources at build time."""
from pathlib import Path
from shutil import copyfile

from setuptools.command.build_py import build_py

# The first-party activity-viewer web bundle (SPEC-061 T043) with its vendored files, manifest and licence.
VIEW_WEB_SOURCE = Path(__file__).resolve().parent / "integrations" / "agent-braid-view" / "web"

# The modules of agent_braid that stay in the repository and out of the wheel, the source distribution and the plugin. The first
# eight are the laboratory that starts native host sessions (SPEC-065); they need the scripts of a checkout, an account of their
# own and a qualification. The last three are measurements that only scripts of a checkout run (SPEC-038, SPEC-044); records hold
# the hash of their bytes, so they are not corrected. No command, tool or skill uses any of them, so their open findings are not
# in what a user installs (AXM-06). scripts/build_native_plugin.py reads this list from the text of this file.
LABORATORY_MODULES = (
    "harness_containment_macos", "harness_host_claude", "harness_hosts", "harness_hosts_native", "harness_qualification_probes",
    "harness_quota", "harness_t014_native", "harness_transport_claude",
    "m4_real_workload", "m4_real_workload_trials", "tooling_measurements")


def _view_web_files(source):
    if not (source / "index.html").is_file():
        raise FileNotFoundError(f"the activity viewer web bundle is missing: {source}")
    files = []
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue  # editor, OS and cache leftovers are not part of the shipped bundle
        if path.is_symlink():
            raise ValueError(f"the activity viewer web bundle must not contain links: {path}")
        if path.is_file():
            files.append(path)
    return files


class ToolingBuildPy(build_py):
    def find_package_modules(self, package, package_dir):
        return [entry for entry in super().find_package_modules(package, package_dir)
                if entry[0] != "agent_braid" or entry[1] not in LABORATORY_MODULES]

    def _asset_mapping(self):
        root = Path(__file__).resolve().parent
        source = root / "integrations" / "agent-braid"
        destination = Path(self.build_lib) / "agent_braid" / "tooling_assets"
        mapping = {}
        names = ["analyze", "plan", "execute", "recover", "evidence"]
        for name in names:
            relative = Path("skills") / f"agent-braid-{name}" / "SKILL.md"
            mapping[str(destination / relative)] = str(source / relative)
        mapping[str(destination / "hosts.json")] = str(source / "hosts.json")
        for name in ("fixture-inventory.json", "prompts.json"):
            mapping[str(destination / "fixtures" / name)] = str(root / "examples" / "tooling" / name)
        for name in ("AGPL-3.0-only.txt", "CC-BY-SA-4.0.txt"):
            mapping[str(destination / "licenses" / name)] = str(root / "LICENSES" / name)
        for name in ("NOTICE", "TRADEMARKS.md"):
            mapping[str(destination / name)] = str(root / name)
        view = Path(self.build_lib) / "agent_braid" / "view_assets" / "web"
        for path in _view_web_files(VIEW_WEB_SOURCE):
            mapping[str(view / path.relative_to(VIEW_WEB_SOURCE))] = str(path)
        return mapping

    def run(self):
        super().run()
        for output, source in self._asset_mapping().items():
            target = Path(output)
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, target)

    def get_outputs(self, include_bytecode=1):
        return sorted(set(super().get_outputs(include_bytecode)) | set(self._asset_mapping()))

    def get_output_mapping(self):
        return {**super().get_output_mapping(), **self._asset_mapping()}
