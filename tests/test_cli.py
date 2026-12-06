from pathlib import Path

from judgeloop.cli import main, runner_for
from judgeloop.loop import Report
from judgeloop.verdict import Finding, Severity, Verdict


class FakeRun:
    def __init__(self, status):
        self.status = status
        self.seen = None

    def __call__(self, config, task, repo, memory, log):
        self.seen = (config, task, repo, memory)
        verdict = Verdict("agy", self.status == "approved", "checked",
                          (Finding(Severity.MINOR, "naming"),))
        return Report(self.status, 1, "judgeloop/x", Path("/w"), Path("/r"), (verdict,), ("a note",))


def test_run_passes_flags_and_prints_the_outcome(tmp_path, capsys):
    run = FakeRun("approved")
    code = main(["run", "add a flag", "--repo", str(tmp_path), "--judge", "agy:flash",
                 "--judge", "grok", "--rounds", "1", "--no-memory"], run=run)

    config, task, repo, memory = run.seen
    assert code == 0
    assert task == "add a flag" and repo == tmp_path.resolve() and memory is None
    assert [j.label for j in config.judges] == ["agy/flash", "grok"]
    assert config.max_rounds == 1
    out = capsys.readouterr().out
    assert "status: approved after 1 round(s)" in out
    assert "[agy] approved: checked" in out and "minor: naming" in out and "note: a note" in out


def test_not_approved_exits_1_and_memory_uses_the_repo_name(tmp_path):
    run = FakeRun("rejected")
    assert main(["run", "t", "--repo", str(tmp_path), "--judge", "agy"], run=run) == 1
    assert run.seen[3].project == tmp_path.name


def test_reads_judgeloop_toml_from_the_repo(tmp_path):
    (tmp_path / "judgeloop.toml").write_text('worker = "agy"\njudges = ["claude"]\n')
    run = FakeRun("approved")
    main(["run", "t", "--repo", str(tmp_path), "--no-memory"], run=run)
    assert run.seen[0].worker.name == "agy"


def test_bad_config_exits_2(tmp_path, capsys):
    assert main(["run", "t", "--repo", str(tmp_path), "--judge", "nope"], run=FakeRun("approved")) == 2
    assert "unknown agent" in capsys.readouterr().err


def test_agents_lists_the_adapters(capsys):
    assert main(["agents"]) == 0
    assert capsys.readouterr().out.split() == ["agy", "claude", "codex", "grok"]


def test_a_plain_folder_runs_on_a_copy_and_a_git_repo_in_place(tmp_path):
    from judgeloop.folder import run_in_folder
    from judgeloop.loop import run_loop
    from test_loop import git

    assert runner_for(tmp_path) is run_in_folder
    git(tmp_path, "init", "-q")
    assert runner_for(tmp_path) is run_loop


def test_a_folder_run_shows_the_folder_instead_of_a_branch(tmp_path, capsys):
    class FolderRun(FakeRun):
        def __call__(self, *args, **kwargs):
            report = super().__call__(*args, **kwargs)
            return Report(report.status, 1, "", tmp_path, Path("/r"), report.verdicts)

    main(["run", "t", "--repo", str(tmp_path), "--judge", "agy", "--no-memory"], run=FolderRun("approved"))
    out = capsys.readouterr().out
    assert "branch:" not in out and "worktree:" not in out
    assert f"folder: {tmp_path}" in out


def test_without_git_installed_it_says_so_and_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert main(["run", "t", "--repo", str(tmp_path), "--judge", "agy", "--no-memory"]) == 2
    assert "judgeloop needs git" in capsys.readouterr().err


class FakeReview:
    def __init__(self, status, error=None):
        self.status, self.error, self.seen = status, error, None

    def __call__(self, config, task, repo, summary, review_id=None, base=None, memory=None, log=None):
        from judgeloop.review import ReviewReport
        if self.error:
            raise self.error
        self.seen = (config, task, repo, summary, review_id, base, memory)
        verdict = Verdict("agy", self.status == "approved", "checked", (Finding(Severity.MAJOR, "too short"),))
        next_step = "fix it, then --review r1" if self.status == "changes_requested" else ""
        return ReviewReport(self.status, 1, 3, "r1", Path("/r/r1"), (verdict,), ("a note",), next_step)


def test_review_passes_the_work_and_prints_the_next_step(tmp_path, capsys):
    fake = FakeReview("changes_requested")
    code = main(["review", "write an essay", "--summary", "wrote essay.md", "--repo", str(tmp_path),
                 "--judge", "grok", "--base", "abc", "--no-memory"], review=fake)

    config, task, repo, summary, review_id, base, memory = fake.seen
    assert code == 1
    assert (task, repo, summary, review_id, base, memory) == (
        "write an essay", tmp_path.resolve(), "wrote essay.md", None, "abc", None)
    assert [j.label for j in config.judges] == ["grok"]
    out = capsys.readouterr().out
    assert "status: changes_requested (round 1 of 3)" in out and "review: r1" in out
    assert "major: too short" in out and "note: a note" in out
    assert out.rstrip().endswith("fix it, then --review r1")


def test_a_later_review_round_needs_no_task_and_approval_exits_0(tmp_path):
    fake = FakeReview("approved")
    code = main(["review", "--review", "r1", "--summary", "fixed", "--repo", str(tmp_path),
                 "--judge", "agy", "--no-memory"], review=fake)
    assert code == 0 and fake.seen[1] is None and fake.seen[4] == "r1"


def test_a_review_error_exits_2(tmp_path, capsys):
    from judgeloop.review import ReviewError
    fake = FakeReview("approved", error=ReviewError("no review r9"))
    code = main(["review", "--review", "r9", "--summary", "x", "--repo", str(tmp_path),
                 "--judge", "agy", "--no-memory"], review=fake)
    assert code == 2 and "no review r9" in capsys.readouterr().err
