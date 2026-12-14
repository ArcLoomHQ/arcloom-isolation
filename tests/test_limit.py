import sys
from unittest import TestCase

from arcloom import RunControl
from arcloom.contracts import ToolFailure
from arcloom_isolation import _controlled


class Limits(TestCase):
    def test_refuse_large_response(self):
        command = [sys.executable, "-I", "-c", "print('x' * 500000)"]
        with self.assertRaisesRegex(ToolFailure, "reply_too_large"):
            _controlled(command, b"", None, None, 5, RunControl(), 1024)
