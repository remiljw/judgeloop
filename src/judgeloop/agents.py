"""Adapters: how to run each agent CLI headless, and how to read what it printed.

Each adapter knows its CLI's flags for a worker (may edit and run commands) and a judge
(read-only where the CLI supports it; the loop also reverts any file a judge changes).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import Enum


class Role(Enum):
    WORKER = "worker"
    JUDGE = "judge"


@dataclass(frozen=True)
class Turn:
    """One headless run: the session to resume next time, the final text, and success."""

    session: str | None
    text: str
    ok: bool


@dataclass(frozen=True)
class Adapter:
    name: str
    base: tuple[str, ...]
    worker_flags: tuple[str, ...]
    judge_flags: tuple[str, ...]
    resume_flag: str
    model_flag: str
    parse_event: Callable[[dict, Turn], Turn]

    def command(
        self,
        prompt: str,
        role: Role,
        session: str | None,
        model: str | None,
        extra: Sequence[str],
        add_dirs: Sequence[str],
    ) -> list[str]:
        argv = [self.base[0], "-p", prompt, *self.base[1:]]
        argv += self.worker_flags if role is Role.WORKER else self.judge_flags
        if session:
            argv += [self.resume_flag, session]
        if model:
            argv += [self.model_flag, model]
        argv += extra
        for directory in add_dirs:
            argv += ["--add-dir", directory]
        return argv

    def parse(self, lines: Iterable[str]) -> Turn:
        turn = Turn(session=None, text="", ok=False)
        for event in _events(lines):
            turn = self.parse_event(event, turn)
        return turn


def _events(lines: Iterable[str]):
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def _claude(event: dict, turn: Turn) -> Turn:
    if event.get("type") != "result":
        return turn
    ok = event.get("subtype") == "success" and not event.get("is_error")
    return Turn(event.get("session_id"), str(event.get("result") or ""), ok)


def _antigravity(event: dict, turn: Turn) -> Turn:
    if event.get("event") != "result":
        return turn
    result = event.get("result") or {}
    ok = result.get("status") == "SUCCESS"
    return Turn(result.get("conversation_id"), str(result.get("response") or ""), ok)


def _grok(event: dict, turn: Turn) -> Turn:
    kind = event.get("type")
    if kind == "text":
        return Turn(turn.session, turn.text + str(event.get("data") or ""), turn.ok)
    if kind == "end":
        return Turn(event.get("sessionId"), turn.text, True)
    if kind == "error":
        return Turn(turn.session, str(event.get("message") or ""), False)
    return turn


ADAPTERS: dict[str, Adapter] = {
    adapter.name: adapter
    for adapter in (
        Adapter(
            name="claude",
            base=("claude", "--output-format", "stream-json", "--verbose"),
            worker_flags=("--permission-mode", "bypassPermissions"),
            judge_flags=("--permission-mode", "plan"),
            resume_flag="--resume",
            model_flag="--model",
            parse_event=_claude,
        ),
        Adapter(
            name="agy",
            base=("agy", "--output-format", "stream-json"),
            worker_flags=("--dangerously-skip-permissions",),
            # agy's plan mode writes a plan instead of answering, so judges run in the
            # default mode. There it can run commands (tests, for example); the loop
            # reverts any file change, but command side effects outside the worktree stay.
            judge_flags=(),
            resume_flag="--conversation",
            model_flag="--model",
            parse_event=_antigravity,
        ),
        Adapter(
            name="grok",
            base=("grok", "--output-format", "streaming-json"),
            worker_flags=("--always-approve",),
            judge_flags=("--permission-mode", "plan"),
            resume_flag="-r",  # -s only names a new session; -r resumes one
            model_flag="-m",
            parse_event=_grok,
        ),
    )
}
