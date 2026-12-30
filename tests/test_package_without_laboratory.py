# SPDX-License-Identifier: AGPL-3.0-only
"""The wheel, the source distribution and the plugin leave out the laboratory modules, and nothing packaged needs them."""
import functools
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

from agent_braid import harness_host_claude, lightning_runner, subscription_route
from scripts import build_native_plugin
from tests.test_view_packaging import load_build_support, require_build_backend, run_python

ROOT = Path(__file__).resolve().parents[1]
LEFT_OUT = {'harness_containment_macos', 'harness_host_claude', 'harness_hosts', 'harness_hosts_native', 'harness_qualification_probes',
            'harness_quota', 'harness_t014_native', 'harness_transport_claude', 'm4_real_workload', 'm4_real_workload_trials',
            'tooling_measurements'}
PACKAGES = ('agent_braid', 'research', 'research/lab')

# Prints the names of the two files; what the build backend prints goes to standard error.
BUILD = """
import json, os, sys
from setuptools import build_meta
source, out = sys.argv[1:]  # the backend changes sys.argv
os.chdir(source)
sys.path.insert(0, source)
output = os.dup(1)
os.dup2(2, 1)
os.write(output, json.dumps([build_meta.build_sdist(out), build_meta.build_wheel(out)]).encode())
"""


class LaboratoryCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()

    def packaged_tree(self):
        """The Python files of the checkout that the package has, as they are in site-packages."""
        site = self.root / 'site'
        for package in PACKAGES:
            (site / package).mkdir(parents=True)
            for path in (ROOT / package).glob('*.py'):
                if package != 'agent_braid' or path.stem not in LEFT_OUT:
                    shutil.copyfile(path, site / package / path.name)
        return site


class ListTests(LaboratoryCase):
    def test_the_filter_and_the_builder_have_the_same_modules_and_each_is_a_file(self):
        self.assertEqual(set(load_build_support().LABORATORY_MODULES), LEFT_OUT)
        self.assertEqual(build_native_plugin.laboratory_modules(), LEFT_OUT)
        for name in LEFT_OUT:
            self.assertTrue((ROOT / 'agent_braid' / f'{name}.py').is_file(), name)

    def test_a_build_file_without_the_list_stops_the_build(self):
        (self.root / 'build_support.py').write_text('OTHER = ()\n')
        with mock.patch.object(build_native_plugin, 'ROOT', self.root), self.assertRaisesRegex(ValueError, 'which modules'):
            build_native_plugin.laboratory_modules()

    def test_the_two_values_of_lightning_are_those_of_the_laboratory(self):
        for name in ('ENV_DENY', 'SUBSCRIPTION_KEY_SOURCES'):
            value = getattr(subscription_route, name)
            self.assertEqual(value, getattr(harness_host_claude, name))
            self.assertIs(type(value), type(getattr(harness_host_claude, name)))
            self.assertIs(getattr(lightning_runner, name), value)


class ImportTests(LaboratoryCase):
    def test_no_packaged_module_uses_a_laboratory_module(self):
        build_native_plugin.check_laboratory_imports(self.packaged_tree())

    def test_a_later_use_of_each_one_is_found_in_every_form(self):
        user = self.root / 'agent_braid/analysis.py'
        user.parent.mkdir()
        forms = ('from .{0} import x', 'from . import {0}', 'from agent_braid import {0} as x', 'from agent_braid.{0} import x',
                 'import agent_braid.{0}', 'import os, agent_braid.{0} as x', "__import__('agent_braid.{0}')",
                 "importlib.import_module('.{0}', 'agent_braid')", "run(['-m', 'agent_braid.{0}'])", "Path(__file__).with_name('{0}.py')",
                 "run('./agent_braid/{0}.py')", "run('lib/agent_braid/{0}.py')", "load('agent_braid.{0}:main')", "find('agent_braid.{0}.GATED')",
                 "run('python -m agent_braid.{0}')", "run('from agent_braid import {0}')", "run(f'{{root}}/agent_braid/{0}.py')")
        for name in sorted(LEFT_OUT):
            for form in forms:
                line = form.format(name)
                user.write_text(f'def late():\n    {line}\n')
                with self.subTest(line), self.assertRaisesRegex(ValueError, f'agent_braid/analysis.py uses {name},'):
                    build_native_plugin.check_laboratory_imports(self.root)

    def test_a_docstring_and_a_longer_word_may_have_the_name(self):
        user = self.root / 'agent_braid/analysis.py'
        user.parent.mkdir()
        for name in sorted(LEFT_OUT):
            user.write_text(f'"""Not agent_braid.{name}."""\ndef late():\n    """Like ``{name}``."""\n    return "{name}_record"\n')
            with self.subTest(name):
                build_native_plugin.check_laboratory_imports(self.root)


class WheelCheckTests(LaboratoryCase):
    def wheel(self, **files):
        path = self.root / 'x.whl'
        with zipfile.ZipFile(path, 'w') as archive:
            for name, text in {'__init__': '', **files}.items():
                archive.writestr(f'agent_braid/{name}.py', text)
        return path

    def check(self, wheel):
        build_native_plugin.check_wheel_modules(wheel, self.root / 'content')

    def test_a_wheel_whose_modules_import_passes(self):
        self.check(self.wheel(one='from . import two', two='', __main__='raise SystemExit(3)'))

    def test_a_laboratory_module_in_the_wheel_stops_the_build(self):
        for name in sorted(LEFT_OUT):
            with self.subTest(name), self.assertRaisesRegex(ValueError, f'agent_braid/{name}.py'):
                self.check(self.wheel(**{name: ''}))

    def test_a_module_that_does_not_import_from_the_wheel_alone_stops_the_build(self):
        # The second is in the checkout and the third in the environment of the builder; neither is in the wheel.
        quiet = functools.partial(subprocess.run, stderr=subprocess.DEVNULL)
        for line in ('from .harness_hosts import x', 'import agent_braid.cli', 'import pip'):
            with self.subTest(line), mock.patch.object(build_native_plugin.subprocess, 'run', quiet), \
                    self.assertRaises(subprocess.CalledProcessError):
                self.check(self.wheel(one=line))

    def test_the_build_of_the_plugin_runs_both_checks(self):
        from tests.test_native_plugin_build import _fake_extract, _fake_run
        for check in ('check_wheel_modules', 'check_laboratory_imports'):
            with self.subTest(check), mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=_fake_run), \
                    mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=_fake_extract), \
                    mock.patch.object(build_native_plugin, '_download'), \
                    mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}), \
                    mock.patch.object(build_native_plugin, check, side_effect=ValueError('stopped here')), \
                    self.assertRaisesRegex(ValueError, 'stopped here'):
                build_native_plugin.assemble(self.root / 'out', self.root / 'cache', platforms=['macos-arm64'], allow_dirty=True)
            self.assertFalse((self.root / 'out').exists())


class BuiltDistributionTests(LaboratoryCase):
    """Needs setuptools 77 or later, like the build tests of the viewer."""

    def test_the_wheel_and_the_source_distribution_have_every_module_but_these(self):
        require_build_backend()
        source = self.root / 'source'
        for raw in subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).split(b'\0'):
            name = raw.decode()
            if name.startswith(('agent_braid/', 'research/', 'integrations/', 'LICENSES/', 'examples/tooling/')) or '/' not in name:
                if name and (ROOT / name).is_file():
                    (source / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / name, source / name)
        out = self.root / 'dist'
        out.mkdir()
        names = run_python(BUILD, source, out)
        expected = {path.stem for path in (source / 'agent_braid').glob('*.py')} - LEFT_OUT
        wheel = out / names[1]
        with zipfile.ZipFile(wheel) as archive:
            self.assertEqual({Path(x).stem for x in archive.namelist() if Path(x).parent.as_posix() == 'agent_braid'}, expected)
        with tarfile.open(out / names[0]) as archive:
            self.assertEqual({Path(x).stem for x in archive.getnames() if x.endswith('.py') and Path(x).parent.name == 'agent_braid'}, expected)
        build_native_plugin.check_wheel_modules(wheel, self.root / 'content')
        build_native_plugin.check_laboratory_imports(self.root / 'content')


if __name__ == '__main__':
    unittest.main()
