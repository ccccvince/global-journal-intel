"""Run each legacy script-style regression suite in an isolated process.

The existing suites import ``app.main`` after setting ``GPI_DATA_DIR``. Running
them in separate processes is intentional: importing the app once in a shared
pytest process would pin every suite to the first suite's temporary database.
"""

import os
from pathlib import Path
import subprocess
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_SCRIPTS = sorted((PROJECT_ROOT / "tests").glob("test_*.py"))
TEST_SCRIPTS = [path for path in TEST_SCRIPTS if path.name != Path(__file__).name]


@pytest.mark.parametrize(
    "script",
    TEST_SCRIPTS,
    ids=lambda path: path.stem,
)
def test_regression_script(script: Path) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    output = (result.stdout or "") + (result.stderr or "")
    assert result.returncode == 0, f"{script.name} failed:\n{output}"
