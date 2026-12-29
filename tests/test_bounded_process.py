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


@pytest.mark.parametrize("timeout_case", [False, True])
def test_descendant_cleanup(tmp_path, timeout_case):
    import time
    from pathlib import Path
    pidfile = tmp_path / "child.pid"
    code = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], "
        "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        + f"open({str(pidfile)!r}, 'w').write(str(child.pid))\n"
        + ("time.sleep(30)\n" if timeout_case else "")
    )
    if timeout_case:
        with pytest.raises(subprocess.TimeoutExpired):
            run_code(code, timeout=2)
    else:
        assert run_code(code, timeout=5).returncode == 0
    pid = int(pidfile.read_text())
    status = Path(f"/proc/{pid}/stat")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        try:
            state = status.read_text().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            return
        if state == "Z":
            return  # Terminated; reaping belongs to the adopting parent.
        time.sleep(0.02)
    pytest.fail("Descendant still running after controller exit")
