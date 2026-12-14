import subprocess
from unittest import TestCase
from unittest.mock import patch
from arcloom.contracts import Tool, ToolSpec, ToolInvocation
from arcloom_isolation.container import ContainerExecutor


class ContainerContract(TestCase):
    def test_reject_mutable_and_restrict_container(self):
        with self.assertRaises(ValueError):
            ContainerExecutor({"demo":"app:latest"})
        runner = ContainerExecutor({"demo":"local/app@sha256:"+"a"*64})
        tool = Tool(ToolSpec("demo","",()),"1",lambda args, inv:{})
        value = subprocess.CompletedProcess([],0,b'{"ok":true}')
        with patch("arcloom_isolation.container._controlled", return_value=value) as command, patch("subprocess.run") as rm:
            self.assertTrue(runner.invoke(tool, {}, ToolInvocation("r",1,1))["ok"])
            args = command.call_args.args[0]
            self.assertTrue({"--network=none","--read-only","--pull=never","--cap-drop=ALL"} <= set(args))
            self.assertEqual(rm.call_args.args[0][-1], args[args.index("--name")+1])
