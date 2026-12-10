#!/usr/bin/env python3
"""Interactive GitLab project selector and deleter."""

from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any


HELP = "Up/Down move  Space toggle  Enter confirm  a toggle all  q quit"


@dataclass
class Project:
    id: int
    name: str
    path_with_namespace: str
    web_url: str
    marked_for_deletion_on: str | None = None


@dataclass
class AppState:
    items: list[Project]
    selected: set[int]
    cursor: int = 0
    offset: int = 0
    cancelled: bool = False


class GitLabApiError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def is_scheduled_project(project: Project) -> bool:
    if project.marked_for_deletion_on:
        return True
    path = project.path_with_namespace.lower()
    return "scheduled" in path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Select and delete GitLab repositories with a curses UI."
    )
    parser.add_argument(
        "--gitlab-url",
        default=os.environ.get("GITLAB_URL", "https://gitlab.com"),
        help="GitLab base URL. Defaults to GITLAB_URL or https://gitlab.com",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("GITLAB_TOKEN"),
        help="GitLab personal access token. Defaults to GITLAB_TOKEN",
    )
    parser.add_argument(
        "--group",
        help="Group path to list projects from, such as my-team/platform",
    )
    parser.add_argument(
        "--mine",
        action="store_true",
        help="List only projects you own instead of using --group",
    )
    parser.add_argument(
        "--search",
        help="Optional server-side search term",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without sending DELETE requests",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List matching projects without launching the interactive curses UI",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output listed projects as JSON (implies --list)",
    )
    parser.add_argument(
        "--permanetly-rm",
        "--permanently-rm",
        dest="permanently_rm",
        action="store_true",
        help="Immediately and permanently remove projects already scheduled for deletion.",
    )
    args = parser.parse_args()
    if args.json:
        args.list = True

    if not args.token:
        parser.error("missing GitLab token: pass --token or set GITLAB_TOKEN")
    if not args.group and not args.mine:
        parser.error("choose one source: --group or --mine")
    if args.group and args.mine:
        parser.error("use either --group or --mine, not both")
    return args


def api_request(
    base_url: str,
    token: str,
    path: str,
    method: str = "GET",
) -> tuple[Any, Any]:
    url = urllib.parse.urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    request = urllib.request.Request(
        url,
        method=method,
        headers={
            "PRIVATE-TOKEN": token,
            "Accept": "application/json",
        },
    )
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, context=context) as response:
            payload = response.read().decode("utf-8")
            if not payload:
                return None, response.headers
            return json.loads(payload), response.headers
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise GitLabApiError(
            f"GitLab API request failed: {exc.code} {exc.reason}\n{body}"
        ) from exc
    except urllib.error.URLError as exc:
        raise GitLabApiError(f"Failed to reach GitLab: {exc.reason}") from exc


def fetch_projects(
    base_url: str,
    token: str,
    group: str | None,
    mine: bool,
    search: str | None,
) -> list[Project]:
    page = 1
    items: list[Project] = []

    while True:
        if mine:
            query = {
                "owned": "true",
                "simple": "true",
                "per_page": "100",
                "page": str(page),
            }
            if search:
                query["search"] = search
            path = "/api/v4/projects?" + urllib.parse.urlencode(query)
        else:
            encoded_group = urllib.parse.quote(group or "", safe="")
            query = {
                "include_subgroups": "true",
                "per_page": "100",
                "page": str(page),
            }
            if search:
                query["search"] = search
            path = (
                f"/api/v4/groups/{encoded_group}/projects?"
                + urllib.parse.urlencode(query)
            )

        data, headers = api_request(base_url, token, path)
        for row in data or []:
            items.append(
                Project(
                    id=row["id"],
                    name=row["name"],
                    path_with_namespace=row["path_with_namespace"],
                    web_url=row["web_url"],
                    marked_for_deletion_on=row.get("marked_for_deletion_on"),
                )
            )

        next_page = headers.get("X-Next-Page", "")
        if not next_page:
            break
        page = int(next_page)

    items.sort(key=lambda project: project.path_with_namespace.lower())
    return items


def toggle_all(state: AppState) -> None:
    if len(state.selected) == len(state.items):
        state.selected.clear()
    else:
        state.selected = set(range(len(state.items)))


def clamp_view(state: AppState, visible_rows: int) -> None:
    visible_rows = max(1, visible_rows)
    if state.cursor < state.offset:
        state.offset = state.cursor
    elif state.cursor >= state.offset + visible_rows:
        state.offset = state.cursor - visible_rows + 1


def draw(stdscr: curses.window, state: AppState, title: str) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    summary = f"{len(state.selected)}/{len(state.items)} selected"
    stdscr.addnstr(0, 0, title, width - 1, curses.A_BOLD)
    stdscr.addnstr(1, 0, summary, width - 1)

    list_top = 3
    list_height = max(1, height - list_top - 2)
    clamp_view(state, list_height)

    for row in range(list_height):
        idx = state.offset + row
        if idx >= len(state.items):
            break
        project = state.items[idx]
        prefix = "[x]" if idx in state.selected else "[ ]"
        line = f"{prefix} {project.path_with_namespace}"
        attr = curses.A_REVERSE if idx == state.cursor else curses.A_NORMAL
        stdscr.addnstr(list_top + row, 0, line, width - 1, attr)

    stdscr.addnstr(height - 1, 0, HELP, width - 1, curses.A_DIM)
    stdscr.refresh()


def run_ui(stdscr: curses.window, items: list[Project], title: str) -> AppState:
    curses.curs_set(0)
    stdscr.keypad(True)
    state = AppState(items=items, selected=set())

    while True:
        draw(stdscr, state, title)
        key = stdscr.getch()

        if key in (curses.KEY_UP, ord("k")) and state.cursor > 0:
            state.cursor -= 1
        elif key in (curses.KEY_DOWN, ord("j")) and state.cursor < len(state.items) - 1:
            state.cursor += 1
        elif key == ord(" "):
            if state.cursor in state.selected:
                state.selected.remove(state.cursor)
            else:
                state.selected.add(state.cursor)
        elif key in (ord("a"), ord("A")):
            toggle_all(state)
        elif key in (10, 13, curses.KEY_ENTER):
            return state
        elif key in (ord("q"), ord("Q"), 27):
            state.cancelled = True
            return state


def delete_project(
    base_url: str,
    token: str,
    project: Project,
    permanently_rm: bool,
) -> None:
    path = f"/api/v4/projects/{project.id}"
    if permanently_rm:
        query = urllib.parse.urlencode(
            {
                "permanently_remove": "true",
                "full_path": project.path_with_namespace,
            }
        )
        path = f"{path}?{query}"
    api_request(base_url, token, path, method="DELETE")


def warn_text(text: str) -> str:
    if sys.stdout.isatty():
        return f"\033[31;1m{text}\033[0m"
    return text


def prompt_until_match(expected: str, prompt: str) -> None:
    while True:
        try:
            typed = input(prompt).strip()
        except KeyboardInterrupt:
            print("\nCancelled.", file=sys.stderr)
            raise SystemExit(130)
        if typed == expected:
            return
        print(f"Confirmation did not match. Please type '{expected}' exactly.", file=sys.stderr)


def main() -> int:
    args = parse_args()
    source = f"group {args.group}" if args.group else "owned projects"
    try:
        projects = fetch_projects(
            args.gitlab_url,
            args.token,
            args.group,
            args.mine,
            args.search,
        )
    except GitLabApiError as exc:
        print(exc.message, file=sys.stderr)
        return 1

    if not projects:
        if args.json:
            print("[]")
            return 0
        print(f"No projects found for {source}.", file=sys.stderr)
        return 1

    if args.list:
        if args.json:
            print(json.dumps([asdict(p) for p in projects], ensure_ascii=False, indent=2))
        else:
            for project in projects:
                suffix = (
                    f" (scheduled: {project.marked_for_deletion_on})"
                    if project.marked_for_deletion_on
                    else ""
                )
                print(f"{project.id}\t{project.path_with_namespace}{suffix}")
        return 0

    try:
        import curses as _curses
    except ImportError:
        print(
            "Interactive curses UI is unavailable on this platform; pass --list or --json.",
            file=sys.stderr,
        )
        return 1

    globals()["curses"] = _curses
    title = f"Select GitLab repos from {source}"
    state = _curses.wrapper(run_ui, projects, title)

    if state.cancelled:
        print("Cancelled.", file=sys.stderr)
        return 130

    selected = [projects[idx] for idx in sorted(state.selected)]
    if not selected:
        print("No repositories selected.", file=sys.stderr)
        return 0

    if args.permanently_rm:
        not_scheduled = [
            project for project in selected if not is_scheduled_project(project)
        ]
        if not_scheduled:
            print(
                "Permanent removal requires projects that are already scheduled for deletion.",
                file=sys.stderr,
            )
            for project in not_scheduled:
                print(f" - {project.path_with_namespace}", file=sys.stderr)
            return 1

    print("")
    if args.permanently_rm:
        print(
            warn_text(
                "WARNING: You are about to permanently and immediately delete GitLab repositories."
            )
        )
        print(f"Selected {len(selected)} scheduled repositories from {source}:")
    else:
        print(warn_text("WARNING: You are about to delete GitLab repositories."))
        print(f"Selected {len(selected)} repositories from {source}:")
    for project in selected:
        suffix = ""
        if project.marked_for_deletion_on:
            suffix = f" (scheduled for deletion on {project.marked_for_deletion_on})"
        elif is_scheduled_project(project):
            suffix = " (scheduled for deletion)"
        print(f" - {project.path_with_namespace}{suffix}")

    if args.dry_run:
        print("\nDry run only. Nothing was deleted.")
        return 0

    expected = "delete"
    if args.permanently_rm:
        prompt = f"\nType '{expected}' to continue with permanent deletion: "
    else:
        prompt = f"\nType '{expected}' to schedule deletion for these repositories: "
    prompt_until_match(expected, prompt)

    if args.permanently_rm:
        expected_final = "permanently remove"
        prompt_until_match(
            expected_final,
            f"Type '{expected_final}' to bypass the retention period immediately: ",
        )

    deleted: list[Project] = []
    failed: list[tuple[Project, str]] = []

    print("")
    for project in selected:
        if args.permanently_rm:
            print(f"Permanently removing {project.path_with_namespace} ...")
        else:
            print(f"Deleting {project.path_with_namespace} ...")
        try:
            delete_project(
                args.gitlab_url,
                args.token,
                project,
                args.permanently_rm,
            )
            deleted.append(project)
        except GitLabApiError as exc:
            failed.append((project, exc.message))

    print("")
    print(f"Delete summary: {len(deleted)} succeeded, {len(failed)} failed.")

    if deleted:
        print("Deleted repositories:")
        for project in deleted:
            print(f" - {project.path_with_namespace}")

    if failed:
        print("\nFailed repositories:")
        for project, error in failed:
            first_line = error.splitlines()[0]
            print(f" - {project.path_with_namespace}: {first_line}")
        return 1

    if args.permanently_rm:
        print("\nPermanent deletion requests sent successfully.")
    else:
        print("\nDeletion requests sent successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
