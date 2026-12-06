import sys
import time

from judgeloop.loop import run_cli


def py(code):
    return [sys.executable, "-u", "-c", code]


def test_returns_output_and_error_lines_in_the_order_printed(tmp_path):
    code = "import sys; print('out1'); print('err', file=sys.stderr); print('out2')"
    assert run_cli(py(code), tmp_path, 30) == ["out1", "err", "out2"]


def test_runs_in_the_given_directory(tmp_path):
    assert run_cli(py("import os; print(os.getcwd())"), tmp_path, 30) == [str(tmp_path.resolve())]


def test_each_line_is_handed_on_as_it_arrives(tmp_path):
    seen = []
    code = "import time; print('first'); time.sleep(1); print('second')"
    run_cli(py(code), tmp_path, 30, on_line=lambda line: seen.append((line, time.monotonic())))
    assert [line for line, _ in seen] == ["first", "second"]
    assert seen[1][1] - seen[0][1] >= 0.5


def test_quiet_time_is_reported_while_waiting(tmp_path):
    quiet = []
    run_cli(py("import time; time.sleep(1.3); print('done')"), tmp_path, 30,
            on_idle=quiet.append, idle_every=0.4)
    assert len(quiet) >= 2
    assert quiet == sorted(quiet) and quiet[0] >= 0.4


def test_a_timeout_keeps_what_was_printed_and_says_so(tmp_path):
    seen = []
    lines = run_cli(py("import time; print('partial'); time.sleep(5)"), tmp_path, 1, on_line=seen.append)
    assert lines == seen == ["partial", f"judgeloop: {sys.executable} timed out after 1s"]


def test_a_missing_cli_is_reported_as_a_line(tmp_path):
    seen = []
    lines = run_cli(["no-such-agent-cli"], tmp_path, 5, on_line=seen.append)
    assert lines == seen == ["judgeloop: no-such-agent-cli is not installed"]
