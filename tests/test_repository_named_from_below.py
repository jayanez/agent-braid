# SPDX-License-Identifier: AGPL-3.0-only
"""The commands of the ownership family take ``--repository`` as it was typed, and ``.`` is a default."""
import contextlib
import json
import unittest

from tests.test_ownership_receipt import GitFixture


class NamedFromBelowTests(unittest.TestCase):
    def test_a_directory_below_a_relative_name_and_a_link(self):
        fixture = GitFixture(self)
        link = fixture.dir / "link"
        link.symlink_to(fixture.repo / "src")
        declaration = str(fixture.declaration())
        for number, (cwd, name) in enumerate(((fixture.repo / "src", "."), (fixture.repo / "src", ".."), (fixture.repo, "src"),
                                              (fixture.dir, str(link)))):
            with self.subTest(cwd=cwd.name, name=name), contextlib.chdir(cwd):
                status, out, err = fixture.run("audit-isolation", "--repository", name)
                self.assertEqual((status, err), (0, ""), out)
                layout, = (row for row in json.loads(out)["observations"] if row["observation"] == "working-tree-layout")
                self.assertEqual(layout["outcome"], "observed")
                status, out, err = fixture.run("check-ownership", declaration, "--repository", name,
                                               "--output", str(fixture.out / f"{number}.json"))
                self.assertNotIn("ERR-UNOBSERVABLE-SOURCE", out + err)


if __name__ == "__main__":
    unittest.main()
