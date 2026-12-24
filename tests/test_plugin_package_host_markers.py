# SPDX-License-Identifier: AGPL-3.0-only
"""Package verification of a version an update replaced, and what a changed package reports."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from agent_braid.plugin_package import inventory, verify_package


class ReplacedVersionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / 'assets').mkdir()
        for index in range(7):
            (self.root / f'assets/data{index}').write_text('original')
        (self.root / 'package-inventory.json').write_text(json.dumps({
            'schema': 'agent-braid-plugin-package/v1', 'version': 'test', 'files': inventory(self.root)}))
        self.marker = self.root / '.orphaned_at'

    def test_the_marker_of_a_replaced_version_is_tolerated_up_to_its_size_limit(self):
        for content in (b'', b'1766500000000', b'x' * 4096):
            self.marker.write_bytes(content)
            self.assertEqual(verify_package(self.root)['status'], 'verified')

    def test_any_other_entry_with_the_marker_name_is_refused(self):
        cases = {'oversized': lambda: self.marker.write_bytes(b'x' * 4097),
                 'link': lambda: self.marker.symlink_to(self.root / 'assets/data0'),
                 'directory': self.marker.mkdir, 'fifo': lambda: os.mkfifo(self.marker)}
        for label, make in cases.items():
            with self.subTest(label):
                make()
                with self.assertRaisesRegex(ValueError, 'host marker'):
                    verify_package(self.root)
                self.marker.rmdir() if label == 'directory' else self.marker.unlink()
        (self.root / 'assets/.orphaned_at').write_text('1')
        with self.assertRaisesRegex(ValueError, r"inventory changed \(extra 'assets/.orphaned_at'\)"):
            verify_package(self.root)

    def test_a_build_inventory_lists_the_marker(self):
        self.marker.write_text('1')
        self.assertIn('.orphaned_at', inventory(self.root))
        self.assertNotIn('.orphaned_at', inventory(self.root, allow_host_markers=True))

    def test_a_changed_package_names_the_first_differing_paths(self):
        (self.root / 'assets/data0').write_text('changed')
        (self.root / 'assets/data1').unlink()
        (self.root / 'new\nline').write_text('x')
        with self.assertRaises(ValueError) as caught:
            verify_package(self.root)
        self.assertEqual(str(caught.exception), "Plugin package inventory changed (changed 'assets/data0', missing "
                         "'assets/data1', extra 'new\\nline'); reinstall using the native manager")
        for index in range(2, 7):
            (self.root / f'assets/data{index}').unlink()
        with self.assertRaisesRegex(ValueError, "missing 'assets/data4' and 3 more"):
            verify_package(self.root)


if __name__ == '__main__':
    unittest.main()
