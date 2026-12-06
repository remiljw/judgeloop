"""The git steps the loop needs: an isolated worktree, a commit per round, diffs, reverts."""

from __future__ import annotations

import subprocess
from pathlib import Path


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def exclude(repo: Path, pattern: str) -> None:
    """Keep run files out of `git status` without touching the repo's .gitignore."""
    path = Path(git(repo, "rev-parse", "--git-path", "info/exclude").strip())
    path = path if path.is_absolute() else repo / path
    lines = path.read_text().splitlines() if path.exists() else []
    if pattern not in lines:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([*lines, pattern]) + "\n")


def add_worktree(repo: Path, path: Path, branch: str) -> str:
    """Branch from HEAD into a new worktree; return the base commit."""
    base = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "worktree", "add", "-q", "-b", branch, str(path), base)
    return base


def commit_all(worktree: Path, message: str) -> str:
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "--allow-empty", "--no-verify", "-m", message)
    return git(worktree, "rev-parse", "HEAD").strip()


def diff(worktree: Path, old: str, new: str) -> str:
    return git(worktree, "diff", old, new)


def revert_if_dirty(worktree: Path, commit: str) -> bool:
    """Undo uncommitted changes; return True if there were any."""
    if not git(worktree, "status", "--porcelain").strip():
        return False
    git(worktree, "reset", "-q", "--hard", commit)
    git(worktree, "clean", "-qfd")
    return True
