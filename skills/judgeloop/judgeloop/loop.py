"""The review loop: the worker works, the judges review, findings go back, until approval."""

from __future__ import annotations

import json
import queue
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from . import prompts
from .agents import ADAPTERS, Role, Turn
from .config import AgentSpec, Config
from .gitops import add_worktree, commit_all, diff, exclude, revert_if_dirty
from .verdict import Finding, Severity, Verdict, approved_by, parse_verdict

# (argv, cwd, timeout, on_line, on_idle) -> output lines; see run_cli
Call = Callable[[list[str], Path, int, Callable[[str], None], Callable[[float], None]], list[str]]


class Memory(Protocol):
    def wait_idle(self) -> None: ...
    def recall(self) -> str: ...
    def save(self, title: str, text: str) -> None: ...
    def absorb(self, marker: str) -> None: ...


@dataclass(frozen=True)
class Report:
    status: str  # approved | rejected | worker_failed
    rounds: int
    branch: str
    worktree: Path
    run_dir: Path
    verdicts: tuple[Verdict, ...]
    notes: tuple[str, ...] = field(default=())


def _ignore(_: object) -> None:
    pass


def _pump(stream, lines: queue.Queue) -> None:
    for line in stream:
        lines.put(line.rstrip("\n"))
    lines.put(None)


def run_cli(argv: list[str], cwd: Path, timeout: int,
            on_line: Callable[[str], None] = _ignore,
            on_idle: Callable[[float], None] = _ignore,
            idle_every: float = 60.0) -> list[str]:
    """Run an agent CLI; its output lines, handed to on_line as they arrive.

    on_idle gets the seconds elapsed each time the CLI has been quiet for idle_every
    seconds. A timeout keeps the lines printed so far and adds a line saying so, which
    on_line gets too, as it does the line saying the CLI is not installed.
    """
    try:
        proc = subprocess.Popen(
            argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, errors="replace",
        )
    except FileNotFoundError:
        return _said(f"judgeloop: {argv[0]} is not installed", [], on_line)
    pending: queue.Queue = queue.Queue()
    threading.Thread(target=_pump, args=(proc.stdout, pending), daemon=True).start()
    lines: list[str] = []
    start = last = time.monotonic()
    while (left := start + timeout - time.monotonic()) > 0:
        try:
            line = pending.get(timeout=min(idle_every, left))
        except queue.Empty:
            now = time.monotonic()
            if now - last >= idle_every:
                on_idle(now - start)
                last = now
            continue
        if line is None:
            proc.wait()
            return lines
        lines.append(line)
        on_line(line)
        last = time.monotonic()
    proc.kill()
    proc.wait()
    return _said(f"judgeloop: {argv[0]} timed out after {timeout}s", lines, on_line)


def _said(message: str, lines: list[str], on_line: Callable[[str], None]) -> list[str]:
    on_line(message)
    return lines + [message]


def _stderr(message: str) -> None:
    print(f"judgeloop: {message}", file=sys.stderr, flush=True)


@dataclass
class _Run:
    config: Config
    run_id: str
    task: str
    worktree: Path
    run_dir: Path
    branch: str
    base: str
    call: Call
    memory: Memory | None
    log: Callable[[str], None]
    sessions: dict[tuple[Role, str], str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def turn(self, spec: AgentSpec, role: Role, prompt: str, trace: Path, session: str | None) -> Turn:
        adapter = ADAPTERS[spec.name]
        argv = adapter.command(prompt, role, session, spec.model, spec.args, spec.effort)
        last: list[str | None] = [None]

        with trace.open("w") as out:
            def on_line(line: str) -> None:
                out.write(line + "\n")
                out.flush()
                activity = adapter.activity(line)
                if activity and activity != last[0]:
                    self.log(f"{spec.label}: {activity}")
                last[0] = activity or last[0]

            def on_idle(seconds: float) -> None:
                self.log(f"{spec.label}: still working ({int(seconds) // 60}m {int(seconds) % 60}s)")

            lines = self.call(argv, self.worktree, self.config.timeout, on_line, on_idle)
        return adapter.parse(lines)

    def judge(self, spec: AgentSpec, round_dir: Path, prompt: str) -> tuple[Verdict, str | None]:
        """One judge's verdict for this round, asking once more if none came back."""
        slug = spec.label.replace("/", "-")
        session = self.sessions.get((Role.JUDGE, spec.label))
        turn = self.turn(spec, Role.JUDGE, prompt, round_dir / f"judge-{slug}.jsonl", session)
        verdict = parse_verdict(spec.label, turn.text)
        session = turn.session or session
        if verdict is None:
            retry = self.turn(spec, Role.JUDGE, prompts.verdict_retry(),
                              round_dir / f"judge-{slug}-retry.jsonl", session)
            verdict = parse_verdict(spec.label, retry.text)
            session = retry.session or session
        if verdict is None:
            verdict = Verdict(spec.label, False, "no verdict", (
                Finding(Severity.MAJOR, f"{spec.label} returned no parseable verdict"),))
        return verdict, session

    def recall(self) -> str:
        if self.memory is None:
            return ""
        self.memory.wait_idle()
        self.memory.absorb(self.run_id)
        return self.memory.recall()

    def remember(self, verdict: Verdict, round_number: int) -> None:
        if self.memory is None:
            return
        outcome = "approved" if verdict.passes(self.config.block_on) else "not approved"
        findings = "\n".join(
            f"- {f.severity.name.lower()}: {f.issue}" + (f" ({f.file})" if f.file else "")
            for f in verdict.findings
        )
        self.memory.save(
            f"judgeloop: {verdict.judge} review, round {round_number}, {outcome}",
            f"Task: {self.task}\nBranch: {self.branch}\nVerdict: {verdict.summary}\n{findings}".strip(),
        )


def new_run_id() -> str:
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"


def run_loop(config: Config, task: str, repo: Path, call: Call = run_cli,
             memory: Memory | None = None, log: Callable[[str], None] = _stderr,
             runs: Path | None = None) -> Report:
    """Run the loop in `repo`; run files go under `runs` (default: <repo>/.judgeloop/runs)."""
    repo = repo.resolve()
    run_id = new_run_id()
    exclude(repo, "/.judgeloop/")
    run_dir = (runs or repo / ".judgeloop" / "runs") / run_id
    run_dir.mkdir(parents=True)
    worktree = repo / ".judgeloop" / "worktrees" / run_id
    branch = f"judgeloop/{run_id}"
    base = add_worktree(repo, worktree, branch)
    (run_dir / "task.md").write_text(task + "\n")
    run = _Run(config, run_id, task, worktree, run_dir, branch, base, call, memory, log)
    log(f"run {run_id}: worktree {worktree}")
    return _finish(run, *_rounds(run))


def _rounds(run: _Run) -> tuple[str, int, tuple[Verdict, ...]]:
    config, head, verdicts = run.config, run.base, ()
    for n in range(1, config.max_rounds + 1):
        round_dir = run.run_dir / f"round-{n}"
        round_dir.mkdir()
        prompt = (prompts.worker_first(run.task, config.criteria) if n == 1
                  else prompts.worker_fix(verdicts, config.block_on))
        run.log(f"round {n}: {config.worker.label} is working")
        key = (Role.WORKER, config.worker.label)
        turn = run.turn(config.worker, Role.WORKER, prompt, round_dir / "worker.jsonl",
                        run.sessions.get(key))
        run.sessions[key] = turn.session or run.sessions.get(key)
        (round_dir / "worker-summary.md").write_text(turn.text + "\n")
        if not turn.ok:
            run.log(f"round {n}: the worker failed; see {round_dir / 'worker.jsonl'}")
            return "worker_failed", n, verdicts
        previous_head, head = head, commit_all(run.worktree, f"judgeloop round {n}")
        (round_dir / "diff.patch").write_text(diff(run.worktree, run.base, head))
        (round_dir / "changes.patch").write_text(diff(run.worktree, previous_head, head))
        (round_dir / "memory.md").write_text(run.recall())
        verdicts = _judge_all(run, round_dir, n)
        if revert_if_dirty(run.worktree, head):
            run.notes.append(f"round {n}: a judge changed files; the changes were reverted")
        if approved_by(config.quorum, list(verdicts), config.block_on):
            run.log(f"round {n}: approved")
            return "approved", n, verdicts
        run.log(f"round {n}: not approved")
    return "rejected", config.max_rounds, verdicts


def _judge_all(run: _Run, round_dir: Path, n: int) -> tuple[Verdict, ...]:
    # Some CLIs (grok) only read inside their working directory, so the judges get the run
    # files copied into the worktree's .judgeloop/, which git ignores.
    shared = run.worktree / ".judgeloop" / "run"
    shutil.copytree(run.run_dir, shared, dirs_exist_ok=True)
    previous = shared / f"round-{n - 1}" / "verdicts.json" if n > 1 else None
    prompt = prompts.judge(run.task, run.config.criteria, shared / round_dir.name, run.base, previous)
    return judge_round(run, round_dir, n, prompt)


def judge_round(run: _Run, round_dir: Path, n: int, prompt: str) -> tuple[Verdict, ...]:
    """Every judge reviews in parallel; keep their sessions, save and record the verdicts."""
    run.log(f"round {n}: judged by {', '.join(j.label for j in run.config.judges)}")
    with ThreadPoolExecutor(max_workers=len(run.config.judges)) as pool:
        results = list(pool.map(lambda j: run.judge(j, round_dir, prompt), run.config.judges))
    for spec, (verdict, session) in zip(run.config.judges, results):
        run.sessions[(Role.JUDGE, spec.label)] = session
        run.remember(verdict, n)
    verdicts = tuple(verdict for verdict, _ in results)
    (round_dir / "verdicts.json").write_text(json.dumps(_plain(verdicts), indent=2) + "\n")
    return verdicts


def _plain(verdicts: Sequence[Verdict]) -> list[dict]:
    return [
        {**asdict(v), "findings": [{**asdict(f), "severity": f.severity.name.lower()}
                                   for f in v.findings]}
        for v in verdicts
    ]


def _finish(run: _Run, status: str, rounds: int, verdicts: tuple[Verdict, ...]) -> Report:
    if run.memory is not None:
        run.memory.absorb(run.run_id)
    report = Report(status, rounds, run.branch, run.worktree, run.run_dir, verdicts, tuple(run.notes))
    (run.run_dir / "report.json").write_text(json.dumps({
        "status": status, "rounds": rounds, "task": run.task, "branch": run.branch,
        "worktree": str(run.worktree), "base": run.base, "notes": list(run.notes),
        "verdicts": _plain(verdicts),
    }, indent=2) + "\n")
    return report
