# del-gitlab-repos

Interactive GitLab project selector and deleter with a curses-based terminal UI.

## Features

- List GitLab projects from a group or your owned projects
- Server-side search support
- Interactive multi-select with curses UI
- Dry-run mode to preview deletions
- Immediate permanent removal of projects already scheduled for deletion

## Usage

```bash
# Set your GitLab token
export GITLAB_TOKEN=glpat-xxxxx

# List projects from a group
./delete_gitlab_repos.py --group my-team/platform

# List your owned projects and search
./delete_gitlab_repos.py --mine --search "old-project"

# List matching projects non-interactively (works on Windows / CI without curses)
./delete_gitlab_repos.py --mine --list
./delete_gitlab_repos.py --mine --json

# Dry run (no actual deletion)
./delete_gitlab_repos.py --group my-team --dry-run

# Permanently remove projects scheduled for deletion
./delete_gitlab_repos.py --group my-team --permanently-rm

# Target a self-hosted GitLab instance (or pass --token directly)
export GITLAB_URL=https://gitlab.example.com
./delete_gitlab_repos.py --mine --list
# Or via CLI flags:
./delete_gitlab_repos.py --gitlab-url https://gitlab.example.com --token glpat-xxxxx --mine --list
```

### Controls

| Key | Action |
|-----|--------|
| `↑`/`k` | Move cursor up |
| `↓`/`j` | Move cursor down |
| `Space` | Toggle selection |
| `a` | Toggle all |
| `Enter` | Confirm selections |
| `q`/`Esc` | Quit |

## Requirements

- Python 3.10+
- A GitLab personal access token with `api` scope

## License

MIT
