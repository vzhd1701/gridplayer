import subprocess
import sys


def test_a_logger_made_before_logging_is_set_up_still_logs(tmp_path):
    """A module's logger is made as it is imported, and some are imported
    before logging is set up: dictConfig would turn them off."""

    code = (
        "import logging, sys, pathlib;"
        "early = logging.getLogger('gridplayer.early');"
        "from gridplayer.utils.log_config import config_log;"
        "config_log(pathlib.Path(sys.argv[1]), logging.INFO);"
        "early.info('heard');"
        "print(early.disabled)"
    )
    log = tmp_path / "log.txt"

    answer = subprocess.run(
        [sys.executable, "-c", code, str(log)],
        capture_output=True,
        text=True,
        check=True,
    )

    assert answer.stdout.strip() == "False"
    assert "heard" in log.read_text(encoding="utf-8")


def test_a_log_of_a_size_is_turned_over(tmp_path):
    code = (
        "import logging, sys, pathlib;"
        "from gridplayer.utils.log_config import config_log;"
        "config_log(pathlib.Path(sys.argv[1]), logging.INFO, 200, 1);"
        "[logging.getLogger('gridplayer').info('heard') for _ in range(20)]"
    )
    log = tmp_path / "log.txt"

    subprocess.run([sys.executable, "-c", code, str(log)], check=True)

    assert log.stat().st_size <= 200
    assert (tmp_path / "log.txt.1").exists()
