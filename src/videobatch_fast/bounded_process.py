"""Resource-bounded local media subprocesses (Linux)."""
from __future__ import annotations

import os
import selectors
import signal
import subprocess
import sys
import time

_WORKER = """
import os, resource, sys
memory, cpu, filesize = map(int, sys.argv[1:4])
resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
resource.setrlimit(resource.RLIMIT_FSIZE, (filesize, filesize))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
os.execvp(sys.argv[4], sys.argv[4:])
"""


def run_bounded(command: list[str], *, timeout: float,
                memory: int = 1024**3, cpu: int = 20,
                filesize: int = 64 * 1024**2,
                output_limit: int = 1024**2) -> subprocess.CompletedProcess[str]:
    """Bound combined captured output and child address space, not aggregate RSS."""
    with subprocess.Popen(
        [sys.executable, "-I", "-c", _WORKER, str(memory), str(cpu),
         str(filesize), *command],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, start_new_session=True,
    ) as process:
        deadline = time.monotonic() + timeout
        buffers = [bytearray(), bytearray()]
        try:
            assert process.stdout is not None and process.stderr is not None
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ, 0)
                selector.register(process.stderr, selectors.EVENT_READ, 1)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not (events := selector.select(remaining)):
                        raise subprocess.TimeoutExpired(command, timeout)
                    for key, _ in events:
                        available = output_limit - sum(map(len, buffers))
                        chunk = os.read(key.fd, min(65536, available + 1))
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        if len(chunk) > available:
                            raise subprocess.SubprocessError("Media output limit exceeded")
                        buffers[key.data].extend(chunk)
            while True:
                status = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if status is not None:
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                time.sleep(min(0.01, remaining))
            # Keep the leader unreaped until its group has been terminated.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            code = process.wait()
            return subprocess.CompletedProcess(
                command, code, buffers[0].decode("utf-8", errors="replace"),
                buffers[1].decode("utf-8", errors="replace"))
        finally:
            if process.returncode is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
