import subprocess
import sys

import pytest

from videobatch_fast.bounded_process import run_bounded


def run_code(code, **kwargs):
    return run_bounded([sys.executable, "-I", "-c", code], **kwargs)


def test_success():
    result = run_code("import sys; print('ok'); print('detail', file=sys.stderr)", timeout=5)
    assert result.returncode == 0
    assert result.stdout.strip() == "ok"
    assert result.stderr.strip() == "detail"


@pytest.mark.parametrize("fd", [1, 2])
def test_output_flood(fd):
    with pytest.raises(subprocess.SubprocessError, match="output limit"):
        run_code(f"import os\nwhile True: os.write({fd}, b'x'*4096)", timeout=5, output_limit=1024)


def test_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        run_code("import time; time.sleep(10)", timeout=0.5)


def test_memory_limit():
    result = run_code("bytearray(512*1024**2)", timeout=5, memory=128*1024**2)
    assert result.returncode != 0
    assert "MemoryError" in result.stderr


def test_cpu_limit():
    result = run_code("while True: pass", timeout=5, cpu=1)
    assert result.returncode < 0


def test_file_limit(tmp_path):
    target = tmp_path / "output"
    result = run_code(f"with open({str(target)!r}, 'wb') as stream:\n    stream.write(b'x'*8192)", timeout=5, filesize=4096)
    assert target.stat().st_size <= 4096
    assert result.returncode != 0
    assert "File too large" in result.stderr


def test_combined_output_limit():
    with pytest.raises(subprocess.SubprocessError, match="output limit"):
        run_code("import os; os.write(1,b'x'*600); os.write(2,b'y'*600)", timeout=5, output_limit=1024)
