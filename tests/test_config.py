import pytest

from judgeloop.config import AgentSpec, ConfigError, load, user_config_path, warnings
from judgeloop.verdict import Quorum, Severity


def test_reads_a_toml_file(tmp_path):
    path = tmp_path / "judgeloop.toml"
    path.write_text(
        'max_rounds = 2\nquorum = "any"\nblock_on = "critical"\ncriteria = "tests pass"\n'
        '[worker]\nagent = "agy"\nmodel = "pro"\nargs = ["--effort", "high"]\n'
        '[[judges]]\nagent = "claude"\n[[judges]]\nagent = "grok"\n'
    )
    config = load(path)
    assert config.worker == AgentSpec("agy", "pro", ("--effort", "high"))
    assert config.judges == (AgentSpec("claude"), AgentSpec("grok"))
    assert (config.max_rounds, config.quorum, config.block_on) == (2, Quorum.ANY, Severity.CRITICAL)
    assert config.criteria == "tests pass"


def test_command_line_values_override_the_file(tmp_path):
    path = tmp_path / "judgeloop.toml"
    path.write_text('max_rounds = 5\n[[judges]]\nagent = "grok"\n')
    config = load(path, max_rounds=1, judges=["agy:flash"], worker=None)
    assert config.max_rounds == 1
    assert config.judges == (AgentSpec("agy", "flash"),)
    assert config.worker == AgentSpec("claude")


@pytest.mark.parametrize("overrides, message", [
    ({"judges": []}, "at least one judge"),
    ({"judges": ["nope"]}, "unknown agent"),
    ({"judges": ["agy"], "max_rounds": 0}, "max_rounds"),
    ({"judges": ["agy"], "quorum": "most"}, "bad setting"),
    ({"judges": ["agy"], "block_on": "huge"}, "bad setting"),
    ({"judges": ["agy", "agy"]}, "share a label"),
])
def test_bad_settings_are_rejected(overrides, message):
    with pytest.raises(ConfigError, match=message):
        load(None, **overrides)


def test_warns_when_a_vendor_judges_its_own_work():
    assert warnings(load(None, worker="claude", judges=["claude:haiku"])) != []
    assert warnings(load(None, worker="claude", judges=["agy"])) == []


def test_user_settings_then_project_settings_then_flags(tmp_path):
    user = tmp_path / "user.toml"
    user.write_text('judges = ["agy:pro", "claude:opus"]\nmax_rounds = 4\nquorum = "any"\n')
    project = tmp_path / "project.toml"
    project.write_text("max_rounds = 2\n")
    config = load([user, project, None], block_on="minor")
    assert config.judges == (AgentSpec("agy", "pro"), AgentSpec("claude", "opus"))
    assert (config.max_rounds, config.quorum, config.block_on) == (2, Quorum.ANY, Severity.MINOR)


def test_the_user_settings_file_follows_xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert user_config_path() == tmp_path / "judgeloop" / "judgeloop.toml"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert user_config_path() == tmp_path / ".config" / "judgeloop" / "judgeloop.toml"


@pytest.mark.parametrize("raw, spec", [
    ("claude:claude-opus-5-5:medium", AgentSpec("claude", "claude-opus-5-5", effort="medium")),
    ("claude:opus", AgentSpec("claude", "opus")),
    ("claude:high", AgentSpec("claude", effort="high")),
    ("codex::xhigh", AgentSpec("codex", effort="xhigh")),
    ("grok", AgentSpec("grok")),
])
def test_an_agent_is_written_agent_model_effort(raw, spec):
    assert load(None, judges=[raw]).judges == (spec,)


def test_effort_can_be_set_in_a_settings_table(tmp_path):
    path = tmp_path / "judgeloop.toml"
    path.write_text('[[judges]]\nagent = "grok"\nmodel = "grok-build"\neffort = "low"\n')
    assert load(path).judges == (AgentSpec("grok", "grok-build", effort="low"),)


def test_an_unknown_effort_is_rejected():
    with pytest.raises(ConfigError, match="effort"):
        AgentSpec("claude", effort="turbo")


def test_the_effort_is_medium_unless_set():
    assert AgentSpec("claude").effort == "medium"
    assert load(None, judges=["claude:opus"]).judges[0].effort == "medium"


def test_the_label_names_the_model_and_an_effort_other_than_medium():
    assert AgentSpec("claude", "opus", effort="high").label == "claude/opus/high"
    assert AgentSpec("claude", effort="low").label == "claude/low"
    assert AgentSpec("claude", "opus").label == "claude/opus"
