"""Execute one approved import in a short-lived interpreter."""

from contextlib import redirect_stdout
from importlib import import_module
import json
import sys
import os
from arcloom import RunControl
from arcloom.control import activate, RunStopped
from arcloom.contracts import ToolFailure, ToolInvocation


def main():
    handler, arguments, invocation, limit = json.load(sys.stdin.buffer)
    module, function = handler.split(":")
    with redirect_stdout(sys.stderr):
        try:
            flag = os.environ.get("ARCLOOM_STOP_FILE")
            signal = RunControl(poll=lambda: "cancel" if flag and os.path.isfile(flag) else None)
            with activate(signal):
                signal.check()
                value = getattr(import_module(module), function)(arguments, ToolInvocation(**invocation))
            response = {"result": value}
        except RunStopped:
            response = {"failure": "worker_stopped"}
        except ToolFailure as error:
            response = {"failure": error.failure.code, "retryable": error.failure.retryable}
        body = json.dumps(response, allow_nan=False, ensure_ascii=False).encode()
    if len(body) > limit:
        body = b'{"failure":"reply_too_large"}'
    sys.stdout.buffer.write(body)


if __name__ == "__main__":
    main()
