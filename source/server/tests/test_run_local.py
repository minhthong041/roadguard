import os
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent


def test_prints_vietnamese_when_output_is_redirected():
    """Windows dùng cp1252 khi output vào file hoặc chạy nền, không in được tiếng Việt."""
    env = os.environ | {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    r = subprocess.run([sys.executable, "run_local.py", "--help"], cwd=SERVER, env=env, capture_output=True)
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    assert "thiết bị" in r.stdout.decode("utf-8")
