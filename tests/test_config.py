import pytest

from judgeloop.config import AgentSpec, ConfigError, load, warnings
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
