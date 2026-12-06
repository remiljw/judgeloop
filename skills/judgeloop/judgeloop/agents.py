"""Adapters: how to run each agent CLI headless, and how to read what it printed.

Each adapter knows its CLI's flags for a worker (may edit and run commands) and a judge
(read-only where the CLI supports it; the loop also reverts any file a judge changes).
"""

from __future__ import annotations

import json
import re
import shlex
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


# Thinking effort, written the same way for every agent; each adapter turns it into its
# CLI's own flag.
EFFORTS = ("low", "medium", "high", "xhigh", "max")

Build = Callable[[str, Role, "str | None", "str | None", Sequence[str]], list[str]]


@dataclass(frozen=True)
class Adapter:
    name: str
    build: Build
    parse_event: Callable[[dict, Turn], Turn]
    tool_call: Callable[[dict], "tuple[str, dict] | None"]
    effort_flag: Callable[[str], list[str]]

    def command(
        self,
        prompt: str,
        role: Role,
        session: str | None,
        model: str | None,
        extra: Sequence[str],
        effort: str | None = None,
    ) -> list[str]:
        flags = self.effort_flag(effort) if effort else []
        return self.build(prompt, role, session, model, [*flags, *extra])

    def parse(self, lines: Iterable[str]) -> Turn:
        turn = Turn(session=None, text="", ok=False)
        for event in _events(lines):
            turn = self.parse_event(event, turn)
        return turn


    def activity(self, line: str) -> str | None:
        """What the agent is doing, if this output line starts a tool call."""
        call = next((self.tool_call(event) for event in _events([line])), None)
        return _describe(*call) if call else None


def _events(lines: Iterable[str]):
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


# `cd <dir> && ` or `cd <dir>; ` before the real command: agents add it to every command,
# and it would push the command itself past the end of the activity line.
_LEADING_CD = re.compile(r"""^(?:\s*cd\s+(?:"[^"]*"|'[^']*'|\S+)\s*(?:&&|;)\s*)+""")
_COMMAND = ("command", "CommandLine")
_PATH = ("file_path", "target_file", "Path", "AbsolutePath", "path")
_SEARCH = ("pattern", "query", "Query")
_DIRECTORY = ("target_directory", "DirectoryPath")
_EDITS = ("edit", "write", "replace", "create")


def _describe(tool: str, args: dict) -> str:
    """One short line for a tool call: running <command>, reading <file> and so on."""
    found = lambda keys: next((str(args[k]) for k in keys if args.get(k)), None)  # noqa: E731
    if command := found(_COMMAND):
        line = f"running {_LEADING_CD.sub('', command) or command}"
    elif path := found(_PATH):
        edits = any(word in tool.lower() for word in _EDITS)
        line = f"{'editing' if edits else 'reading'} {path}"
    elif pattern := found(_SEARCH):
        line = f"searching {pattern}"
    elif directory := found(_DIRECTORY):
        line = f"listing {directory}"
    else:
        line = tool
    return " ".join(line.split())[:100]


def _print_mode(base: tuple[str, ...], worker: tuple[str, ...], judge: tuple[str, ...],
                resume_flag: str, model_flag: str) -> Build:
    """CLIs run as `<cli> -p <prompt> [flags]`, resuming with a flag."""

    def build(prompt, role, session, model, extra):
        argv = [base[0], "-p", prompt, *base[1:]]
        argv += worker if role is Role.WORKER else judge
        if session:
            argv += [resume_flag, session]
        if model:
            argv += [model_flag, model]
        return argv + list(extra)

    return build


def _codex_command(prompt, role, session, model, extra):
    """`codex exec [resume <id>] <prompt>`."""
    # a review can judge a folder that is not a git repository, which codex refuses by default
    argv = ["codex", "exec", *(["resume"] if session else []), "--json", "--skip-git-repo-check"]
    if role is Role.WORKER:
        argv.append("--dangerously-bypass-approvals-and-sandbox")
    else:
        argv += ["-c", 'sandbox_mode="read-only"', "-c", 'approval_policy="never"']
    if model:
        argv += ["-m", model]
    argv += extra
    return argv + ([session] if session else []) + [prompt]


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


def _codex(event: dict, turn: Turn) -> Turn:
    kind = event.get("type")
    if kind == "thread.started":
        return Turn(event.get("thread_id"), turn.text, turn.ok)
    if kind == "item.completed":
        return _codex_item(event.get("item") or {}, turn)
    if kind == "turn.completed":
        return Turn(turn.session, turn.text, True)
    if kind in ("turn.failed", "error"):
        return Turn(turn.session, _codex_error(event), False)
    return turn


def _codex_item(item: dict, turn: Turn) -> Turn:
    if item.get("type") != "agent_message":
        return turn
    return Turn(turn.session, str(item.get("text") or ""), turn.ok)


def _codex_error(event: dict) -> str:
    return str((event.get("error") or {}).get("message") or event.get("message") or "")


def _claude_tool(event: dict) -> tuple[str, dict] | None:
    if event.get("type") != "assistant":
        return None
    content = (event.get("message") or {}).get("content") or []
    use = next((c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"), None)
    return (use.get("name", "tool"), use.get("input") or {}) if use else None


def _antigravity_tool(event: dict) -> tuple[str, dict] | None:
    step = event.get("step_update") or {}
    if step.get("state") != "ACTIVE" or step.get("step_type") != "tool":
        return None
    return step.get("tool_name", "tool"), (step.get("tool_info") or {}).get("parameters") or {}


def _grok_tool(event: dict) -> tuple[str, dict] | None:
    if event.get("type") != "tool_call" or event.get("status") != "pending":
        return None
    return event.get("toolName", "tool"), event.get("rawInput") or {}


def _codex_tool(event: dict) -> tuple[str, dict] | None:
    item = event.get("item") or {}
    kind = item.get("type")
    if event.get("type") != "item.started":
        return None
    if kind == "command_execution":
        return "shell", {"command": _unwrap_shell(item.get("command", ""))}
    if kind == "mcp_tool_call":
        return f"{item.get('server')}.{item.get('tool')}", {}
    if kind == "file_change":
        paths = ", ".join(c.get("path", "") for c in item.get("changes") or [])
        return "edit", {"path": paths}
    return None


def _unwrap_shell(command: str) -> str:
    """codex runs `/bin/zsh -lc '<command>'`: keep only <command>."""
    try:
        words = shlex.split(command)
    except ValueError:
        return command
    return words[2] if len(words) == 3 and words[1] == "-lc" else command


ADAPTERS: dict[str, Adapter] = {
    adapter.name: adapter
    for adapter in (
        Adapter(
            name="claude",
            build=_print_mode(
                base=("claude", "--output-format", "stream-json", "--verbose"),
                worker=("--permission-mode", "bypassPermissions"),
                judge=("--permission-mode", "plan"),
                resume_flag="--resume",
                model_flag="--model",
            ),
            parse_event=_claude,
            tool_call=_claude_tool,
            effort_flag=lambda level: ["--effort", level],
        ),
        Adapter(
            name="agy",
            # agy's plan mode writes a plan instead of answering, so judges run in the
            # default mode. There it can run commands (tests, for example); the loop
            # reverts any file change, but command side effects outside the worktree stay.
            build=_print_mode(
                base=("agy", "--output-format", "stream-json"),
                worker=("--dangerously-skip-permissions",),
                judge=(),
                resume_flag="--conversation",
                model_flag="--model",
            ),
            parse_event=_antigravity,
            tool_call=_antigravity_tool,
            effort_flag=lambda level: ["--effort", level],
        ),
        Adapter(
            name="grok",
            build=_print_mode(
                base=("grok", "--output-format", "streaming-json"),
                worker=("--always-approve",),
                # headless plan mode refuses every command, so a judge could not run the
                # tests; judge edits are reverted after each round
                judge=("--always-approve",),
                resume_flag="-r",  # -s only names a new session; -r resumes one
                model_flag="-m",
            ),
            parse_event=_grok,
            tool_call=_grok_tool,
            effort_flag=lambda level: ["--reasoning-effort", level],
        ),
        Adapter(
            name="codex", build=_codex_command, parse_event=_codex, tool_call=_codex_tool,
            effort_flag=lambda level: ["-c", f'model_reasoning_effort="{level}"'],
        ),
    )
}
