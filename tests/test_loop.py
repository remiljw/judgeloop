import json
import subprocess
from pathlib import Path

import pytest

from judgeloop.config import AgentSpec, Config
from judgeloop.loop import run_loop
from judgeloop.verdict import Quorum


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    (path / "README.md").write_text("start\n")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "start")
    return path


def claude_out(text, ok=True, session="w1"):
    return [json.dumps({"type": "result", "subtype": "success" if ok else "error",
                        "is_error": not ok, "result": text, "session_id": session})]


def agy_out(text, session="a1"):
    return [json.dumps({"event": "result", "result": {"conversation_id": session,
                                                      "status": "SUCCESS", "response": text}})]


def grok_out(text, session="g1"):
    return [json.dumps({"type": "text", "data": text}),
            json.dumps({"type": "end", "stopReason": "EndTurn", "sessionId": session})]


def verdict(approved, *issues):
    return json.dumps({"approved": approved, "summary": "s",
                       "findings": [{"severity": "major", "issue": i} for i in issues]})


class FakeAgents:
    """Stands in for the agent CLIs: each binary answers from its own script, in order."""

    def __init__(self, **scripts):
        self.scripts = {name: list(steps) for name, steps in scripts.items()}
        self.calls = []

    def __call__(self, argv, cwd, timeout, on_line=lambda line: None, on_idle=lambda s: None):
        """A number in a step's output stands for that many quiet seconds."""
        self.calls.append((argv, Path(cwd)))
        step = self.scripts[argv[0]].pop(0)
        lines = []
        for item in step(Path(cwd), argv[argv.index("-p") + 1]):
            if isinstance(item, (int, float)):
                on_idle(item)
            else:
                lines.append(item)
                on_line(item)
        return lines

    def prompts(self, binary):
        return [argv[argv.index("-p") + 1] for argv, _ in self.calls if argv[0] == binary]

    def argvs(self, binary):
        return [argv for argv, _ in self.calls if argv[0] == binary]


def writes(name, body, text="done"):
    def step(cwd, prompt):
        (cwd / name).write_text(body)
        return claude_out(text)
    return step


def says(output):
    return lambda cwd, prompt: output


def config(*judges, rounds=3, quorum=Quorum.ALL):
    return Config(worker=AgentSpec("claude"), judges=tuple(AgentSpec(j) for j in judges),
                  max_rounds=rounds, quorum=quorum, memory=False)


def run(repo, cfg, agents, memory=None):
    return run_loop(cfg, "add hello.py", repo, call=agents, memory=memory, log=lambda msg: None)


def test_approved_in_the_first_round(repo):
    agents = FakeAgents(claude=[writes("hello.py", "print('hi')\n")], agy=[says(agy_out(verdict(True)))])
    report = run(repo, config("agy"), agents)

    assert report.status == "approved"
    assert report.rounds == 1
    assert git(repo, "show", f"{report.branch}:hello.py") == "print('hi')\n"
    assert "add hello.py" in agents.prompts("claude")[0]
    assert (report.run_dir / "report.json").exists()
    assert "hello.py" in (report.run_dir / "round-1" / "diff.patch").read_text()


def test_findings_go_back_to_the_worker_until_the_judge_approves(repo):
    agents = FakeAgents(
        claude=[writes("hello.py", "v1\n"), writes("test_hello.py", "t\n")],
        agy=[says(agy_out(verdict(False, "missing test"))), says(agy_out(verdict(True)))],
    )
    report = run(repo, config("agy"), agents)

    assert (report.status, report.rounds) == ("approved", 2)
    second_worker_prompt = agents.prompts("claude")[1]
    assert "missing test" in second_worker_prompt
    resumed = agents.argvs("claude")[1]
    assert resumed[resumed.index("--resume") + 1] == "w1"
    assert agents.argvs("agy")[1][agents.argvs("agy")[1].index("--conversation") + 1] == "a1"


def test_stops_after_max_rounds_with_the_open_findings(repo):
    agents = FakeAgents(
        claude=[writes("a.py", "1\n"), writes("a.py", "2\n")],
        agy=[says(agy_out(verdict(False, "still wrong")))] * 2,
    )
    report = run(repo, config("agy", rounds=2), agents)

    assert (report.status, report.rounds) == ("rejected", 2)
    assert [f.issue for v in report.verdicts for f in v.findings] == ["still wrong"]
    assert len(agents.prompts("claude")) == 2


@pytest.mark.parametrize("quorum, status", [(Quorum.ANY, "approved"), (Quorum.ALL, "rejected")])
def test_quorum_decides_between_two_judges(repo, quorum, status):
    agents = FakeAgents(
        claude=[writes("a.py", "1\n")],
        agy=[says(agy_out(verdict(False, "bug")))],
        grok=[says(grok_out(verdict(True)))],
    )
    report = run(repo, config("agy", "grok", rounds=1, quorum=quorum), agents)
    assert report.status == status


def test_a_judge_that_edits_files_is_reverted(repo):
    def meddles(cwd, prompt):
        (cwd / "a.py").write_text("judge was here\n")
        (cwd / "extra.txt").write_text("x\n")
        return agy_out(verdict(True))

    agents = FakeAgents(claude=[writes("a.py", "worker\n")], agy=[meddles])
    report = run(repo, config("agy"), agents)

    worktree = report.worktree
    assert (worktree / "a.py").read_text() == "worker\n"
    assert not (worktree / "extra.txt").exists()
    assert any("reverted" in note for note in report.notes)


def test_a_missing_verdict_is_asked_for_once_more(repo):
    agents = FakeAgents(
        claude=[writes("a.py", "1\n")],
        agy=[says(agy_out("Looks fine to me.")), says(agy_out(verdict(True)))],
    )
    report = run(repo, config("agy"), agents)

    assert report.status == "approved"
    assert len(agents.prompts("agy")) == 2


def test_no_verdict_after_the_retry_blocks_approval(repo):
    agents = FakeAgents(claude=[writes("a.py", "1\n")], agy=[says(agy_out("hmm"))] * 2)
    report = run(repo, config("agy", rounds=1), agents)

    assert report.status == "rejected"
    assert "no parseable verdict" in report.verdicts[0].findings[0].issue


def test_a_failed_worker_turn_stops_the_run(repo):
    agents = FakeAgents(claude=[says(claude_out("crashed", ok=False))], agy=[])
    report = run(repo, config("agy"), agents)

    assert (report.status, report.rounds) == ("worker_failed", 1)


class FakeMemory:
    def __init__(self):
        self.saved = []
        self.waited = 0
        self.absorbed = []

    def absorb(self, marker):
        self.absorbed.append(marker)

    def wait_idle(self):
        self.waited += 1

    def recall(self):
        return "past notes"

    def save(self, title, text):
        self.saved.append((title, text))


def test_memory_is_shared_with_the_judge_and_verdicts_are_saved(repo):
    agents = FakeAgents(claude=[writes("a.py", "1\n")], agy=[says(agy_out(verdict(False, "bug x")))])
    memory = FakeMemory()
    report = run(repo, config("agy", rounds=1), agents, memory=memory)

    assert (report.run_dir / "round-1" / "memory.md").read_text() == "past notes"
    shared = report.worktree / ".judgeloop" / "run" / "round-1" / "memory.md"
    assert shared.read_text() == "past notes"
    assert str(shared) in agents.prompts("agy")[0]
    assert memory.waited == 1
    run_id = report.run_dir.name
    assert memory.absorbed == [run_id, run_id]  # before judging, and at the end
    title, text = memory.saved[0]
    assert "agy" in title and "bug x" in text


def test_run_files_stay_out_of_git(repo):
    agents = FakeAgents(claude=[writes("a.py", "1\n")], agy=[says(agy_out(verdict(True)))])
    run(repo, config("agy"), agents)
    assert git(repo, "status", "--porcelain") == ""


def test_every_file_named_to_a_judge_exists(repo):
    agents = FakeAgents(
        claude=[writes("a.py", "1\n"), writes("a.py", "2\n")],
        agy=[says(agy_out(verdict(False, "bug"))), says(agy_out(verdict(True)))],
    )
    report = run(repo, config("agy"), agents, memory=FakeMemory())

    for argv, cwd in [(argv, cwd) for argv, cwd in agents.calls if argv[0] == "agy"]:
        prompt = argv[argv.index("-p") + 1]
        named = [line[2:].split(": ")[0] for line in prompt.splitlines() if line.startswith("- /")]
        assert len(named) >= 5
        assert all(Path(path).exists() for path in named), named
        # some CLIs (grok) only work in their cwd, so everything a judge reads is inside it
        assert all(Path(path).is_relative_to(cwd) for path in named), (cwd, named)
        assert "--add-dir" not in argv
    assert git(report.worktree, "status", "--porcelain") == ""
    assert any("verdicts.json" in p for p in agents.prompts("agy")[1].splitlines())


def test_what_each_agent_does_is_logged_as_it_happens(repo):
    tool = json.dumps({"event": "step_update", "step_update": {
        "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command",
        "tool_info": {"parameters": {"CommandLine": "pytest -q"}}}})
    judge = [tool, tool, 65.4, *agy_out(verdict(True))]
    agents = FakeAgents(claude=[writes("hello.py", "x\n")], agy=[says(judge)])
    log = []
    report = run_loop(config("agy"), "add hello.py", repo, call=agents, log=log.append)

    assert log.count("agy: running pytest -q") == 1
    assert "agy: still working (1m 5s)" in log
    trace = (report.run_dir / "round-1" / "judge-agy.jsonl").read_text().splitlines()
    assert trace == [tool, tool, *agy_out(verdict(True))]


def test_every_agent_thinks_at_medium_unless_told_otherwise(repo):
    agents = FakeAgents(claude=[writes("hello.py", "x\n")], agy=[says(agy_out(verdict(True)))])
    run_loop(Config(worker=AgentSpec("claude"), judges=(AgentSpec("agy", effort="high"),), memory=False),
             "add hello.py", repo, call=agents, log=lambda msg: None)
    worker, judge = agents.argvs("claude")[0], agents.argvs("agy")[0]
    assert worker[worker.index("--effort") + 1] == "medium"
    assert judge[judge.index("--effort") + 1] == "high"
