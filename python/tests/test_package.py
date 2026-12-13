"""Smoke tests for the tabletopsdk package itself."""

import pathlib
import unittest

import tabletopsdk

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


class PackageTest(unittest.TestCase):
    def test_version_matches_repository(self) -> None:
        expected = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(tabletopsdk.__version__, expected)


if __name__ == "__main__":
    unittest.main()
