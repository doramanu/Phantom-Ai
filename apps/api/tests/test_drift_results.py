import os
import subprocess
import sys
from pathlib import Path


def test_the_exam_can_be_counted_again_without_settings(tmp_path):
    api = Path(__file__).parent.parent
    wanted = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE")
    env = {k: v for k, v in os.environ.items() if k.upper() in wanted}
    env |= {"PYTHONPATH": str(api), "PYTHONUTF8": "1"}
    done = subprocess.run(
        [sys.executable, "-m", "evals.drift.results", "exam"],
        cwd=tmp_path,  # here is no file with settings
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-500:]
    assert "14 of 17" in done.stdout or "82%" in done.stdout


def test_the_second_study_can_be_counted_again_without_settings(tmp_path):
    api = Path(__file__).parent.parent
    wanted = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE")
    env = {k: v for k, v in os.environ.items() if k.upper() in wanted}
    env |= {"PYTHONPATH": str(api), "PYTHONUTF8": "1"}
    done = subprocess.run(
        [sys.executable, "-m", "evals.drift.results", "second"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-500:]
    assert "NOT PROVEN. 37 against 43 of 71" in done.stdout
