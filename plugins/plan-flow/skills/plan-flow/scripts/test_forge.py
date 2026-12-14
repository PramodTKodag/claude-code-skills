"""Forge adapter checks: work item URL parsing and strict remote host detection."""

import unittest

from forge import GITHUB, ORIGIN, forge_named, forge_of_remote, forge_of_remotes, parse_work_item, remote_host


class WorkItemUrls(unittest.TestCase):
    def test_github_issue_and_origin_pull_request_are_recognised(self):
        github = parse_work_item("https://github.com/acme/api/issues/42")
        self.assertEqual((github.forge, github.number, github.repo), (GITHUB, "42", "acme/api"))
        origin = parse_work_item("https://cursor.com/codebase/acme/api/pull/7")
        self.assertEqual((origin.forge, origin.number, origin.repo), (ORIGIN, "7", "acme/api"))

    def test_other_shapes_are_rejected(self):
        for url in ("https://github.com/acme/api/pull/42", "https://github.com/acme/api/issues/0",
                    "https://cursor.com/codebase/acme/api/issues/7", "https://cursor.com/codebase/acme/api/pull/7/files",
                    "https://cursor.com/codebase/acme/api/pull/7#comment", "http://github.com/acme/api/issues/1",
                    "https://github.com/acme/ap i/issues/1", "https://github.com/acme/api;x/issues/1",
                    "https://github.com/acme/api/issues/1\n", "", None, 5):
            with self.subTest(url):
                self.assertIsNone(parse_work_item(url))


class RemoteDetection(unittest.TestCase):
    def test_hosts_map_to_forges(self):
        for url, expected in (("git@github.com:acme/api.git", GITHUB), ("https://github.com/acme/api.git", GITHUB),
                              ("ssh://git@github.com/acme/api.git", GITHUB), ("ssh://git@github.com:22/acme/api.git", GITHUB),
                              ("https://GitHub.com/acme/api.git", GITHUB), ("https://origin.cursor.com/acme/api.git", ORIGIN),
                              ("git@origin.cursor.com:acme/api.git", ORIGIN), ("https://git.example.com/api.git", None),
                              ("", None), (None, None)):
            with self.subTest(url):
                self.assertIs(forge_of_remote(url), expected)

    def test_parser_differentials_and_spoofs_are_unknown_never_a_guess(self):
        for url in ("https://github.com@evil.com/acme/api", "git@evil.com:github.com/acme/api", "https://evil.com\\@github.com/acme/api",
                    "https:///github.com/acme/api", "https://github.com./acme/api", "https://user:secret@github.com/acme/api",
                    "https://github.com%0a.evil.com/x", "https://github.com/acme/api\nx", "https://github.com\r@evil.com/x",
                    "http://github.com/acme/api", "file:///github.com/x", "git://github.com/acme/api", "https://github.com:443@evil.com/x",
                    "https://evil.com/github.com", "https://github.com.evil.com/x", "https://evilgithub.com/x"):
            with self.subTest(url):
                self.assertIsNone(forge_of_remote(url), remote_host(url))

    def test_remotes_naming_both_forges_are_ambiguous(self):
        self.assertEqual(forge_of_remotes(["git@github.com:a/b.git", "https://origin.cursor.com/a/b.git"]), (None, True))
        self.assertEqual(forge_of_remotes(["git@github.com:a/b.git", "https://git.example.com/b.git", None]), (GITHUB, False))
        self.assertEqual(forge_of_remotes([]), (None, False))

    def test_override_name_must_be_known(self):
        self.assertIs(forge_named("origin"), ORIGIN)
        with self.assertRaises(ValueError):
            forge_named("gitlab")


if __name__ == "__main__":
    unittest.main()
