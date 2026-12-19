"""Build and run the C driver tests (needs gcc or cc on the PATH)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CC = shutil.which("gcc") or shutil.which("cc")


@pytest.mark.skipif(CC is None, reason="no C compiler on the PATH")
def test_sja1000_driver(tmp_path):
    exe = tmp_path / "test_sja1000"
    subprocess.run([CC, "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", str(ROOT / "firmware"), "-I", str(ROOT / "tests" / "c"),
                    str(ROOT / "firmware" / "sja1000.c"), str(ROOT / "tests" / "c" / "sja1000_mock.c"),
                    str(ROOT / "tests" / "c" / "test_sja1000.c"), "-o", str(exe)], check=True)
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout
    assert run.stdout.strip().endswith("0 failed")
