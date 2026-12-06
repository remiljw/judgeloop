"""A folder that is not a git repository.

The loop runs on a temporary git copy of the folder. The folder only changes when the
judges approve, and the copy (with its .git) is always deleted at the end.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from .config import Config
from .gitops import git
from .loop import Call, Memory, Report, _stderr, run_cli, run_loop

SKIP = frozenset({".git", ".judgeloop"})


def is_git_repo(path: Path) -> bool:
    done = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
                          capture_output=True, text=True)
    return done.returncode == 0 and done.stdout.strip() == "true"


def run_in_folder(config: Config, task: str, folder: Path, call: Call = run_cli,
                  memory: Memory | None = None, log: Callable[[str], None] = _stderr) -> Report:
    folder = folder.resolve()
    base = file_hashes(folder)
    temp = Path(tempfile.mkdtemp(prefix="judgeloop-"))
    try:
        work = temp / folder.name
        shutil.copytree(folder, work, symlinks=True,
                        ignore=lambda d, names: SKIP & set(names) if Path(d) == folder else ())
        _init(work)
        report = run_loop(config, task, work, call, memory, log, runs=folder / ".judgeloop" / "runs")
        return _bring_back(report, folder, base)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def _init(work: Path) -> None:
    git(work, "init", "-q")
    for key, value in (("user.name", "judgeloop"), ("user.email", "judgeloop@localhost"),
                       ("commit.gpgsign", "false")):
        git(work, "config", key, value)
    git(work, "add", "-A")
    git(work, "commit", "-q", "--allow-empty", "--no-verify", "-m", "judgeloop: folder as found")


def file_hashes(root: Path) -> dict[str, str | None]:
    """Every file under root, by relative path, with a hash of its content."""
    found = {}
    for dirpath, dirs, names in os.walk(root):
        if Path(dirpath) == root:
            dirs[:] = [d for d in dirs if d not in SKIP]
            names = [n for n in names if n not in SKIP]
        for name in names:
            path = Path(dirpath, name)
            found[path.relative_to(root).as_posix()] = _digest(path)
    return found


def _digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _bring_back(report: Report, folder: Path, base: dict[str, str | None]) -> Report:
    after = file_hashes(report.worktree)
    changed = sorted(rel for rel, digest in after.items() if base.get(rel) != digest)
    deleted = sorted(rel for rel in base if rel not in after)
    result = report.run_dir / "result"
    for rel in changed:
        (result / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(report.worktree / rel, result / rel)
    notes = (_apply(report.worktree, folder, base, changed + deleted, result)
             if report.status == "approved" else _untouched(folder, result, deleted))
    report = dataclasses.replace(report, branch="", worktree=folder, notes=report.notes + notes)
    saved_path = report.run_dir / "report.json"
    saved = json.loads(saved_path.read_text())
    saved.update(branch="", worktree=str(folder), notes=list(report.notes))
    saved_path.write_text(json.dumps(saved, indent=2) + "\n")
    return report


def _apply(work: Path, folder: Path, base: dict[str, str | None], paths: list[str],
           result: Path) -> tuple[str, ...]:
    """Copy the approved work into the folder, except files someone changed meanwhile."""
    applied, kept = 0, []
    for rel in paths:
        target = folder / rel
        if _digest(target) != base.get(rel):
            kept.append(rel)
            continue
        if (work / rel).is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(work / rel, target)
        else:
            target.unlink()
        applied += 1
    return (f"{applied} file(s) changed in {folder}",
            *(f"{rel} changed during the run, so it was kept as is; the worker's result is in {result}"
              for rel in kept))


def _untouched(folder: Path, result: Path, deleted: list[str]) -> tuple[str, ...]:
    gone = f"; it would also delete {', '.join(deleted)}" if deleted else ""
    return (f"not approved, so {folder} is unchanged; the changed files are in {result}{gone}",)
