#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Assemble an offline native plugin. Only this build step downloads dependencies."""
from __future__ import annotations
import argparse
import ast
import compileall
from datetime import datetime, timezone
import gzip
import hashlib
from importlib import metadata
import importlib.util
import json
import os
import py_compile
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent_braid.plugin_package import check_lightning_promotions, file_hash, inventory, verify_package
from agent_braid.tooling_assets import SkillBundleError, load_skill_bundle, parse_skill_frontmatter

VERSION = '0.1.0-alpha.10'
BUILD_TOOLS_LOCK = ROOT / 'requirements-build.txt'
DISTRIBUTION_ATTRIBUTES = '* -text -filter -ident\n'
WORKFLOWS_SOURCE = ROOT / 'integrations/agent-braid/plugin/workflows'
NOTICES_SOURCE = ROOT / 'integrations/agent-braid-notify'
OPENCODE_SOURCE = ROOT / 'integrations/agent-braid/plugin/opencode/index.js'
RUNTIME_LICENSES = ROOT / 'integrations/agent-braid/plugin/runtime-licenses'
# Parts of the upstream runtime that nothing in the package imports: the Tk windows and the programs that need them, the
# interface to Berkeley DB, and the installer of pip. They would add Tcl/Tk, X11, Berkeley DB and what pip carries.
OMITTED_MODULES = frozenset({'tkinter', '_tkinter', 'idlelib', 'turtle', 'turtledemo', '_dbm', 'ensurepip'})
# The terminal capability databases stay out too: the CLI and MCP never use them, and some entries are cyclic symlinks.
# So do the other copies of the interpreter: `launch` starts bin/python3.12, and no other native file names libpython.
OMITTED_RUNTIME = re.compile(
    r'python/(share/terminfo|bin/python3?|lib/libpython3[^/]*|bin/idle3[^/]*|lib/(lib)?(tcl|tk|itcl|thread)[^/]*|lib/python3\.12/'
    r'(tkinter|idlelib|turtledemo|ensurepip|turtle\.py|lib-dynload/_(dbm|tkinter)\.[^/]*))(/.*)?')
# The native files of CPython itself; every other one needs an entry in the licence list.
CPYTHON_NATIVE = re.compile(r'bin/python3\.12|lib/python3\.12/config-3\.12-[^/]*/python\.o')
PACKAGE_LICENSE = re.compile(r'\.dist-info/licenses/(license|copying)', re.IGNORECASE)
NATIVE_MAGIC = (b'\x7fELF', b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'!<ar')  # ELF, Mach-O, universal Mach-O, archive
ENGINEERING_MARKER = 'ENGINEERING-ONLY.json'
ENGINEERING_MARKER_VALUE = {
    'schema': 'agent-braid-plugin-engineering-only/v1', 'component': 'workflows', 'releasable': False,
    'reason': 'The workflow component is excluded from default builds until the ADR 0024 amendment is adopted; '
              'this package shares the unchanged version string and is never a releasable identity'}


def copy_tracked_workflows(source, destination):
    """Copy only Git-tracked regular files; ignored, untracked and symlinked content never ships.

    The companion of the notices, the licence texts and the skills that only the plugin has are copied with it too."""
    source = Path(source)
    listing = subprocess.check_output(['git', 'ls-files', '--cached', '-z', '--', '.'], cwd=source)
    names = sorted({os.fsdecode(raw) for raw in listing.split(b'\0') if raw})
    if not names:
        raise ValueError('The source directory has no tracked files')
    root = source.resolve(strict=True)
    for name in names:
        path = source / name
        if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
            raise ValueError(f'Source {name} is not a tracked regular file')
    for name in names:
        target = Path(destination) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
        shutil.copymode(source / name, target)


PLUGIN_NAME = 'agent-braid'
# The corresponding source is an asset of the release of the same tag, and not a part of the package.
SOURCE_ARCHIVE = f'agent-braid-{VERSION}-source.tar.gz'
SOURCE_URL = f'https://github.com/jayanez/agent-braid/releases/download/agent-braid--v{VERSION}/{SOURCE_ARCHIVE}'
SBOM_NAME = 'sbom.cdx.json'
VENDORED_WEB = ROOT / 'integrations/agent-braid-view/web/vendor/manifest.json'
# The SPDX identifiers that the licence lists and the packages use. Another text is written as a name, not as an expression.
SPDX_LICENSES = frozenset('''0BSD AGPL-3.0-only Apache-2.0 BSD-2-Clause BSD-3-Clause GPL-2.0-only LGPL-2.1-or-later LLVM-exception MIT MIT-0
    PSF-2.0 Unicode-3.0 Unicode-DFS-2016 Unlicense X11 Zlib bzip2-1.0.6'''.split())
# The companion of SPEC-094: a plugin of its own for Claude Code, only with --include-notices.
NOTICES_NAME = 'agent-braid-notify'
# Its closed layout, and whether the file is executable.
NOTICES_FILES = {'.claude-plugin/plugin.json': False, 'README.md': False, 'hooks/hooks.json': False,
                 'scripts/notify-hook.sh': True}
NOTICES_HANDLER = re.compile(r'notify-hook\.sh (H[1-6])\b')
# What a companion without H1 and H2 says of itself, where its user sees it (SPEC-094, rule 5 of the seeded measurement).
INBOX_ONLY_DESCRIPTION = ('Experimental inbox events for Agent Braid; it sends no notice. It needs the agent-braid plugin of the '
                          'same marketplace and does nothing without it.')
INBOX_ONLY_README = '''
**This build has the inbox events only.** The notice at `git merge` and `git rebase` and the end-of-turn report are not
registered: nothing checks a merge, and the model receives nothing. What this file says about them does not apply to this
build. The release notes say why.
'''


def stamp_companion(companion):
    """Write VERSION after the name in a copy of the companion's manifest: the source has no version, so it cannot be another one."""
    path = companion / '.claude-plugin/plugin.json'
    value = json.loads(path.read_text())
    if 'version' in value:
        raise ValueError('The manifest of the companion has a version in the source; the builder writes it')
    value = {'name': value.pop('name'), 'version': VERSION, **value}
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def keep_inbox_hooks(companion):
    """Take H1 and H2 out of a copy of the companion, and say so in its description and its README."""
    def write(path, value):  # in the order of the source, so that the two builds differ in nothing else
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')

    path = companion / 'hooks/hooks.json'
    value = json.loads(path.read_text())
    for event, groups in value['hooks'].items():
        value['hooks'][event] = [group for group in groups
                                 if not any(NOTICES_HANDLER.findall(hook['command'])[0] in ('H1', 'H2') for hook in group['hooks'])]
    write(path, value)
    path = companion / '.claude-plugin/plugin.json'
    write(path, {**json.loads(path.read_text()), 'description': INBOX_ONLY_DESCRIPTION})
    path = companion / 'README.md'
    title, _, rest = path.read_text().partition('\n')
    path.write_text(title + '\n' + INBOX_ONLY_README + rest)


def opencode_package_json():
    """The SPEC-068 package manifest, exactly: no dependencies, one dependency-free ES module."""
    return {'name': PLUGIN_NAME, 'version': VERSION, 'type': 'module', 'private': True,
            'license': 'AGPL-3.0-only', 'exports': {'.': './opencode/index.js'}}


def copy_tracked_opencode_entry(destination):
    """Copy the one Git-tracked regular OpenCode entry source; anything else never ships."""
    tracked = subprocess.run(['git', 'ls-files', '--error-unmatch', '--', OPENCODE_SOURCE.name],
                             cwd=OPENCODE_SOURCE.parent, capture_output=True).returncode == 0
    if not tracked or OPENCODE_SOURCE.is_symlink() or not OPENCODE_SOURCE.is_file():
        raise ValueError('The OpenCode entry source is not a tracked regular file')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OPENCODE_SOURCE, destination)


SKILL_SUBSTITUTIONS = {f'agent-braid-{x}': x for x in ('analyze', 'plan', 'evidence', 'execute', 'recover')}
# Plugin-only skills ship verbatim from integrations/agent-braid/plugin/<name>/.
PLUGIN_ONLY_SKILLS = ('setup', 'telemetry-audit')
# Experimental skill, packaged the same way but only with --include-harness (SPEC-080 amendment of 2026-12-24).
HARNESS_SKILL = 'harness'
PACKAGED_SKILL_NAMES = frozenset(SKILL_SUBSTITUTIONS.values()) | frozenset(PLUGIN_ONLY_SKILLS)
NAME_PATTERN = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
PREFIXED_TOKEN = re.compile(r'(?<![A-Za-z0-9-])agent-braid-(?:analyze|plan|evidence|execute|recover)(?![A-Za-z0-9-])')
FRONTMATTER_NAME = re.compile(r'^name: (\S+)$', re.M)


def package_skill(content):
    """Apply only the declared SPEC-054 substitutions to one canonical skill body.

    Rewrites the frontmatter ``name`` and backtick-quoted sibling references."""
    head, separator, rest = content.partition('\n---\n')
    match = FRONTMATTER_NAME.search(head)
    if not content.startswith('---\n') or not separator or not match or match.group(1) not in SKILL_SUBSTITUTIONS:
        raise ValueError('Canonical skill frontmatter name is not in the substitution table')
    head = FRONTMATTER_NAME.sub(lambda m: 'name: ' + SKILL_SUBSTITUTIONS[m.group(1)], head, count=1)
    rest = re.sub(r'`(agent-braid-[a-z]+)`', lambda m: '`' + SKILL_SUBSTITUTIONS.get(m.group(1), m.group(1)) + '`', rest)
    return head + separator + rest


def check_package_names(staging, *, opencode=False, harness=False, notices=False):
    """Fail unless every SPEC-054 packaged name matches the naming policy.

    ``staging`` is the marketplace root holding ``plugins/agent-braid``. A ``package.json`` is
    checked whenever present (SPEC-068) and required with ``opencode=True``. The harness skill must
    be there with ``harness=True`` and must not be there without it, and the same holds for the
    notices companion, its marketplace entry and ``notices=True`` (SPEC-094), or ``notices='inbox'``
    for one that registers only the inbox events. Every packaged
    skill's frontmatter must pass ``parse_skill_frontmatter`` (SPEC-080 OD-2)."""
    staging = Path(staging)
    plugin = staging / 'plugins' / PLUGIN_NAME

    def load(path):
        return json.loads(path.read_text())

    def require(condition, message):
        if not condition:
            raise ValueError('Naming policy violation: ' + message)

    require(load(plugin / 'plugin.json').get('name') == PLUGIN_NAME, 'plugin.json name')
    require(load(plugin / '.claude-plugin/plugin.json').get('name') == PLUGIN_NAME, '.claude-plugin/plugin.json name')
    for path in (staging / '.agents/plugins/marketplace.json', staging / '.claude-plugin/marketplace.json'):
        market = load(path)
        require(market.get('name') == PLUGIN_NAME, f'{path.name} marketplace name')
        names = [PLUGIN_NAME, NOTICES_NAME] if notices and path.parent.name == '.claude-plugin' else [PLUGIN_NAME]
        require([x.get('name') for x in market.get('plugins', [])] == names, f'{path.name} entry name')
    companion = staging / 'plugins' / NOTICES_NAME
    require(companion.exists() == bool(notices), 'companion directory')
    if notices:
        require({name: entry.get('executable') for name, entry in inventory(companion).items()} == NOTICES_FILES,
                'companion layout')
        manifest = load(companion / '.claude-plugin/plugin.json')
        require((manifest.get('name'), manifest.get('version')) == (NOTICES_NAME, VERSION), 'companion name or version')
        require('experimental' in manifest.get('description', '').lower(), 'companion description')
        require('dependencies' not in manifest, 'companion declares dependencies')
        handlers = set(NOTICES_HANDLER.findall((companion / 'hooks/hooks.json').read_text()))
        require(handlers == {'H3', 'H4', 'H5', 'H6'} | (set() if notices == 'inbox' else {'H1', 'H2'}), 'companion hooks')
    for filename in ('mcp.json', '.mcp.json'):
        require(list(load(plugin / filename).get('mcpServers', {})) == [PLUGIN_NAME], f'{filename} server key')
    manifest = plugin / 'package.json'
    if opencode:
        require(manifest.is_file(), 'package.json is missing')
    if manifest.is_file():
        package = load(manifest)
        require(package.get('name') == PLUGIN_NAME, 'package.json name')
        require(not any(key.lower().endswith('dependencies') for key in package), 'package.json declares dependencies')
        require(package == opencode_package_json(), 'package.json differs from the contract')
        require((plugin / 'opencode/index.js').is_file(), 'opencode/index.js is missing')
        require(not any(path.is_symlink() for path in plugin.rglob('*')), 'symlink in the plugin directory')
    skills = plugin / 'skills'
    directories = sorted(x.name for x in skills.iterdir() if x.is_dir())
    require(set(directories) == PACKAGED_SKILL_NAMES | ({HARNESS_SKILL} if harness else set()), f'skill directories {directories}')
    for directory in directories:
        text = (skills / directory / 'SKILL.md').read_text()
        match = FRONTMATTER_NAME.search(text.partition('\n---\n')[0])
        require(match and match.group(1) == directory, f'skill {directory} frontmatter name differs from directory')
        # SPEC-080 OD-2: only name, description, compatibility and metadata; license is metadata.license.
        try:
            parse_skill_frontmatter(text, directory)
        except SkillBundleError as exc:
            require(False, str(exc))
        require(NAME_PATTERN.match(directory) and len(directory) <= 64, f'skill name {directory} is not portable')
        for path in (skills / directory).rglob('*'):
            if path.is_file() and PREFIXED_TOKEN.search(path.read_text(errors='ignore')):
                require(False, f'prefixed skill token remains in {path.relative_to(plugin)}')


def extract_runtime(archive, destination, expected):
    if file_hash(archive) != expected:
        raise ValueError('Runtime archive SHA-256 mismatch')
    with tarfile.open(archive, 'r:gz') as stream:
        members = stream.getmembers()
        if len(members) > 15000 or sum(x.size for x in members) > 512 * 1024 * 1024:
            raise ValueError('Runtime archive exceeds extraction bounds')
        if any(not x.name.startswith('python/') or x.isdev() or x.isfifo() for x in members):
            raise ValueError('Runtime archive has unexpected entries')
        members = [item for item in members if not OMITTED_RUNTIME.fullmatch(item.name.rstrip('/'))]
        stream.extractall(destination, members=members, filter='data')
    return destination / 'python'



def check_omitted_imports(site):
    """Stop the build when a packaged module imports a part of the runtime that ``extract_runtime`` leaves out."""
    for path in sorted(Path(site).rglob('*.py')):
        for node in ast.walk(ast.parse(path.read_bytes())):
            names = [x.name for x in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            for name in names:
                if name.partition('.')[0] in OMITTED_MODULES:
                    raise ValueError(f'{path.relative_to(site).as_posix()} imports {name}, which the package leaves out')


def laboratory_modules():
    """The modules that ``build_support.py`` leaves out, read from its text: the module itself needs setuptools."""
    for node in ast.parse((ROOT / 'build_support.py').read_bytes()).body:
        if isinstance(node, ast.Assign) and [getattr(x, 'id', None) for x in node.targets] == ['LABORATORY_MODULES']:
            return frozenset(ast.literal_eval(node.value))
    raise ValueError('build_support.py does not say which modules it leaves out')


def check_laboratory_imports(site):
    """Stop the build when a packaged module imports a laboratory module, also inside a function, or names one in a string.

    A name counts as a whole word anywhere in a string, as in a path, a command or a dynamic import; only a docstring may have
    it. A name that the code puts together from parts is not found."""
    left_out = laboratory_modules()
    for path in sorted(Path(site).rglob('*.py')):
        nodes = list(ast.walk(ast.parse(path.read_bytes())))
        docstrings = {id(x.value) for x in nodes if isinstance(x, ast.Expr)}  # a string that is a whole statement
        for node in nodes:
            if isinstance(node, ast.Import):
                names = [part for x in node.names for part in x.name.split('.')]
            elif isinstance(node, ast.ImportFrom):
                names = [*(node.module or '').split('.'), *(x.name for x in node.names)]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                names = re.findall(r'\w+', node.value)
            else:
                continue
            for name in left_out.intersection(names):
                raise ValueError(f'{path.relative_to(site).as_posix()} uses {name}, a laboratory module that the package leaves out')


# Runs without site-packages and with the folder of the wheel as the only place of the product.
IMPORT_EVERY_MODULE = '''
import importlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(root))
for path in sorted(root.rglob('*.py')):
    if path.name != '__main__.py':
        importlib.import_module('.'.join(path.relative_to(root).with_suffix('').parts).removesuffix('.__init__'))
'''


def check_wheel_modules(wheel, scratch):
    """Stop the build when the wheel has a laboratory module, or a module that does not import from the wheel alone."""
    with zipfile.ZipFile(wheel) as archive:
        found = sorted(x for x in archive.namelist() if x.startswith('agent_braid/') and Path(x).stem in laboratory_modules())
        if found:
            raise ValueError(f"The wheel has laboratory modules: {', '.join(found)}")
        archive.extractall(scratch)
    subprocess.run([sys.executable, '-I', '-S', '-B', '-c', IMPORT_EVERY_MODULE, str(scratch)], check=True)


def check_license_texts(directory, texts):
    """Stop the build unless each text is there with the bytes that the list gives by digest."""
    for name, digest in texts.items():
        if not _has_text(directory, name):
            raise ValueError(f'{name} has no licence text')
        if file_hash(Path(directory) / name) != digest:
            raise ValueError(f'{name} is not the text of the list')


def check_sbom(path, package, libraries, listed):
    """Stop the build when an SBOM of a wheel names a part that neither licence list knows in exactly that version.

    A crate of the registry is known by the digest of its archive, and a crate of the wheel itself by the wheel."""
    crates = {(x['name'], x['version'], x['sha256']) for x in listed['crates']
              if x['texts'] and set(x['texts']) <= set(listed['texts'])}
    own = {(x['name'], x['version'], x['partOf']) for x in listed['ownCrates']}
    sbom = json.loads(path.read_text(encoding='utf-8'))
    parts = [*filter(None, [sbom.get('metadata', {}).get('component')]), *sbom.get('components', [])]
    for part in parts:
        parts += part.get('components', [])  # the loop goes on with them
        purl, _, origin = part.get('purl', '').partition('?')
        kind, _, crate = purl.partition('pkg:cargo/')
        name, _, version = urllib.parse.unquote(crate).rpartition('@')
        if kind or not crate:
            known = purl in libraries
        elif origin:
            known = origin.startswith('download_url=file:') and (name, version, package) in own
        else:
            known = any((name, version, x['content']) in crates for x in part.get('hashes', []) if x['alg'] == 'SHA-256')
        if not known:
            raise ValueError(f"The licence list does not know {part.get('name')} {part.get('version')} in {path.name} of {package}")


def runtime_libraries(runtime, platform, archive_sha256, licenses):
    """The third-party libraries inside one runtime, each with its licence text; a ValueError when one has none.

    ``libraries.json`` says what upstream linked into each extension module of the archive with this digest, and
    ``crates.json`` has the Rust crates that the SBOMs of the wheels name. A native file or a crate that they do not know, a
    text with another digest, or a package without a licence file also stops the build."""
    listed, crates = (json.loads((Path(licenses) / x).read_text(encoding='utf-8')) for x in ('libraries.json', 'crates.json'))
    check_license_texts(licenses, {**listed['texts'], **crates['texts']})
    entry = listed['runtimes'][platform]
    if entry['archiveSha256'] != archive_sha256:
        raise ValueError(f'The licence list is for another runtime archive of {platform}')
    links = {'python'}.union(*entry['builtin'].values())
    packaged, prefix = set(), 'lib/python3.12/site-packages/'
    for path in sorted(Path(runtime).rglob('*')):
        if not path.is_file():
            continue
        with path.open('rb') as stream:
            if stream.read(4) not in NATIVE_MAGIC:
                continue
        name = path.relative_to(runtime).as_posix()
        module = re.fullmatch(r'lib/python3\.12/lib-dynload/(\w+)\.[^/]*', name)
        if name.startswith(prefix):
            packaged.add(name.removeprefix(prefix))
        elif module and module[1] in entry['shared']:
            links.update(entry['shared'][module[1]])
        elif not CPYTHON_NATIVE.fullmatch(name):
            raise ValueError(f'The licence list does not know the native file {name} of {platform}')
    for package in metadata.distributions(path=[str(Path(runtime) / prefix)]):
        name, files = package.metadata['Name'], {str(x) for x in package.files or []}
        if not any(PACKAGE_LICENSE.search(x) and _has_text(Path(runtime) / prefix, x) for x in files):
            raise ValueError(f'{name} {package.version} has no licence text')
        wheel = entry['wheels'].get(name)
        sboms = sorted(x for x in files if '.dist-info/sboms/' in x)
        if [Path(x).name for x in sboms] != (wheel['sboms'] if wheel else []):
            raise ValueError(f'The licence list does not know the SBOMs of {name} {package.version}')
        for sbom in sboms:
            check_sbom(Path(runtime) / prefix / sbom, name, {x['purl'] for x in listed['libraries'] if 'purl' in x}, crates)
        if files & packaged:
            packaged -= files
            if not wheel or wheel['version'] != package.version:
                raise ValueError(f'The licence list does not know the native files of {name} {package.version}')
            links.update(wheel['links'])
    if packaged:
        raise ValueError(f'No package owns these native files: {", ".join(sorted(packaged))}')
    libraries = [x for x in listed['libraries'] if links & set(x['links'])]
    unknown = links.difference(*(x['links'] for x in libraries if x['text'] in listed['texts']))
    if unknown:
        raise ValueError(f'These libraries of {platform} have no licence text: {", ".join(sorted(unknown))}')
    return [{'name': x['name'], 'version': x['version'], 'license': x['license'], 'text': 'LICENSES/runtime/' + x['text']}
            for x in libraries]


def _has_text(directory, name):
    path = Path(directory) / name
    return path.is_file() and bool(path.read_bytes().strip())


def materialize_runtime_links(runtime):
    """Native managers may omit symlinks; ship contained regular alias files."""
    runtime = Path(runtime).resolve(strict=True)
    aliases = []
    # Sorted: the list is written to provenance.json, and a file system returns names in any order.
    for path in sorted(runtime.rglob('*')):
        if not path.is_symlink():
            continue
        target = path.resolve(strict=True)
        if not target.is_relative_to(runtime) or not target.is_file():
            raise ValueError('Runtime alias must target a contained regular file')
        aliases.append((path, target))
    result = []
    for path, target in aliases:
        result.append({'path': path.relative_to(runtime).as_posix(),
                       'target': target.relative_to(runtime).as_posix()})
        path.unlink()
        shutil.copy2(target, path)
    return result


def prepare_bytecode(runtime, platform):
    """Keep core Python subprocesses read-only after relocation/Git timestamp changes."""
    if sys.version_info[:2] != (3, 12):
        raise ValueError('Native CPython 3.12 builds require a Python 3.12 build interpreter')
    library = runtime / 'lib/python3.12'
    for path in library.rglob('__pycache__'):
        shutil.rmtree(path)
    if not compileall.compile_dir(str(library), quiet=2, force=True, optimize=0,
            ddir=f'/agent-braid/runtime/{platform}/lib/python3.12',
            invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH):
        raise ValueError('Could not precompile every bundled Python source')
    return {'mode': 'checked-hash', 'compiler': sys.version, 'optimization': 0,
            'reason': 'Core subprocesses use sys.executable without -B; hash caches survive Git/relocation mtimes'}


def _json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')


def _download(path, entry):
    if not path.exists():
        temporary = path.with_suffix('.partial')
        try:
            with urllib.request.urlopen(entry['url'], timeout=60) as source, temporary.open('xb') as target:
                size = 0
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    if size > 64 * 1024 * 1024:
                        raise ValueError('Runtime download exceeds archive limit')
                    target.write(chunk)
            if file_hash(temporary) != entry['sha256']:
                raise ValueError('Runtime archive SHA-256 mismatch')
            temporary.rename(path)
        finally:
            temporary.unlink(missing_ok=True)
    if file_hash(path) != entry['sha256']:
        raise ValueError('Cached runtime SHA-256 mismatch')


def drop_target_install_artifacts(site):
    """Remove what ``pip install --target`` writes outside the importable packages.

    Console scripts land in ``site-packages/bin`` with the build interpreter's absolute path as their
    first line, and a local wheel gets a ``direct_url.json`` holding the build folder. The product starts
    only through ``launch``, so neither ships; their RECORD lines go too (other RECORD bytes, including
    CRLF line ends, are kept exactly).
    """
    site = Path(site)
    removed = []
    scripts = site / 'bin'
    if scripts.is_dir():
        removed += sorted('bin/' + path.name for path in scripts.iterdir())
        shutil.rmtree(scripts)
    for dist_info in sorted(site.glob('*.dist-info')):
        direct_url = dist_info / 'direct_url.json'
        if direct_url.is_file():
            direct_url.unlink()
            removed.append(f'{dist_info.name}/direct_url.json')
        record = dist_info / 'RECORD'
        if record.is_file():
            lines = record.read_bytes().splitlines(keepends=True)
            kept = [line for line in lines if not line.startswith(b'../../bin/')
                    and line.split(b',', 1)[0] != f'{dist_info.name}/direct_url.json'.encode()]
            if kept != lines:
                record.write_bytes(b''.join(kept))
    return removed


def check_no_builder_paths(tree, needles):
    """Stop the build if any packaged file contains a local build path (interpreter, checkout, build folder)."""
    tree = Path(tree)
    patterns = sorted({os.fsencode(str(n)) for n in needles if n and len(str(n)) > 1}, key=len, reverse=True)
    hits = []
    for path in sorted(tree.rglob('*')):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            if any(pattern in data for pattern in patterns):
                hits.append(path.relative_to(tree).as_posix())
    if hits:
        raise ValueError('Packaged files contain a local build path: ' + ', '.join(hits[:10]))


def write_source_archive(path, root, relatives, epoch):
    """Write the corresponding-source ``.tar.gz`` with bytes that depend only on the tracked files.

    Names are sorted; every member has the commit time, uid/gid 0, no user or group name and mode 0644
    or 0755; the gzip header has no file name and a zero time. Two builds of one commit at different
    paths, by different users or at different times therefore write the same archive.
    """
    def normalize(info):
        info.mtime = epoch
        info.uid = info.gid = 0
        info.uname = info.gname = ''
        info.mode = 0o755 if info.mode & 0o111 else 0o644
        return info
    with Path(path).open('wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as stream, \
            tarfile.open(fileobj=stream, mode='w', format=tarfile.PAX_FORMAT) as archive:
        for relative in sorted(set(relatives)):
            file = Path(root) / relative
            if file.is_file() and not file.is_symlink():
                archive.add(file, arcname=relative, recursive=False, filter=normalize)


def package_readme(text, commit):
    """The README of the package with the two places where the corresponding source is; a ValueError when one is not named."""
    for token, value in (('{sourceArchiveUrl}', SOURCE_URL), ('{sourceCommit}', commit)):
        if token not in text:
            raise ValueError(f'The package README does not say where the source is: {token} is missing')
        text = text.replace(token, value)
    return text


def software_bill(runtimes, dependencies, licenses, vendored, source_sha256, epoch):
    """The components of the package as CycloneDX 1.6 JSON, from the lists that the build has checked and nothing else.

    ``runtimes`` and ``dependencies`` are those of ``provenance.json``; ``licenses`` has ``libraries.json`` and ``crates.json``."""
    listed, crates = (json.loads((Path(licenses) / x).read_text(encoding='utf-8')) for x in ('libraries.json', 'crates.json'))
    components = {}

    def add(name, version, license, platforms, *, purl=None, sha256=None, **more):
        stated = version if version[:1].isdigit() else None  # one library has a sentence there
        key = purl or (f'{name}@{stated}' if stated else name)
        words = set(re.findall(r'[^\s()]+', license)) - {'AND', 'OR', 'WITH'}
        component = components.setdefault(key, {
            'type': 'library', 'bom-ref': key, 'name': name, **({'version': stated} if stated else {}),
            'licenses': [{'expression': license} if words <= SPDX_LICENSES else {'license': {'name': license}}],
            **({'purl': purl} if purl else {}), **({'hashes': [{'alg': 'SHA-256', 'content': sha256}]} if sha256 else {}),
            **more, 'properties': []})
        component['properties'] += [{'name': 'agent-braid:platform', 'value': x} for x in platforms]

    purls = {(x['name'], x['version']): x.get('purl') for x in listed['libraries']}
    for platform, runtime in sorted(runtimes.items()):
        for library in runtime['libraries']:
            add(library['name'], library['version'], library['license'], [platform], purl=purls[library['name'], library['version']])
        for package in dependencies[platform]:
            name = package['name'].lower().replace('_', '-')
            add(package['name'], package['version'], package['license'], [platform],  # the product itself is not on PyPI
                purl=None if name == PLUGIN_NAME else f"pkg:pypi/{name}@{package['version']}")
    components[next(x for x in components if x.startswith('CPython@'))]['externalReferences'] = [
        {'type': 'distribution', 'url': runtime['url'], 'comment': platform, 'hashes': [{'alg': 'SHA-256', 'content': runtime['sha256']}]}
        for platform, runtime in sorted(runtimes.items())]
    for crate in crates['crates']:
        add(crate['name'], crate['version'], crate['license'], sorted(runtimes),
            purl=f"pkg:cargo/{crate['name']}@{crate['version']}", sha256=crate['sha256'])
    stated = {x['name']: x['license'] for x in next(iter(dependencies.values()))}
    for crate in crates['ownCrates']:
        if crate['partOf'] in stated:
            add(crate['name'], crate['version'], stated[crate['partOf']], sorted(runtimes), description=f"A crate of {crate['partOf']}")
    add(vendored['package'], vendored['version'], 'MIT', sorted(runtimes), purl=f"pkg:npm/{vendored['package']}@{vendored['version']}")
    root = f'{PLUGIN_NAME}-plugin@{VERSION}'
    limits = [*listed['notListed'], 'The list has every crate that an SBOM of a wheel names, also those that only its build uses.']
    return {'$schema': 'http://cyclonedx.org/schema/bom-1.6.schema.json', 'bomFormat': 'CycloneDX', 'specVersion': '1.6', 'version': 1,
            'metadata': {'timestamp': datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                         'component': {'type': 'application', 'bom-ref': root, 'name': PLUGIN_NAME, 'version': VERSION,
                                       'licenses': [{'expression': 'AGPL-3.0-only'}],
                                       'externalReferences': [{'type': 'source-distribution', 'url': SOURCE_URL,
                                                               'hashes': [{'alg': 'SHA-256', 'content': source_sha256}]}]},
                         'properties': [{'name': 'agent-braid:limit', 'value': x} for x in limits]},
            'components': [components[x] for x in sorted(components)],
            'compositions': [{'aggregate': 'incomplete', 'assemblies': [root]}]}


def tree_digest(root):
    """One SHA-256 for a whole build: every path, its content hash and its executable bit."""
    return hashlib.sha256(json.dumps(inventory(root), sort_keys=True).encode()).hexdigest()


def wheel_digest(wheel):
    """One SHA-256 for what a wheel holds. The file itself also has the modes of the checkout, which follow its umask."""
    with zipfile.ZipFile(wheel) as archive:
        rows = sorted([item.filename, hashlib.sha256(archive.read(item)).hexdigest(), bool(item.external_attr >> 16 & 0o111)]
                      for item in archive.infolist())
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def verify_engineering_marker(plugin):
    """The workflow directory and the engineering-only marker exist together or not at all."""
    plugin = Path(plugin)
    marker = plugin / ENGINEERING_MARKER
    present = (plugin / 'workflows').exists()
    if present != marker.is_file() or (present and json.loads(marker.read_text()) != ENGINEERING_MARKER_VALUE):
        raise ValueError('Workflow component and engineering-only marker disagree')


def assemble(output, cache, *, platforms=None, allow_dirty=False, include_workflows=False, include_opencode=True,
             include_harness=False, include_notices=False):
    output = Path(output).resolve()
    source_output = output.with_name(output.name + '-source')
    if output.exists() or source_output.exists() or output.is_relative_to(ROOT):
        raise ValueError('Build into a new directory outside the source checkout; the one with -source after its name must be new too')
    dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT))
    if dirty and not allow_dirty:
        raise ValueError('Commit the exact candidate before building, or explicitly mark an --allow-dirty engineering artifact')
    if include_workflows and not WORKFLOWS_SOURCE.is_dir():
        raise ValueError('The workflow source directory is missing')
    # SPEC-073 REQ-004 (OD-2): a release build refuses a promoted skill that disagrees with the export.
    promotion_warnings = check_lightning_promotions(ROOT, release=not allow_dirty)
    candidate = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    # Timestamps written by the build (wheel entries, source archive) come from the commit, not the clock.
    epoch = int(subprocess.check_output(['git', 'log', '-1', '--format=%ct', 'HEAD'], cwd=ROOT, text=True))
    lock = json.loads((ROOT / 'integrations/agent-braid/plugin/runtime-lock.json').read_text())
    selected = platforms or list(lock['platforms'])
    if set(selected) - set(lock['platforms']):
        raise ValueError('Unknown runtime platform')
    cache = Path(cache).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.plugin-build-', dir=output.parent) as name:
        staging = Path(name)
        # Git marketplaces must retain wheel RECORD/CPython CRLF bytes exactly.
        (staging / '.gitattributes').write_text(DISTRIBUTION_ATTRIBUTES)
        plugin = staging / 'plugins/agent-braid'
        plugin.mkdir(parents=True)
        # Corresponding tracked sources only; never package unrelated untracked local files.
        # Decision: the default (non-opt-in) source archive keeps the tracked workflow sources. The AGPL
        # corresponding-source obligation covers the repository at this commit, and the files are inert
        # source text there; only the plugin tree (plugin/workflows) is gated by --include-workflows.
        sources = staging / 'sources'
        sources.mkdir()
        source_archive = sources / SOURCE_ARCHIVE
        paths = subprocess.check_output(['git', 'ls-files', '--cached', '-z'], cwd=ROOT).split(b'\0')
        write_source_archive(source_archive, ROOT, [os.fsdecode(raw) for raw in paths if raw], epoch)
        # The wheel is built from that archive: setuptools takes every file of a build/lib that an earlier build left in a checkout.
        checkout = staging / 'checkout'
        with tarfile.open(source_archive, 'r:gz') as stream:
            stream.extractall(checkout, filter='data')
        wheels = staging / 'wheels'
        subprocess.run([sys.executable, '-m', 'build', '--wheel', '--outdir', str(wheels), str(checkout)], check=True,
                       # The constraint pins the build backend, whose version is written into the wheel.
                       # pip splits this variable at spaces, so it gets a URL and not a path.
                       env={**os.environ, 'SOURCE_DATE_EPOCH': str(epoch), 'PIP_CONSTRAINT': BUILD_TOOLS_LOCK.as_uri()})
        wheel = next(wheels.glob('*.whl'))
        check_wheel_modules(wheel, wheels / 'content')
        # First, so that the check of each runtime reads the texts that ship.
        copy_tracked_workflows(ROOT / 'LICENSES', plugin / 'LICENSES')
        copy_tracked_workflows(RUNTIME_LICENSES, plugin / 'LICENSES/runtime')
        runtime_provenance = {}
        package_licenses = {}
        for platform in selected:
            entry = lock['platforms'][platform]
            archive = cache / f'{platform}.tar.gz'
            _download(archive, entry)
            extraction = staging / f'extract-{platform}'
            extraction.mkdir()
            runtime = extract_runtime(archive, extraction, entry['sha256'])
            target = plugin / 'runtime' / platform
            target.parent.mkdir(exist_ok=True)
            shutil.move(str(runtime), target)
            site = target / 'lib/python3.12/site-packages'
            # Runtime archives include pip for general use; product startup never installs packages.
            for path in site.glob('pip*'):
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
            command = [sys.executable, '-m', 'pip', '--isolated', 'install', '--no-compile', '--only-binary=:all:',
                       '--implementation', 'cp', '--python-version', '3.12', '--abi', 'cp312', '--abi', 'abi3',
                       '--target', str(site), '--require-hashes', '-r', str(ROOT / 'requirements-native-plugin.txt')]
            for wheel_platform in entry['wheelPlatforms']:
                command += ['--platform', wheel_platform]
            subprocess.run(command, check=True)
            subprocess.run([sys.executable, '-m', 'pip', '--isolated', 'install', '--no-deps', '--no-compile',
                            '--target', str(site), str(wheel)], check=True)
            drop_target_install_artifacts(site)
            aliases = materialize_runtime_links(target)
            check_omitted_imports(site)
            check_laboratory_imports(site)
            libraries = runtime_libraries(target, platform, entry['sha256'], plugin / 'LICENSES/runtime')
            bytecode = prepare_bytecode(target, platform)
            runtime_provenance[platform] = {**entry, 'pythonVersion': lock['pythonVersion'], 'build': lock['build'], 'bytecode': bytecode, 'materializedAliases': aliases,
                                            'libraries': libraries}
            package_licenses[platform] = sorted([{'name': d.metadata['Name'], 'version': d.version,
                'license': d.metadata.get('License-Expression') or d.metadata.get('License', 'unknown'),
                'licenseFiles': [str(p) for p in (d.files or []) if 'license' in str(p).lower() or 'copying' in str(p).lower()]}
                for d in metadata.distributions(path=[str(site)])], key=lambda x: x['name'].lower())
        bundle = load_skill_bundle(source_checkout=True)
        skill_provenance = []
        for skill in bundle.skills:
            packaged = package_skill(skill.content)
            destination = plugin / 'skills' / SKILL_SUBSTITUTIONS[skill.name] / 'SKILL.md'
            destination.parent.mkdir(parents=True)
            destination.write_text(packaged)
            skill_provenance.append({'canonicalName': skill.name, 'packagedName': SKILL_SUBSTITUTIONS[skill.name],
                'canonicalSha256': skill.sha256, 'packagedSha256': hashlib.sha256(packaged.encode()).hexdigest()})
        for plugin_only in PLUGIN_ONLY_SKILLS + ((HARNESS_SKILL,) if include_harness else ()):
            # Not shutil.copytree: it would ship ignored files and the targets of links, which the clean check does not see.
            copy_tracked_workflows(ROOT / 'integrations/agent-braid/plugin' / plugin_only, plugin / 'skills' / plugin_only)
        if include_workflows:
            # Pre-adoption guard: Claude-only component, opt-in, never a releasable identity.
            copy_tracked_workflows(WORKFLOWS_SOURCE, plugin / 'workflows')
            _json(plugin / ENGINEERING_MARKER, ENGINEERING_MARKER_VALUE)
        if include_opencode:
            copy_tracked_opencode_entry(plugin / 'opencode/index.js')
            _json(plugin / 'package.json', opencode_package_json())
        launch = plugin / 'launch'
        launch.write_text('''#!/bin/sh
set -eu
# Before the first program starts: a relative or empty entry of PATH names a directory below the current one, which can be
# a repository that carries a `git` of its own. Only the absolute entries stay, here and in every program started below.
plugin_rest=${PATH-}:
plugin_path=
while [ -n "$plugin_rest" ]; do
  plugin_entry=${plugin_rest%%:*}
  plugin_rest=${plugin_rest#*:}
  case "$plugin_entry" in /*) plugin_path=$plugin_path${plugin_path:+:}$plugin_entry ;; esac
done
export PATH="${plugin_path:-/usr/bin:/bin}"
case "$0" in */*) ;; *) echo 'Agent Braid: start launch by its path' >&2; exit 2 ;; esac
plugin_root=$(CDPATH= cd -- "${0%/*}/" && pwd -P)
plugin_system="$(uname -s) $(uname -m)"
case "$plugin_system" in
  'Darwin arm64') plugin_platform=macos-arm64 ;;
  'Linux x86_64') plugin_platform=linux-x86_64 ;;
  *)
    [ "$plugin_system" != 'Darwin x86_64' ] || plugin_system="$plugin_system (on an Apple silicon Mac, use a terminal that does not run under Rosetta)"
    printf '%s\\n' "Agent Braid: Unsupported platform: $plugin_system. The native plugin runs on macOS on Apple silicon (arm64) and on Linux x86_64 with glibc 2.28 or later. On other platforms use the Python fallback install: https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/INSTALL.md" >&2
    exit 2 ;;
esac
plugin_python="$plugin_root/runtime/$plugin_platform/bin/python3.12"
[ -x "$plugin_python" ] || { echo 'Agent Braid: runtime missing; reinstall the native plugin' >&2; exit 2; }
export AGENT_BRAID_PLUGIN_ROOT="$plugin_root"
exec "$plugin_python" -I -B -m agent_braid "$@"
''')
        launch.chmod(0o755)
        common = {'name': 'agent-braid', 'version': VERSION, 'description': 'Inspect agent interactions with evidence and explicit workspace boundaries.',
                  'author': {'name': 'Juan Antonio Yáñez García'}, 'license': 'AGPL-3.0-only',
                  'homepage': 'https://github.com/jayanez/agent-braid', 'repository': 'https://github.com/jayanez/agent-braid'}
        _json(plugin / 'plugin.json', {'$schema': 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json', **common,
            'extensions': {'com.openai': {'onboardingSkill': './skills/setup/SKILL.md', 'requires_local_executor': True,
                'interface': {'displayName': 'Agent Braid', 'shortDescription': 'Inspect agent interactions',
                    'longDescription': common['description'], 'developerName': common['author']['name'],
                    'category': 'Developer Tools', 'websiteURL': common['homepage'],
                    'supportURL': common['homepage'] + '/issues',
                    'privacyPolicyURL': common['homepage'] + '/blob/develop/docs/tooling/PLUGIN_PRIVACY.md',
                    'termsOfServiceURL': common['homepage'] + '/blob/develop/LICENSE',
                    'composerIcon': './assets/icon.svg', 'logo': './assets/icon.svg'}}}})
        _json(plugin / '.claude-plugin/plugin.json', common)
        args = ['plugin', 'serve', '--plugin-root']
        _json(plugin / 'mcp.json', {'$schema': 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',
            'mcpServers': {'agent-braid': {'type': 'stdio', 'command': './launch',
                'args': ['plugin', 'serve']}}})
        _json(plugin / '.mcp.json', {'mcpServers': {'agent-braid': {'command': '${CLAUDE_PLUGIN_ROOT}/launch',
            'args': args + ['${CLAUDE_PLUGIN_ROOT}']}}})
        _json(staging / '.agents/plugins/marketplace.json', {'name': 'agent-braid', 'interface': {'displayName': 'Agent Braid'},
            'plugins': [{'name': 'agent-braid', 'source': {'source': 'local', 'path': './plugins/agent-braid'},
                'policy': {'installation': 'AVAILABLE', 'authentication': 'ON_USE'}, 'category': 'Developer Tools'}]})
        _json(staging / '.claude-plugin/marketplace.json', {'name': 'agent-braid', 'owner': common['author'],
            'plugins': [{'name': 'agent-braid', 'source': './plugins/agent-braid', 'description': common['description'], 'version': VERSION}]})
        if include_notices:
            companion = staging / 'plugins' / NOTICES_NAME
            copy_tracked_workflows(NOTICES_SOURCE, companion)
            stamp_companion(companion)
            if include_notices == 'inbox':
                keep_inbox_hooks(companion)
            manifest = json.loads((companion / '.claude-plugin/plugin.json').read_text())
            market = json.loads((staging / '.claude-plugin/marketplace.json').read_text())
            market['plugins'].append({'name': NOTICES_NAME, 'source': f'./plugins/{NOTICES_NAME}',
                                      'description': manifest['description'], 'version': manifest['version']})
            _json(staging / '.claude-plugin/marketplace.json', market)
        for filename in ('LICENSE', 'NOTICE', 'TRADEMARKS.md'):
            shutil.copyfile(ROOT / filename, plugin / filename)
        readme = (ROOT / 'docs/tooling/PLUGIN_PACKAGE_README.md').read_text(encoding='utf-8')
        (plugin / 'README.md').write_text(package_readme(readme, candidate), encoding='utf-8')
        _json(plugin / SBOM_NAME, software_bill(runtime_provenance, package_licenses, plugin / 'LICENSES/runtime',
                                                json.loads(VENDORED_WEB.read_text()), file_hash(source_archive), epoch))
        (plugin / 'assets').mkdir()
        shutil.copyfile(ROOT / 'integrations/agent-braid/plugin/icon.svg', plugin / 'assets/icon.svg')
        _json(plugin / 'provenance.json', {'schema': 'agent-braid-plugin-provenance/v1', 'version': VERSION,
            'sourceCommit': candidate, 'sourceDirty': dirty,
            'correspondingSource': {'url': SOURCE_URL, 'sha256': file_hash(source_archive)}, 'wheelContentSha256': wheel_digest(wheel),
            'dependencyLockSha256': file_hash(ROOT / 'requirements-native-plugin.txt'),
            'buildToolsLockSha256': file_hash(BUILD_TOOLS_LOCK),
            # The one version that PIP_CONSTRAINT lets the wheel build use.
            'setuptoolsVersion': re.search(r'^setuptools==(\S+)', BUILD_TOOLS_LOCK.read_text(), re.M)[1], 'runtimes': runtime_provenance,
            'dependencies': package_licenses, 'canonicalSkills': bundle.inventory(),
            'skillNaming': {'policy': 'SPEC-054', 'substitutions': SKILL_SUBSTITUTIONS, 'skills': skill_provenance},
            **({'hosts': ['codex', 'claude', 'opencode']} if include_opencode else {}),
            **({'experimentalSkills': [HARNESS_SKILL]} if include_harness else {}),
            'limits': ['Engineering package; no native conformance, publisher authentication or official approval implied']})
        if include_workflows:
            provenance_path = plugin / 'provenance.json'
            provenance = json.loads(provenance_path.read_text())
            provenance['engineeringOnly'] = {'component': 'workflows', 'marker': ENGINEERING_MARKER}
            _json(provenance_path, provenance)
        check_package_names(staging, opencode=include_opencode, harness=include_harness, notices=include_notices)
        _json(plugin / 'package-inventory.json', {'schema': 'agent-braid-plugin-package/v1', 'version': VERSION,
                                                'files': inventory(plugin)})
        verify_package(plugin)
        verify_engineering_marker(plugin)
        if include_notices:
            _json(companion / 'package-inventory.json', {'schema': 'agent-braid-plugin-package/v1', 'version': VERSION,
                                                         'files': inventory(companion)})
            verify_package(companion)
        for path in (wheels, checkout, *staging.glob('extract-*')):
            shutil.rmtree(path)
        # Specific local paths only: a generic interpreter prefix such as /usr would match ordinary shebangs.
        # A per-user home (/Users/<name>, /home/<name>) is included: no packaged byte may name the builder's
        # account. A shallow home such as /root is skipped, because upstream runtime files name it.
        home = Path.home().resolve()
        check_no_builder_paths(staging, (ROOT, staging.resolve(), output.parent, cache,
                                         *([home] if len(home.parts) >= 3 else []),
                                         *([Path(sys.prefix).resolve()] if sys.prefix != sys.base_prefix else [])))
        # Beside the marketplace and not in it: a person who installs does not download it.
        sources.rename(source_output)
        staging.rename(output)
    return {'status': 'built', 'marketplace': str(output), 'plugin': str(output / 'plugins/agent-braid'),
            'version': VERSION, 'sourceCommit': candidate, 'platforms': selected, 'sourceDirty': dirty,
            'treeSha256': tree_digest(output), 'sourceArchive': str(source_output / SOURCE_ARCHIVE),
            'sourceArchiveSha256': file_hash(source_output / SOURCE_ARCHIVE),
            **({'companion': str(output / 'plugins' / NOTICES_NAME)} if include_notices else {}),
            'lightningPromotionWarnings': promotion_warnings}


def require_build_package():
    # A directory named `build` in the checkout is found too, but it has no origin.
    if getattr(importlib.util.find_spec('build'), 'origin', None) is None:
        raise SystemExit('The Python package build is missing; run: python3 -m pip install --require-hashes -r requirements-build.txt')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--platform', choices=('macos-arm64', 'linux-x86_64'), action='append')
    parser.add_argument('--allow-dirty', action='store_true', help='explicit engineering artifact; never a releasable source identity')
    parser.add_argument('--include-workflows', action='store_true',
                        help='explicit opt-in: add the Claude-only workflow directory; the artifact is engineering-only')
    parser.add_argument('--include-harness', action='store_true',
                        help='explicit opt-in: add the experimental harness skill, which no default build carries')
    parser.add_argument('--include-notices', nargs='?', const=True, default=False, choices=('inbox',),
                        help='explicit opt-in: add the experimental notices companion as a second plugin (Claude Code only); '
                             'with "inbox" it registers only the inbox events and no notice')
    args = parser.parse_args()
    print(json.dumps(assemble(args.output, args.cache, platforms=args.platform, allow_dirty=args.allow_dirty,
                              include_workflows=args.include_workflows,
                              include_harness=args.include_harness,
                              include_notices=args.include_notices), indent=2))


if __name__ == '__main__':
    require_build_package()
    main()
