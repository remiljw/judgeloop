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
    worker = claude.command("do it", Role.WORKER, session=None, model="opus", extra=("--effort", "high"), add_dirs=())
    assert worker == [
        "claude", "-p", "do it", "--output-format", "stream-json", "--verbose",
        "--permission-mode", "bypassPermissions", "--model", "opus", "--effort", "high",
    ]
    judge = claude.command("review", Role.JUDGE, session="s1", model=None, extra=(), add_dirs=("/run",))
    assert judge == [
        "claude", "-p", "review", "--output-format", "stream-json", "--verbose",
        "--permission-mode", "plan", "--resume", "s1", "--add-dir", "/run",
    ]


def test_antigravity_commands():
    agy = ADAPTERS["agy"]
    assert agy.command("x", Role.WORKER, None, None, (), ()) == [
        "agy", "-p", "x", "--output-format", "stream-json", "--dangerously-skip-permissions",
    ]
    assert agy.command("x", Role.JUDGE, "c1", "flash", (), ("/run",)) == [
        "agy", "-p", "x", "--output-format", "stream-json",
        "--conversation", "c1", "--model", "flash", "--add-dir", "/run",
    ]


def test_grok_commands():
    grok = ADAPTERS["grok"]
    assert grok.command("x", Role.WORKER, None, None, (), ()) == [
        "grok", "-p", "x", "--output-format", "streaming-json", "--always-approve",
    ]
    assert grok.command("x", Role.JUDGE, "g1", "grok-build", (), ("/run",)) == [
        "grok", "-p", "x", "--output-format", "streaming-json", "--permission-mode", "plan",
        "-r", "g1", "-m", "grok-build", "--add-dir", "/run",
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
    assert codex.command("x", Role.WORKER, None, "gpt-6", ("-c", "a=b"), ()) == [
        "codex", "exec", "--json", "--dangerously-bypass-approvals-and-sandbox",
        "-m", "gpt-6", "-c", "a=b", "x",
    ]
    assert codex.command("x", Role.JUDGE, "t1", None, (), ("/run",)) == [
        "codex", "exec", "resume", "--json",
        "-c", 'sandbox_mode="read-only"', "-c", 'approval_policy="never"', "t1", "x",
    ]
