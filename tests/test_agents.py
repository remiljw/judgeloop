import json
from pathlib import Path

import pytest

from judgeloop.agents import ADAPTERS, Role, Turn

FIXTURES = Path(__file__).parent / "fixtures"


def lines(name):
    return (FIXTURES / name).read_text().splitlines()


def test_claude_output_recorded_from_a_real_run():
    turn = ADAPTERS["claude"].parse(lines("claude.jsonl"))
    assert turn == Turn(session="fde2d32d-927b-4ff9-8061-2b155439665a", text="hi", ok=True)


def test_antigravity_output_recorded_from_a_real_run():
    turn = ADAPTERS["agy"].parse(lines("agy.jsonl"))
    assert turn == Turn(session="93dcaad4-a92e-44fe-9771-8adf4b682ac8", text="hi\n", ok=True)


def test_grok_output_recorded_from_a_real_run():
    turn = ADAPTERS["grok"].parse(lines("grok.jsonl"))
    assert turn == Turn(session="01a248f5-a6e1-72e3-b50e-4099a39bdda3", text="hi", ok=True)


def test_grok_error_event_is_a_failed_turn():
    turn = ADAPTERS["grok"].parse(['{"type":"error","message":"Not signed in."}'])
    assert turn == Turn(session=None, text="Not signed in.", ok=False)


@pytest.mark.parametrize("name", sorted(ADAPTERS))
def test_output_without_a_result_is_a_failed_turn(name):
    turn = ADAPTERS[name].parse(["not json", "{}"])
    assert not turn.ok


def test_claude_worker_then_judge_commands():
    claude = ADAPTERS["claude"]
    worker = claude.command("do it", Role.WORKER, session=None, model="opus", extra=("--effort", "high"))
    assert worker == [
        "claude", "-p", "do it", "--output-format", "stream-json", "--verbose",
        "--permission-mode", "bypassPermissions", "--model", "opus", "--effort", "high",
    ]
    judge = claude.command("review", Role.JUDGE, session="s1", model=None, extra=())
    assert judge == [
        "claude", "-p", "review", "--output-format", "stream-json", "--verbose",
        "--permission-mode", "plan", "--resume", "s1",
    ]


def test_antigravity_commands():
    agy = ADAPTERS["agy"]
    assert agy.command("x", Role.WORKER, None, None, ()) == [
        "agy", "-p", "x", "--output-format", "stream-json", "--dangerously-skip-permissions",
    ]
    assert agy.command("x", Role.JUDGE, "c1", "flash", ()) == [
        "agy", "-p", "x", "--output-format", "stream-json",
        "--conversation", "c1", "--model", "flash",
    ]


def test_grok_commands():
    grok = ADAPTERS["grok"]
    assert grok.command("x", Role.WORKER, None, None, ()) == [
        "grok", "-p", "x", "--output-format", "streaming-json", "--always-approve",
    ]
    assert grok.command("x", Role.JUDGE, "g1", "grok-build", ()) == [
        "grok", "-p", "x", "--output-format", "streaming-json", "--always-approve",
        "-r", "g1", "-m", "grok-build",
    ]


def test_codex_output_recorded_from_a_real_run():
    turn = ADAPTERS["codex"].parse(lines("codex.jsonl"))
    assert turn == Turn(session="01a24906-7288-7bc2-b500-f2e0dde0b571", text="hi", ok=True)


def test_codex_failed_turn():
    events = ['{"type":"thread.started","thread_id":"t1"}',
              '{"type":"turn.failed","error":{"message":"usage limit"}}']
    assert ADAPTERS["codex"].parse(events) == Turn(session="t1", text="usage limit", ok=False)


def test_codex_commands():
    codex = ADAPTERS["codex"]
    assert codex.command("x", Role.WORKER, None, "gpt-6", ("-c", "a=b")) == [
        "codex", "exec", "--json", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox",
        "-m", "gpt-6", "-c", "a=b", "x",
    ]
    assert codex.command("x", Role.JUDGE, "t1", None, ()) == [
        "codex", "exec", "resume", "--json", "--skip-git-repo-check",
        "-c", 'sandbox_mode="read-only"', "-c", 'approval_policy="never"', "t1", "x",
    ]


def activity(name, event):
    return ADAPTERS[name].activity(json.dumps(event))


def test_claude_tool_calls_become_activity_lines():
    def use(tool, **args):
        return {"type": "assistant", "message": {"content": [
            {"type": "text", "text": "let me look"}, {"type": "tool_use", "name": tool, "input": args}]}}

    assert activity("claude", use("Bash", command="pytest -q", description="Run tests")) == "running pytest -q"
    assert activity("claude", use("Read", file_path="src/x.py")) == "reading src/x.py"
    assert activity("claude", use("Edit", file_path="src/x.py")) == "editing src/x.py"
    assert activity("claude", use("Grep", pattern="def main")) == "searching def main"
    assert activity("claude", use("TodoWrite", todos=[])) == "TodoWrite"
    assert activity("claude", {"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}}) is None


def test_agy_tool_steps_become_activity_lines():
    def step(tool, state="ACTIVE", **params):
        return {"event": "step_update", "step_update": {
            "state": state, "step_type": "tool", "tool_name": tool,
            "tool_info": {"name": tool, "parameters": params}}}

    assert activity("agy", step("run_command", CommandLine="ls -la")) == "running ls -la"
    assert activity("agy", step("read_file", Path="/w/a.md")) == "reading /w/a.md"
    assert activity("agy", step("read_file", state="DONE", Path="/w/a.md")) is None
    text = {"event": "step_update", "step_update": {"state": "ACTIVE", "step_type": "agent_response"}}
    assert activity("agy", text) is None


def test_grok_tool_calls_become_activity_lines():
    def call(tool, status="pending", **raw):
        return {"type": "tool_call", "toolName": tool, "status": status, "rawInput": raw}

    assert activity("grok", call("run_terminal_command", command="git diff")) == "running git diff"
    assert activity("grok", call("read_file", target_file="a.py")) == "reading a.py"
    assert activity("grok", call("search_replace", file_path="a.py")) == "editing a.py"
    assert activity("grok", call("list_dir", target_directory="src")) == "listing src"
    assert activity("grok", call("grep", pattern="TODO")) == "searching TODO"
    assert activity("grok", call("read_file", status="completed", target_file="a.py")) is None


def test_codex_items_become_activity_lines():
    def started(**item):
        return {"type": "item.started", "item": item}

    run = started(type="command_execution", command="/bin/zsh -lc 'pytest -q tests'")
    assert activity("codex", run) == "running pytest -q tests"
    assert activity("codex", started(type="mcp_tool_call", server="mem", tool="search")) == "mem.search"
    change = started(type="file_change", changes=[{"path": "a.md", "kind": "add"}])
    assert activity("codex", change) == "editing a.md"
    assert activity("codex", {"type": "item.completed", "item": {"type": "agent_message"}}) is None


@pytest.mark.parametrize("name", sorted(ADAPTERS))
def test_lines_that_are_not_events_have_no_activity(name):
    assert ADAPTERS[name].activity("not json") is None
    assert ADAPTERS[name].activity("[1, 2]") is None


def test_long_or_multiline_activity_is_cut_to_one_short_line():
    event = {"type": "tool_call", "toolName": "x", "status": "pending",
             "rawInput": {"command": "echo one\necho two " + "z" * 200}}
    line = activity("grok", event)
    assert "\n" not in line and len(line) <= 100 and line.startswith("running echo one echo two")


def test_codex_commands_not_wrapped_in_a_shell_are_shown_as_they_are():
    def run(command):
        return activity("codex", {"type": "item.started", "item": {"type": "command_execution", "command": command}})

    assert run("ls -la") == "running ls -la"
    assert run("sh -lc 'unclosed") == "running sh -lc 'unclosed"
    assert activity("codex", {"type": "item.started", "item": {"type": "reasoning"}}) is None


@pytest.mark.parametrize("name, flags", [
    ("claude", ["--effort", "high"]),
    ("agy", ["--effort", "high"]),
    ("grok", ["--reasoning-effort", "high"]),
    ("codex", ["-c", 'model_reasoning_effort="high"']),
])
def test_one_effort_becomes_each_cli_s_own_flag(name, flags):
    argv = ADAPTERS[name].command("x", Role.JUDGE, None, None, (), effort="high")
    start = next(i for i, arg in enumerate(argv) if argv[i:i + 2] == flags)
    assert argv[start:start + 2] == flags
    assert ADAPTERS[name].command("x", Role.JUDGE, None, None, ()) == [
        a for i, a in enumerate(argv) if i not in (start, start + 1)]


@pytest.mark.parametrize("command, shown", [
    ("cd /very/long/brain/6f1efc48-1a1a-41f8-ada6-15eaba7c7e2c; wc -l a.md", "running wc -l a.md"),
    ("cd '/a dir' && cd sub && pytest -q", "running pytest -q"),
    ('cd "/a dir" && ls', "running ls"),
    ("cd /tmp", "running cd /tmp"),
])
def test_a_leading_cd_is_left_out_of_the_activity_line(command, shown):
    event = {"type": "tool_call", "toolName": "run", "status": "pending", "rawInput": {"command": command}}
    assert activity("grok", event) == shown
