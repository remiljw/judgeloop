"""judgeloop review: judge work an agent has already done, one round per call.

The agent you are working with is the worker. It does the work, calls `judgeloop review`,
gets the findings back, fixes them and calls again with `--review <id>`, until the judges
approve or the rounds run out. judgeloop starts no worker of its own here.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import prompts
from .agents import Role
from .config import Config
from .folder import file_hashes, is_git_repo
from .gitops import exclude, git
from .loop import Call, Memory, _Run, _stderr, judge_round, new_run_id, run_cli
from .verdict import Verdict, approved_by


class ReviewError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewReport:
    status: str  # approved | changes_requested | rejected
    round: int
    max_rounds: int
    review_id: str
    review_dir: Path
    verdicts: tuple[Verdict, ...]
    notes: tuple[str, ...]
    next_step: str  # what the agent should do next; empty once the review is finished


def review(config: Config, task: str | None, folder: Path, summary: str,
           review_id: str | None = None, base: str | None = None, call: Call = run_cli,
           memory: Memory | None = None, log: Callable[[str], None] = _stderr) -> ReviewReport:
    folder = folder.resolve()
    state, review_dir = _open(folder, task, review_id, base)
    n = state["round"] + 1
    round_dir = review_dir / f"round-{n}"
    round_dir.mkdir()
    (round_dir / "worker-summary.md").write_text(summary.rstrip("\n") + "\n")
    judged = file_hashes(folder)
    run = _Run(config, state["id"], state["task"], folder, review_dir, "", state["base"] or "",
               call, memory, log, sessions={(Role.JUDGE, k): v for k, v in state["sessions"].items()})
    (round_dir / "memory.md").write_text(run.recall())
    previous = review_dir / f"round-{n - 1}" / "verdicts.json" if n > 1 else None
    changed = _changed(state["files"], judged) if n > 1 else None
    verdicts = judge_round(run, round_dir, n, prompts.review(
        state["task"], config.criteria, round_dir, state["base"], changed, previous))
    status = ("approved" if approved_by(config.quorum, list(verdicts), config.block_on)
              else "rejected" if n >= config.max_rounds else "changes_requested")
    touched = _changed(judged, file_hashes(folder))
    state.update(round=n, status=status, files=judged,
                 sessions={label: s for (_, label), s in run.sessions.items() if s})
    (review_dir / "state.json").write_text(json.dumps(state, indent=2) + "\n")
    notes = (f"a judge changed {', '.join(touched)}; review mode does not undo that, "
             "so check those files",) if touched else ()
    return ReviewReport(status, n, config.max_rounds, state["id"], review_dir, verdicts, notes,
                        _next_step(status, verdicts, config, state["id"]))


def _open(folder: Path, task: str | None, review_id: str | None,
          base: str | None) -> tuple[dict, Path]:
    reviews = folder / ".judgeloop" / "reviews"
    if review_id:
        path = reviews / review_id / "state.json"
        if not path.is_file():
            raise ReviewError(f"no review {review_id} in {reviews}")
        state = json.loads(path.read_text())
        if state["status"] in ("approved", "rejected"):
            raise ReviewError(f"review {review_id} is finished: {state['status']}")
        return state, path.parent
    if not task:
        raise ReviewError("a new review needs the task")
    if is_git_repo(folder):
        exclude(folder, "/.judgeloop/")
        base = base or _head(folder)
    else:
        base = None
    state = {"id": new_run_id(), "task": task, "base": base, "round": 0, "status": "open",
             "sessions": {}, "files": {}}
    (reviews / state["id"]).mkdir(parents=True)
    return state, reviews / state["id"]


def _head(folder: Path) -> str | None:
    try:
        return git(folder, "rev-parse", "HEAD").strip()
    except subprocess.CalledProcessError:  # a repository with no commits yet
        return None


def _changed(old: dict, new: dict) -> list[str]:
    """Files whose content differs. Hidden folders (.pytest_cache, an agent app's own logs)
    hold tool state that changes on its own while agents run, so they are left out."""
    return sorted(path for path in old.keys() | new.keys()
                  if old.get(path) != new.get(path) and not _in_hidden_folder(path))


def _in_hidden_folder(path: str) -> bool:
    return any(part.startswith(".") for part in path.split("/")[:-1])


def _next_step(status: str, verdicts: tuple[Verdict, ...], config: Config, review_id: str) -> str:
    if status != "changes_requested":
        return ""
    return (prompts.findings(verdicts, config.block_on)
            + "\n\nFix every 'must fix' finding, or explain why it is wrong. Then run "
            f"judgeloop review again with --review {review_id} and a --summary of what you "
            "changed and how you checked it.")
