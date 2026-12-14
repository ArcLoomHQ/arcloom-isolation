"""Optional local OCI runner for administrator-reviewed images with a JSON stdin/stdout contract."""

from dataclasses import asdict
import json
import math
import re
import subprocess
from uuid import uuid4

from arcloom import RunControl, current_control
from arcloom.contracts import ToolFailure
from . import _controlled


class ContainerExecutor:
    """No host filesystem mounts or inherited container credentials. Pulls are disabled."""

    name = "container@1"

    def __init__(self, images, *, timeout=10, max_bytes=65536, memory_mb=256, commands=None):
        if not isinstance(images, dict) or not images or not all(
                isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9./:_-]*@sha256:[a-f0-9]{64}", value)
                for value in images.values()):
            raise ValueError("Use explicitly approved immutable image references")
        if (type(timeout) not in (int,float) or not math.isfinite(timeout) or timeout <= 0
                or type(max_bytes) is not int or max_bytes < 64 or type(memory_mb) is not int or memory_mb < 16):
            raise ValueError("Invalid resource limit")
        commands = {} if commands is None else commands
        if (not isinstance(commands, dict) or set(commands) - set(images)
                or not all(isinstance(parts, (list, tuple)) and parts
                           and all(isinstance(word, str) and "\0" not in word for word in parts)
                           for parts in commands.values())):
            raise ValueError("Commands must be fixed argument lists for approved tools")
        self.commands = {name: tuple(parts) for name, parts in commands.items()}
        self.images, self.timeout = dict(images), timeout
        self.max_bytes, self.memory_mb = max_bytes, memory_mb

    def invoke(self, tool, arguments, invocation):
        image = self.images.get(tool.spec.name)
        if not image:
            raise ToolFailure("unapproved_handler")
        body = json.dumps({"arguments":arguments,"invocation":asdict(invocation)}, allow_nan=False).encode()
        if len(body) > self.max_bytes:
            raise ToolFailure("request_too_large")
        name = "arcloom-" + uuid4().hex
        args = ["docker","run","--rm","--pull=never","--name",name,"--label=org.arcloom.run="+name,
                "--network=none",
                "--read-only","--cap-drop=ALL","--security-opt=no-new-privileges",
                "--pids-limit=32","--cpus=1","--memory=" + str(self.memory_mb) + "m",
                "--memory-swap=" + str(self.memory_mb) + "m", "--user=65534:65534",
                "--tmpfs=/tmp:rw,noexec,nosuid,size=16m","-i",image,*self.commands.get(tool.spec.name, ())]
        signal = current_control() or RunControl()
        try:
            try:
                result = _controlled(args, body, None, None, self.timeout, signal, self.max_bytes)
            finally:
                subprocess.run(["docker", "rm", "-f", name], timeout=5, capture_output=True, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ToolFailure("container_unavailable") from exc
        if result.returncode or len(result.stdout) > self.max_bytes:
            raise ToolFailure("container_failed")
        try:
            value = json.loads(result.stdout)
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except ValueError as exc:
            raise ToolFailure("invalid_process_reply") from exc
