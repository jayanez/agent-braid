# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only verification of complete native plugin package inventories."""
from __future__ import annotations
import hashlib
import json
import re
import stat
from pathlib import Path, PurePosixPath


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


# Native hosts (e.g. Claude Code) record live processes as `.in_use/<pid>` files in
# the installed plugin root. They are host-owned and outside the package bytes.
HOST_MARKER_DIRECTORY = '.in_use'
# Claude Code also leaves this file in the root of a version that an update replaced.
HOST_MARKER_FILE = '.orphaned_at'
HOST_MARKER_MAX_BYTES = 4096
HOST_MARKER_NAME = re.compile(r'[0-9]{1,10}')


def _skip_host_marker(path, parts):
    """Return True for a host-owned marker entry, False for package bytes; refuse anything else."""
    if parts[0] != HOST_MARKER_DIRECTORY and parts != (HOST_MARKER_FILE,):
        return False
    try:
        info = path.lstat()
    except FileNotFoundError:
        return True  # the host removed it while the package was being walked
    small_file = stat.S_ISREG(info.st_mode) and info.st_size <= HOST_MARKER_MAX_BYTES
    if parts == (HOST_MARKER_FILE,):
        if small_file:
            return True
        raise ValueError('Unsupported host marker file .orphaned_at')
    if len(parts) == 1 and stat.S_ISDIR(info.st_mode):
        return True
    if len(parts) == 2 and HOST_MARKER_NAME.fullmatch(parts[1]) and small_file:
        return True
    raise ValueError('Unsupported entry in host marker directory')


def inventory(root, *, allow_host_markers=False):
    root = Path(root).resolve(strict=True)
    result = {}
    for index, path in enumerate(root.rglob('*')):
        if index >= 20000:
            raise ValueError('Package traversal exceeds its entry limit')
        relative = path.relative_to(root)
        name = relative.as_posix()
        if allow_host_markers and _skip_host_marker(path, relative.parts):
            continue
        if name == 'package-inventory.json' or (path.is_dir() and not path.is_symlink()):
            continue
        if path.is_symlink():
            path.resolve(strict=True).relative_to(root)
            result[name] = {'link': path.readlink().as_posix()}
        elif path.is_file():
            result[name] = {'sha256': file_hash(path), 'sizeBytes': path.stat().st_size,
                            'executable': bool(path.stat().st_mode & 0o111)}
        else:
            raise ValueError('Unsupported file in plugin package')
    return result


def _differences(expected, found, limit=5):
    """The first differing package paths by kind, as printable ASCII."""
    kinds = [(name, 'missing' if name not in found else 'extra' if name not in expected else 'changed')
             for name in sorted(expected.keys() | found.keys()) if expected.get(name) != found.get(name)]
    shown = ', '.join(f'{kind} {ascii(name[:200])}' for name, kind in kinds[:limit])
    return shown + (f' and {len(kinds) - limit} more' if len(kinds) > limit else '')


def verify_package(root):
    root = Path(root).resolve(strict=True)
    path = root / 'package-inventory.json'
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError('Invalid package inventory')
    with path.open('rb') as stream:
        payload = stream.read(8 * 1024 * 1024 + 1)
    if len(payload) > 8 * 1024 * 1024:
        raise ValueError('Invalid package inventory size')
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError('Unknown package inventory')
    if not isinstance(value.get('version'), str) or not value['version'] or len(value['version']) > 128:
        raise ValueError('Invalid package inventory version')
    if value.get('schema') != 'agent-braid-plugin-package/v1' or not isinstance(value.get('files'), dict):
        raise ValueError('Unknown package inventory')
    if len(value['files']) > 20000:
        raise ValueError('Package inventory exceeds its file limit')
    for name in value['files']:
        parts = PurePosixPath(name)
        if parts.is_absolute() or '..' in parts.parts or str(parts) != name:
            raise ValueError('Unsafe package inventory path')
    found = inventory(root, allow_host_markers=True)
    if found != value['files']:
        raise ValueError(f"Plugin package inventory changed ({_differences(value['files'], found)}); "
                         'reinstall using the native manager')
    return {'status': 'verified', 'files': len(value['files']), 'version': value['version'],
            'limits': ['Byte inventory is not publisher authentication, native host acceptance or provider approval']}


def check_lightning_promotions(source_root, *, release):
    """SPEC-073 REQ-004 (OD-2): mapped skills must equal the committed export's active candidates.

    Reads ``integrations/lightning-promotion/registry-export.json`` when it exists. A release
    build refuses on any mismatch; a local developer build returns the mismatch lines as
    warnings. No export means no promotion and nothing to check.
    """
    from .lightning_promote import EXPORT_PATH, PromoteError, load_export, mismatches
    path = Path(source_root) / EXPORT_PATH
    if not path.exists():
        return []
    try:
        lines = mismatches(source_root, load_export(path.read_bytes()))
    except PromoteError as exc:
        lines = [f'lightning-promotion-mismatch: export invalid ({exc.reason})']
    if lines and release:
        raise ValueError('; '.join(lines))
    return lines
