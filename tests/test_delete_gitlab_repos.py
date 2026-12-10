"""Unit tests for delete_gitlab_repos."""

from __future__ import annotations

import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import curses  # noqa: F401
except ImportError:
    sys.modules.setdefault("curses", types.SimpleNamespace())

import delete_gitlab_repos as dgr


class DeleteGitLabReposTests(unittest.TestCase):
    def test_is_scheduled_project_by_date(self) -> None:
        proj = dgr.Project(
            id=1,
            name="demo",
            path_with_namespace="group/demo",
            web_url="https://gitlab.example/group/demo",
            marked_for_deletion_on="2026-12-01",
        )
        self.assertTrue(dgr.is_scheduled_project(proj))

    def test_is_scheduled_project_by_path(self) -> None:
        proj = dgr.Project(
            id=2,
            name="demo",
            path_with_namespace="group/demo-scheduled-deletion",
            web_url="https://gitlab.example/group/demo",
        )
        self.assertTrue(dgr.is_scheduled_project(proj))

    def test_is_scheduled_project_false(self) -> None:
        proj = dgr.Project(
            id=3,
            name="active",
            path_with_namespace="group/active",
            web_url="https://gitlab.example/group/active",
        )
        self.assertFalse(dgr.is_scheduled_project(proj))

    def test_parse_args_group_dry_run_permanently_rm(self) -> None:
        with mock.patch.dict(os.environ, {"GITLAB_TOKEN": "glpat-test"}), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--group", "my-team", "--dry-run", "--permanently-rm"],
        ):
            args = dgr.parse_args()
        self.assertEqual(args.group, "my-team")
        self.assertFalse(args.mine)
        self.assertTrue(args.dry_run)
        self.assertTrue(args.permanently_rm)

    def test_parse_args_mine_search(self) -> None:
        with mock.patch.dict(os.environ, {"GITLAB_TOKEN": "glpat-test"}), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--mine", "--search", "legacy"],
        ):
            args = dgr.parse_args()
        self.assertTrue(args.mine)
        self.assertIsNone(args.group)
        self.assertEqual(args.search, "legacy")

    def test_parse_args_rejects_missing_token(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "GITLAB_TOKEN"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--mine"],
        ), mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as ctx:
                dgr.parse_args()
        self.assertEqual(ctx.exception.code, 2)

    def test_parse_args_rejects_group_and_mine_together(self) -> None:
        with mock.patch.dict(os.environ, {"GITLAB_TOKEN": "glpat-test"}), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--group", "team", "--mine"],
        ), mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as ctx:
                dgr.parse_args()
        self.assertEqual(ctx.exception.code, 2)

    def test_parse_args_json_implies_list(self) -> None:
        with mock.patch.dict(os.environ, {"GITLAB_TOKEN": "glpat-test"}), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--mine", "--json"],
        ):
            args = dgr.parse_args()
        self.assertTrue(args.json)
        self.assertTrue(args.list)

    def test_main_list_json_output_without_curses(self) -> None:
        sample = [
            dgr.Project(
                id=42,
                name="demo",
                path_with_namespace="team/demo",
                web_url="https://gitlab.example/team/demo",
            )
        ]
        with mock.patch.dict(os.environ, {"GITLAB_TOKEN": "glpat-test"}), mock.patch.object(
            sys,
            "argv",
            ["delete_gitlab_repos.py", "--mine", "--json"],
        ), mock.patch.object(dgr, "fetch_projects", return_value=sample), mock.patch(
            "sys.stdout", new_callable=lambda: __import__("io").StringIO()
        ) as out:
            rc = dgr.main()
        self.assertEqual(rc, 0)
        self.assertIn('"path_with_namespace": "team/demo"', out.getvalue())


if __name__ == "__main__":
    unittest.main()
