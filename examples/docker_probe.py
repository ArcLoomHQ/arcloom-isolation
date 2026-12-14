"""Run a pinned local Python image. Nothing is pulled or mounted, no host business data is read."""

import json
import os
import subprocess
from threading import Timer

from arcloom import Profile, RunControl
from arcloom.contracts import Reply, Task, Tool, ToolCall, ToolSpec
from arcloom_isolation.container import ContainerExecutor

IMAGE = "python@sha256:6c4dd321d176d61ea848dc8c73a4f7dbae8f70e0ee48bb411ea2f045b599fa8e"
CHECK = """
import json, os, sys, time, socket, pathlib, tempfile
payload = json.load(sys.stdin)
if sys.argv[1] == "sleep":
    time.sleep(40)
base = pathlib.Path("/sys/fs/cgroup")
with tempfile.NamedTemporaryFile(dir="/tmp") as test:
    test.write(b"allowed")
quota, period = (base / "cpu.max").read_text().split()
print(json.dumps({
    "uid": os.getuid(),
    "interfaces": sorted(name for _, name in socket.if_nameindex()),
    "readonly": bool(os.statvfs("/").f_flag & os.ST_RDONLY),
    "secret_inherited": "ARCLOOM_PROBE_MARKER" in os.environ,
    "memory": int((base / "memory.max").read_text()),
    "pids": int((base / "pids.max").read_text()),
    "cpus": int(quota) / int(period),
    "step": payload["invocation"]["step"],
}))
"""


class Probe:
    name = "probe@1"

    def step(self, run, stage):
        observation = run.call_tool(ToolCall("check", {}))
        if observation.failure:
            return Reply(observation.failure.code, "failed")
        return Reply(json.dumps(observation.result))


def host(mode, timeout):
    runner = ContainerExecutor({"check": IMAGE}, commands={"check":["python","-I","-B","-c",CHECK,mode]},
                               timeout=timeout, memory_mb=128)
    tool = Tool(ToolSpec("check","probe",()),"1",lambda args, inv: {"host":True}, effect="read")
    return Profile("probe", strategy=Probe(), tools=(tool,), executor=runner).build()


def names():
    result = subprocess.check_output(["docker","ps","-a","--filter","label=org.arcloom.run",
                                      "--format","{{.Names}}"], text=True)
    return set(result.splitlines())


if __name__ == "__main__":
    subprocess.run(["docker","image","inspect",IMAGE], check=True, stdout=subprocess.DEVNULL)
    before = names()
    os.environ["ARCLOOM_PROBE_MARKER"] = "synthetic"
    task = Task("test", "check")
    data = json.loads(host("probe", 25).run(task).answer)
    print(data)
    assert data["uid"] == 65534 and data["readonly"] and not data["secret_inherited"]
    assert data["interfaces"] == ["lo"] and data["memory"] == 134217728
    assert data["pids"] == 32 and data["cpus"] == 1
    signal = RunControl()
    timer = Timer(2.5, signal.cancel)
    timer.start()
    try:
        stopped = host("sleep", 20).run(task, control=signal)
    finally:
        timer.cancel()
    timed = host("sleep", 2.5).run(task)
    remaining = names() - before
    print(stopped.status, timed.answer, len(remaining))
    assert stopped.status == "cancelled" and timed.answer == "process_timeout" and not remaining
