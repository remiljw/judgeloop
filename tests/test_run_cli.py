import sys

from judgeloop.loop import run_cli


def test_returns_stdout_then_stderr_lines(tmp_path):
    code = "import sys; print('out1'); print('out2'); print('err', file=sys.stderr)"
    assert run_cli([sys.executable, "-c", code], tmp_path, 30) == ["out1", "out2", "err"]


def test_runs_in_the_given_directory(tmp_path):
    assert run_cli([sys.executable, "-c", "import os; print(os.getcwd())"], tmp_path, 30) == [
        str(tmp_path.resolve())
    ]


def test_a_timeout_is_reported_as_a_line(tmp_path):
    lines = run_cli([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, 1)
    assert lines == [f"judgeloop: {sys.executable} timed out after 1s"]


def test_a_missing_cli_is_reported_as_a_line(tmp_path):
    assert run_cli(["no-such-agent-cli"], tmp_path, 5) == ["judgeloop: no-such-agent-cli is not installed"]
