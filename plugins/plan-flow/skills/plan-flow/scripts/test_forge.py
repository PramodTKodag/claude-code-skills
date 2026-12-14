"""Forge adapter checks: work item URL parsing and remote host detection."""

import unittest

from forge import GITHUB, ORIGIN, forge_named, forge_of_remote, parse_work_item


class WorkItemUrls(unittest.TestCase):
    def test_github_issue_and_origin_pull_request_are_recognised(self):
        self.assertEqual(parse_work_item("https://github.com/acme/api/issues/42"), (GITHUB, "42"))
        self.assertEqual(parse_work_item("https://cursor.com/codebase/acme/api/pull/7"), (ORIGIN, "7"))

    def test_other_shapes_are_rejected(self):
        for url in ("https://github.com/acme/api/pull/42", "https://github.com/acme/api/issues/0",
                    "https://cursor.com/codebase/acme/api/issues/7", "https://cursor.com/codebase/acme/api/pull/7/files",
                    "http://github.com/acme/api/issues/1", "", None, 5):
            with self.subTest(url):
                self.assertIsNone(parse_work_item(url))


class RemoteDetection(unittest.TestCase):
    def test_hosts_map_to_forges(self):
        for url, expected in (("git@github.com:acme/api.git", GITHUB), ("https://github.com/acme/api.git", GITHUB),
                              ("ssh://git@github.com/acme/api.git", GITHUB), ("https://origin.cursor.com/acme/api.git", ORIGIN),
                              ("https://git.example.com/api.git", None), ("", None), (None, None)):
            with self.subTest(url):
                self.assertIs(forge_of_remote(url), expected)

    def test_override_name_must_be_known(self):
        self.assertIs(forge_named("origin"), ORIGIN)
        with self.assertRaises(ValueError):
            forge_named("gitlab")


if __name__ == "__main__":
    unittest.main()
