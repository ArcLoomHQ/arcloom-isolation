from unittest import TestCase
from arcloom_isolation.container import ContainerExecutor


class CommandTests(TestCase):
    def test_commands_are_fixed_before_input(self):
        images = {"tool":"local/image@sha256:"+"0"*64}
        args = ["echo", "ok"]
        executor = ContainerExecutor(images, commands={"tool": args})
        args[1] = "changed"
        self.assertEqual(executor.commands["tool"], ("echo","ok"))
        for bad in ({"unknown":["a"]},{"tool":"command"},{"tool":[]},{"tool":["\0"]}):
            with self.assertRaises(ValueError):
                ContainerExecutor(images, commands=bad)
