from pathlib import Path

from judgeloop.cli import main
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
