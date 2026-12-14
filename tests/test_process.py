import unittest
from unittest.mock import patch
import subprocess

from arcloom.contracts import Tool, ToolFailure, ToolInvocation, ToolSpec
from arcloom_isolation import ProcessExecutor


def check(args, invocation):
    return args


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.executor = ProcessExecutor({"check": __name__ + ":check"}, max_bytes=512)
        self.tool = Tool(ToolSpec("check", "test", ()), "1", check)
        self.invocation = ToolInvocation("test", 1, 1)

    def test_fail_closed_before_spawn(self):
        with patch("arcloom_isolation._controlled") as run:
            with self.assertRaisesRegex(ToolFailure, "unapproved_handler"):
                ProcessExecutor({}).invoke(self.tool, {}, self.invocation)
            with self.assertRaisesRegex(ToolFailure, "request_too_large"):
                self.executor.invoke(self.tool, {"body": "x" * 600}, self.invocation)
            run.assert_not_called()

    def test_clean_environment_and_bounded_attempt(self):
        with patch("arcloom_isolation._controlled", return_value=subprocess.CompletedProcess([], 0, b'{"result":{"ok":1}}')) as run:
            self.assertEqual(self.executor.invoke(self.tool, {}, self.invocation), {"ok": 1})
            self.assertNotIn("PATH", run.call_args.args[3])
            self.assertEqual(run.call_args.args[4], 10)
        with patch("arcloom_isolation._controlled", side_effect=subprocess.TimeoutExpired([], 1)):
            with self.assertRaisesRegex(ToolFailure, "process_timeout"):
                self.executor.invoke(self.tool, {}, self.invocation)
