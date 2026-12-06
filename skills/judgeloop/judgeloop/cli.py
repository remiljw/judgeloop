"""judgeloop command line."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from .agents import ADAPTERS
from .config import ConfigError, load, warnings
from .folder import is_git_repo, run_in_folder
from .loop import Report, run_loop
from .memory import ClaudeMem
from .review import ReviewError
from .review import review as judge_work


def runner_for(path: Path):
    """A git repository is worked on in place (branch + worktree); any other folder on a copy."""
    return run_loop if is_git_repo(path) else run_in_folder


def main(argv: list[str] | None = None, run=None, review=judge_work) -> int:
    args = _parser().parse_args(argv)
    if args.command == "agents":
        print("\n".join(sorted(ADAPTERS)))
        return 0
    if shutil.which("git") is None:
        return _fail("judgeloop needs git, and it is not on your PATH. "
                     "Install it from https://git-scm.com/downloads")
    repo = Path(args.repo).resolve()
    config_path = Path(args.config) if args.config else _default_config(repo)
    try:
        config = load(
            config_path, worker=getattr(args, "worker", None), judges=args.judge,
            max_rounds=args.rounds, quorum=args.quorum, block_on=args.block_on,
            criteria=args.criteria, project=args.project,
            memory=False if args.no_memory else None,
        )
    except (ConfigError, OSError) as error:
        return _fail(str(error))
    log = lambda message: print(f"judgeloop: {message}", file=sys.stderr, flush=True)
    if args.command == "review":
        return _review(args, config, repo, log, review)
    return _run(args, config, repo, log, run or runner_for(repo))


def _run(args, config, repo: Path, log, run) -> int:
    for warning in warnings(config):
        print(f"judgeloop: warning: {warning}", file=sys.stderr)
    report = run(config, args.task, repo, memory=_memory(config, repo, log), log=log)
    print(_summary(report))
    return 0 if report.status == "approved" else 1


def _fail(message: str) -> int:
    print(f"judgeloop: {message}", file=sys.stderr)
    return 2


def _review(args, config, repo: Path, log, review) -> int:
    try:
        report = review(config, args.task, repo, args.summary, review_id=args.review,
                        base=args.base, memory=_memory(config, repo, log), log=log)
    except ReviewError as error:
        return _fail(str(error))
    lines = [f"status: {report.status} (round {report.round} of {report.max_rounds})",
             f"review: {report.review_id}", f"files: {report.review_dir}",
             *_verdict_lines(report.verdicts), *(f"note: {note}" for note in report.notes)]
    if report.next_step:
        lines += ["", report.next_step]
    print("\n".join(lines))
    return 0 if report.status == "approved" else 1


def _memory(config, repo: Path, log) -> ClaudeMem | None:
    if not config.memory:
        return None
    return ClaudeMem(config.memory_url, config.project or repo.name, config.memory_wait, log)


def _default_config(repo: Path) -> Path | None:
    path = repo / "judgeloop.toml"
    return path if path.exists() else None


def _summary(report: Report) -> str:
    where = ([f"branch: {report.branch}", f"worktree: {report.worktree}"] if report.branch
             else [f"folder: {report.worktree}"])
    lines = [f"status: {report.status} after {report.rounds} round(s)", *where,
             f"report: {report.run_dir / 'report.json'}"]
    lines += _verdict_lines(report.verdicts)
    lines += [f"note: {note}" for note in report.notes]
    return "\n".join(lines)


def _verdict_lines(verdicts) -> list[str]:
    lines = []
    for verdict in verdicts:
        lines.append(f"[{verdict.judge}] {'approved' if verdict.approved else 'not approved'}: {verdict.summary}")
        lines += [f"  - {f.severity.name.lower()}: {f.issue}" for f in verdict.findings]
    return lines


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="judgeloop", description=(
        "One agent does a task; other agents judge the work; findings go back "
        "to the worker until the judges approve or the rounds run out."))
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--repo", default=".", help="folder or git repository to work in (default: .)")
    shared.add_argument("--config", help="TOML settings (default: <repo>/judgeloop.toml if present)")
    shared.add_argument("--judge", action="append", help="judge agent (repeat for more), agent or agent:model")
    shared.add_argument("--rounds", type=int, help="most review rounds (default 3)")
    shared.add_argument("--quorum", choices=["any", "all", "majority"], help="judges needed to approve")
    shared.add_argument("--block-on", choices=["minor", "major", "critical"],
                        help="lowest finding severity that blocks approval (default major)")
    shared.add_argument("--criteria", help="acceptance criteria given to worker and judges")
    shared.add_argument("--project", help="claude-mem project name (default: repo folder name)")
    shared.add_argument("--no-memory", action="store_true", help="do not use claude-mem")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("agents", help="list the supported agent CLIs")
    run = commands.add_parser("run", parents=[shared],
                              help="a worker agent does a task; the judges review it in a loop")
    run.add_argument("task", help="what the worker should do")
    run.add_argument("--worker", help="worker agent, as agent or agent:model")
    review = commands.add_parser("review", parents=[shared], help=(
        "judge work you (an agent) already did: one round per call; fix the findings "
        "and call again with --review"))
    review.add_argument("task", nargs="?", help="the task the work is for (first call only)")
    review.add_argument("--summary", required=True, help="what you did, or changed since the last round")
    review.add_argument("--review", help="the review id from the previous call")
    review.add_argument("--base", help="git commit before the work (default: HEAD at the first call)")
    return parser


if __name__ == "__main__":
    sys.exit(main())
