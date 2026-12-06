"""Review mode: the agent you work with is the worker; each call is one round of judging."""

import json

import pytest

from judgeloop.review import ReviewError, review
from test_loop import FakeAgents, FakeMemory, agy_out, config, git, says, verdict


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "essay"
    path.mkdir()
    (path / "essay.md").write_text("first draft\n")
    return path


def call(folder, agents, review_id=None, summary="wrote essay.md", rounds=3, **kwargs):
    return review(config("agy", rounds=rounds), "write an essay", folder, summary,
                  review_id=review_id, call=agents, log=lambda m: None, **kwargs)


def prompt_of(agents, index=-1):
    return agents.prompts("agy")[index]


def test_judges_review_the_work_in_place_and_no_worker_is_started(folder):
    agents = FakeAgents(agy=[says(agy_out(verdict(False, "too short")))])
    report = call(folder, agents)

    assert report.status == "changes_requested" and report.round == 1
    assert [cwd for _, cwd in agents.calls] == [folder]
    assert {argv[0] for argv, _ in agents.calls} == {"agy"}
    summary = report.review_dir / "round-1" / "worker-summary.md"
    assert summary.read_text() == "wrote essay.md\n"
    assert str(summary) in prompt_of(agents)
    assert "write an essay" in prompt_of(agents)
    assert report.review_dir.parent == folder / ".judgeloop" / "reviews"
    assert "too short" in report.next_step and report.review_id in report.next_step


def test_the_next_call_resumes_the_judge_and_names_the_changed_files(folder):
    agents = FakeAgents(agy=[says(agy_out(verdict(False, "too short"), session="a1")),
                             says(agy_out(verdict(True), session="a1"))])
    first = call(folder, agents)
    (folder / "essay.md").write_text("longer draft\n")
    (folder / "sources.md").write_text("refs\n")
    second = call(folder, agents, review_id=first.review_id, summary="expanded it")

    assert second.status == "approved" and second.round == 2 and second.next_step == ""
    argv = agents.argvs("agy")[1]
    assert argv[argv.index("--conversation") + 1] == "a1"
    prompt = prompt_of(agents)
    assert "essay.md" in prompt and "sources.md" in prompt
    assert str(first.review_dir / "round-1" / "verdicts.json") in prompt
    assert "write an essay" in prompt  # the task is kept from the first call


def test_in_a_git_repo_the_judges_diff_against_the_base(folder):
    git(folder, "init", "-q")
    git(folder, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
    base = git(folder, "rev-parse", "HEAD").strip()
    agents = FakeAgents(agy=[says(agy_out(verdict(True)))])
    report = call(folder, agents)

    assert f"git diff {base}" in prompt_of(agents)
    assert git(folder, "status", "--porcelain") == "?? essay.md\n"  # review files stay out of git
    assert report.status == "approved"


def test_a_given_base_is_used_for_the_diff(folder):
    git(folder, "init", "-q")
    agents = FakeAgents(agy=[says(agy_out(verdict(True)))])
    call(folder, agents, base="abc123")
    assert "git diff abc123" in prompt_of(agents)


def test_out_of_rounds_is_rejected_and_the_review_is_closed(folder):
    agents = FakeAgents(agy=[says(agy_out(verdict(False, "bad")))])
    report = call(folder, agents, rounds=1)

    assert report.status == "rejected" and report.next_step == ""
    with pytest.raises(ReviewError, match="finished"):
        call(folder, agents, review_id=report.review_id, rounds=1)


def test_an_approved_review_is_closed(folder):
    agents = FakeAgents(agy=[says(agy_out(verdict(True)))])
    report = call(folder, agents)
    with pytest.raises(ReviewError, match="finished"):
        call(folder, agents, review_id=report.review_id)


def test_an_unknown_review_id_is_an_error(folder):
    with pytest.raises(ReviewError, match="no review"):
        call(folder, FakeAgents(), review_id="nope")


def test_files_a_judge_changed_are_reported(folder):
    def meddles(cwd, prompt):
        (cwd / "essay.md").write_text("judge rewrote it\n")
        return agy_out(verdict(True))

    report = call(folder, FakeAgents(agy=[meddles]))
    assert any("essay.md" in note and "judge" in note for note in report.notes)


def test_memory_is_recalled_and_verdicts_saved(folder):
    memory = FakeMemory()
    report = call(folder, FakeAgents(agy=[says(agy_out(verdict(False, "bug x")))]), memory=memory)

    assert (report.review_dir / "round-1" / "memory.md").read_text() == "past notes"
    assert memory.absorbed[0] == report.review_id
    assert "bug x" in memory.saved[0][1]
    saved = json.loads((report.review_dir / "round-1" / "verdicts.json").read_text())
    assert saved[0]["findings"][0]["issue"] == "bug x"


def test_tool_state_in_hidden_folders_is_not_blamed_on_a_judge(folder):
    def logs_and_caches(cwd, prompt):
        (cwd / ".system_generated" / "logs").mkdir(parents=True)
        (cwd / ".system_generated" / "logs" / "transcript.jsonl").write_text("{}\n")
        (cwd / ".pytest_cache").mkdir()
        (cwd / ".pytest_cache" / "v").write_text("x\n")
        return agy_out(verdict(True))

    assert call(folder, FakeAgents(agy=[logs_and_caches])).notes == ()


def test_hidden_files_at_the_top_still_count(folder):
    def meddles(cwd, prompt):
        (cwd / ".env").write_text("KEY=changed\n")
        return agy_out(verdict(True))

    assert any(".env" in note for note in call(folder, FakeAgents(agy=[meddles])).notes)
