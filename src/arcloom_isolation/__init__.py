"""Isolate failures of trusted handlers using a fresh Python interpreter per attempt."""

from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic

from arcloom import current_control

from arcloom.contracts import ToolFailure


class ProcessExecutor:
    """Only explicitly approved, installed top-level handlers can cross this boundary."""

    name = "process@1"

    def __init__(self, handlers, timeout=10, max_bytes=65536, *, trusted=True):
        if trusted is not True:
            raise PermissionError("A system sandbox is required for untrusted workloads")
        if not isinstance(handlers, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v.count(":") == 1 for k, v in handlers.items()
        ):
            raise ValueError("Expected a mapping of tool names to module:function")
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a positive finite timeout")
        if type(max_bytes) is not int or max_bytes < 64:
            raise ValueError("Expected at least 64 bytes")
        self.handlers = dict(handlers)
        self.timeout = timeout
        self.max_bytes = max_bytes

    def invoke(self, tool, arguments, invocation):
        handler = self.handlers.get(tool.spec.name)
        actual = f"{getattr(tool.execute, '__module__', '')}:{getattr(tool.execute, '__qualname__', '')}"
        if not handler or handler != actual or "." in handler.split(":")[1]:
            raise ToolFailure("unapproved_handler")
        body = json.dumps([handler, arguments, asdict(invocation), self.max_bytes],
                          allow_nan=False, ensure_ascii=False).encode()
        if len(body) > self.max_bytes:
            raise ToolFailure("request_too_large")
        environment = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        worker = Path(__file__).with_name("worker.py").resolve()
        with tempfile.TemporaryDirectory() as folder:
            environment.update(TEMP=folder, TMP=folder, TMPDIR=folder)
            argv = [sys.executable, "-I", "-B", str(worker)]
            signal = current_control()
            try:
                if signal is None:
                    result = subprocess.run(argv, input=body, cwd=folder, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, timeout=self.timeout, env=environment)
                else:
                    signal.check()
                    result = _controlled(argv, body, folder, environment, self.timeout, signal, self.max_bytes)
            except subprocess.TimeoutExpired as error:
                raise ToolFailure("process_timeout") from error
        if result.returncode or len(result.stdout) > self.max_bytes:
            raise ToolFailure("process_failed")
        try:
            message = json.loads(result.stdout)
            if "failure" in message:
                raise ToolFailure(message["failure"], retryable=message.get("retryable", False))
            if not isinstance(message["result"], dict):
                raise TypeError()
            return message["result"]
        except (KeyError, TypeError, ValueError) as error:
            raise ToolFailure("invalid_process_reply") from error


def _controlled(argv, body, folder, env, timeout, signal, limit=65536):
    """Keep a single child and stop reading at the configured output bound."""
    expires = monotonic() + timeout
    output = bytearray()
    received = Event()
    with subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        def collect():
            try:
                output.extend(process.stdout.read(limit + 1))
            finally:
                received.set()

        def send():
            try:
                with process.stdin:
                    process.stdin.write(body)
            except (BrokenPipeError, OSError):
                pass

        reader = Thread(target=collect, daemon=True)
        writer = Thread(target=send, daemon=True)
        reader.start()
        writer.start()
        try:
            while True:
                signal.check()
                remaining = signal.remaining(expires - monotonic())
                if remaining <= 0:
                    signal.check()
                    raise ToolFailure("process_timeout")
                if received.wait(min(remaining, 0.05)):
                    if len(output) > limit:
                        raise ToolFailure("reply_too_large")
                    try:
                        code = process.wait(timeout=min(remaining, 0.05))
                        return subprocess.CompletedProcess(argv, code, bytes(output))
                    except subprocess.TimeoutExpired:
                        continue
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=0.3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            writer.join(1)
            reader.join(1)
