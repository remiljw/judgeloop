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


def runner_for(path: Path):
    """A git repository is worked on in place (branch + worktree); any other folder on a copy."""
    return run_loop if is_git_repo(path) else run_in_folder


def main(argv: list[str] | None = None, run=None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "agents":
        print("\n".join(sorted(ADAPTERS)))
        return 0
    if shutil.which("git") is None:
        print("judgeloop: judgeloop needs git, and it is not on your PATH. "
              "Install it from https://git-scm.com/downloads", file=sys.stderr)
        return 2
    repo = Path(args.repo).resolve()
    config_path = Path(args.config) if args.config else _default_config(repo)
    try:
        config = load(
            config_path, worker=args.worker, judges=args.judge, max_rounds=args.rounds,
            quorum=args.quorum, block_on=args.block_on, criteria=args.criteria,
            project=args.project, memory=False if args.no_memory else None,
        )
    except (ConfigError, OSError) as error:
        print(f"judgeloop: {error}", file=sys.stderr)
        return 2
    for warning in warnings(config):
        print(f"judgeloop: warning: {warning}", file=sys.stderr)
    log = lambda message: print(f"judgeloop: {message}", file=sys.stderr, flush=True)
    report = (run or runner_for(repo))(config, args.task, repo, memory=_memory(config, repo, log), log=log)
    print(_summary(report))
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
    for verdict in report.verdicts:
        lines.append(f"[{verdict.judge}] {'approved' if verdict.approved else 'not approved'}: {verdict.summary}")
        lines += [f"  - {f.severity.name.lower()}: {f.issue}" for f in verdict.findings]
    lines += [f"note: {note}" for note in report.notes]
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="judgeloop", description=(
        "One agent does a task; other agents judge the work; findings go back "
        "to the worker until the judges approve or the rounds run out."))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("agents", help="list the supported agent CLIs")
    run = commands.add_parser("run", help="run the loop on a task")
    run.add_argument("task", help="what the worker should do")
    run.add_argument("--repo", default=".", help="folder or git repository to work in (default: .)")
    run.add_argument("--config", help="TOML settings (default: <repo>/judgeloop.toml if present)")
    run.add_argument("--worker", help="worker agent, as agent or agent:model")
    run.add_argument("--judge", action="append", help="judge agent (repeat for more), agent or agent:model")
    run.add_argument("--rounds", type=int, help="most review rounds (default 3)")
    run.add_argument("--quorum", choices=["any", "all", "majority"], help="judges needed to approve")
    run.add_argument("--block-on", choices=["minor", "major", "critical"],
                     help="lowest finding severity that blocks approval (default major)")
    run.add_argument("--criteria", help="acceptance criteria given to worker and judges")
    run.add_argument("--project", help="claude-mem project name (default: repo folder name)")
    run.add_argument("--no-memory", action="store_true", help="do not use claude-mem")
    return parser


if __name__ == "__main__":
    sys.exit(main())
