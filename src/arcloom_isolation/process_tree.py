"""Supervise descendants of a trusted tool. The worker reads stdin only after attachment."""

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from arcloom.contracts import ToolFailure


def _windows_job(process):
    import ctypes
    from ctypes import wintypes

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    api.CreateJobObjectW.restype = wintypes.HANDLE
    api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    api.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    job = api.CreateJobObjectW(None, None)
    if not job:
        raise ToolFailure("process_group_unavailable")
    # Popen owns this exact process handle. Never reopen a potentially recycled PID.
    if not api.AssignProcessToJobObject(job, int(process._handle)):
        api.CloseHandle(job)
        if process.poll() is not None:
            return lambda: None
        raise ToolFailure("process_group_unavailable")

    def finish():
        try:
            if not api.TerminateJobObject(job, 1):
                raise ToolFailure("process_group_cleanup_failed")
        finally:
            api.CloseHandle(job)

    return finish


def _posix_group(process):
    import signal

    def finish():
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    return finish


@contextmanager
def managed(argv, folder, env):
    """Keep ownership until all pipe endpoints are closed, even on exceptions."""
    with TemporaryDirectory(prefix="arcloom-stop-") as tmp:
        flag = Path(tmp) / "stop"
        environment = dict(os.environ if env is None else env, ARCLOOM_STOP_FILE=str(flag))
        with subprocess.Popen(argv, cwd=folder, env=environment, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=os.name != "nt") as process:
            try:
                close_group = _windows_job(process) if os.name == "nt" else _posix_group(process)
            except BaseException:
                process.kill()
                process.wait()
                raise
            stopped = False

            def stop():
                nonlocal stopped
                if stopped:
                    return
                stopped = True
                try:
                    if process.poll() is None:
                        flag.touch()
                        try:
                            process.wait(timeout=0.3)
                        except subprocess.TimeoutExpired:
                            pass
                finally:
                    try:
                        close_group()
                    finally:
                        if process.poll() is None:
                            process.kill()
                        process.wait()

            try:
                yield process, stop
            finally:
                stop()
