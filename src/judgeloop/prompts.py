"""What the worker and the judges are told each round."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .verdict import Severity, Verdict

VERDICT_SHAPE = (
    '{"approved": true|false, "summary": "one or two sentences", "findings": '
    '[{"severity": "critical|major|minor", "file": "path or null", '
    '"issue": "what is wrong", "fix": "what to do"}]}'
)


def worker_first(task: str, criteria: str | None) -> str:
    return "\n\n".join(filter(None, [
        f"Task:\n{task}",
        f"Acceptance criteria:\n{criteria}" if criteria else None,
        "Work in the current directory. Do not commit; the runner commits after your turn. "
        "Other agents will review your work. When you finish, summarize what you changed, "
        "why, and how you checked it.",
    ]))


def worker_fix(verdicts: Sequence[Verdict], block_on: Severity) -> str:
    lines = ["The reviewers did not approve yet. Their findings:"]
    for verdict in verdicts:
        lines.append(f"\n[{verdict.judge}] {verdict.summary}".rstrip())
        for f in verdict.findings:
            where = f" ({f.file})" if f.file else ""
            fix = f" Suggested fix: {f.fix}" if f.fix else ""
            tag = "must fix" if f.severity >= block_on else "optional"
            lines.append(f"- {f.severity.name.lower()}, {tag}{where}: {f.issue}{fix}")
    lines.append(
        "\nFix every 'must fix' finding, or explain why it is wrong. Do not commit. "
        "Then summarize what you changed and how you checked it."
    )
    return "\n".join(lines)


def judge(task: str, criteria: str | None, round_dir: Path, base: str, previous: Path | None) -> str:
    files = [
        f"- {round_dir / 'diff.patch'}: all changes since the base commit {base[:12]}",
        f"- {round_dir / 'changes.patch'}: what changed in this round only",
        f"- {round_dir / 'worker.jsonl'}: the worker's raw session log (tool calls, outputs, "
        "and any reasoning its CLI exposes)",
        f"- {round_dir / 'worker-summary.md'}: the worker's own summary",
        f"- {round_dir / 'memory.md'}: shared memory (claude-mem): this repository's recent timeline, including this run",
    ]
    if previous:
        files.append(f"- {previous}: the verdicts from the round before")
    return "\n\n".join(filter(None, [
        "You are a code reviewer judging another agent's work. The current directory "
        "holds the result. Do not modify any file; edits are reverted.",
        f"Task given to the worker:\n{task}",
        f"Acceptance criteria:\n{criteria}" if criteria else None,
        "Files for this review:\n" + "\n".join(files),
        "First review the diff and the code on your own and form your view. Only then read "
        "the worker's log and summary, and check its claims against the code instead of "
        "trusting them. Use the shared memory for earlier decisions and repeated mistakes. "
        "If your tools include claude-mem search, you may query it too.",
        "Approve only if the task is done correctly. End your reply with exactly one JSON "
        f"object in this shape:\n{VERDICT_SHAPE}",
    ]))


def verdict_retry() -> str:
    return f"Your reply had no verdict. Reply with only the JSON object:\n{VERDICT_SHAPE}"
