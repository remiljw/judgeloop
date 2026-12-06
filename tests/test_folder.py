"""A plain folder (no git): the loop runs on a temporary copy, and only approved work comes back."""

import json
import tempfile
from pathlib import Path

import pytest

from judgeloop.folder import is_git_repo, run_in_folder
from test_loop import FakeAgents, agy_out, claude_out, config, git, says, verdict


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "notes"
    path.mkdir()
    (path / "keep.md").write_text("keep\n")
    (path / "edit.md").write_text("old\n")
    (path / "drop.md").write_text("drop\n")
    return path


def works(cwd, prompt):
    (cwd / "new.md").write_text("new\n")
    (cwd / "edit.md").write_text("new version\n")
    (cwd / "drop.md").unlink()
    return claude_out("done")


def run(folder, agents):
    return run_in_folder(config("agy", rounds=1), "tidy the notes", folder,
                         call=agents, memory=None, log=lambda m: None)


def temp_copies():
    return sorted(Path(tempfile.gettempdir()).glob("judgeloop-*"))


def test_tells_a_git_repository_from_a_plain_folder(folder):
    assert not is_git_repo(folder)
    git(folder, "init", "-q")
    assert is_git_repo(folder)


def test_approved_work_is_copied_back_and_no_git_is_left(folder):
    before = temp_copies()
    agents = FakeAgents(claude=[works], agy=[says(agy_out(verdict(True)))])
    report = run(folder, agents)

    assert report.status == "approved"
    assert (folder / "new.md").read_text() == "new\n"
    assert (folder / "edit.md").read_text() == "new version\n"
    assert not (folder / "drop.md").exists()
    assert (folder / "keep.md").read_text() == "keep\n"
    assert not (folder / ".git").exists()
    assert temp_copies() == before
    assert report.branch == "" and report.worktree == folder
    assert report.run_dir.parent == folder / ".judgeloop" / "runs"
    saved = json.loads((report.run_dir / "report.json").read_text())
    assert saved["branch"] == "" and saved["notes"] == list(report.notes)
    assert any("3 file(s)" in note for note in report.notes)


def test_the_agents_never_work_in_the_folder_itself(folder):
    agents = FakeAgents(claude=[works], agy=[says(agy_out(verdict(True)))])
    run(folder, agents)
    for _, cwd in agents.calls:
        assert cwd != folder and folder not in cwd.parents


def test_rejected_work_leaves_the_folder_untouched(folder):
    agents = FakeAgents(claude=[works], agy=[says(agy_out(verdict(False, "wrong")))])
    report = run(folder, agents)

    assert report.status == "rejected"
    assert (folder / "edit.md").read_text() == "old\n"
    assert (folder / "drop.md").exists() and not (folder / "new.md").exists()
    result = report.run_dir / "result"
    assert (result / "new.md").read_text() == "new\n"
    assert (result / "edit.md").read_text() == "new version\n"
    assert any("unchanged" in note and "drop.md" in note for note in report.notes)


def test_a_file_you_edit_during_the_run_is_not_overwritten(folder):
    def works_while_you_edit(cwd, prompt):
        (folder / "edit.md").write_text("my edit\n")
        return works(cwd, prompt)

    agents = FakeAgents(claude=[works_while_you_edit], agy=[says(agy_out(verdict(True)))])
    report = run(folder, agents)

    assert (folder / "edit.md").read_text() == "my edit\n"
    assert (report.run_dir / "result" / "edit.md").read_text() == "new version\n"
    assert (folder / "new.md").exists() and not (folder / "drop.md").exists()
    assert any("edit.md" in note and "changed during the run" in note for note in report.notes)


def test_earlier_run_files_stay_out_of_the_copy(folder):
    (folder / ".judgeloop" / "runs" / "old").mkdir(parents=True)
    seen = []

    def looks(cwd, prompt):
        seen.append((cwd / ".judgeloop" / "runs").exists())
        return works(cwd, prompt)

    run(folder, FakeAgents(claude=[looks], agy=[says(agy_out(verdict(True)))]))
    assert seen == [False]
    assert (folder / ".judgeloop" / "runs" / "old").exists()


def test_the_temporary_copy_is_removed_when_the_run_crashes(folder):
    before = temp_copies()

    def crashes(cwd, prompt):
        raise RuntimeError("agent CLI blew up")

    with pytest.raises(RuntimeError):
        run(folder, FakeAgents(claude=[crashes], agy=[]))
    assert temp_copies() == before
    assert not (folder / ".git").exists()
