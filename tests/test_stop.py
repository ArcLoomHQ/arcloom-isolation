import sys
import tempfile
from threading import Timer
import unittest
from arcloom import RunControl
from arcloom.control import RunStopped
from arcloom_isolation import _controlled, ProcessExecutor


class StopTests(unittest.TestCase):
    def test_stop_real_long_lived_process(self):
        signal = RunControl()
        timer = Timer(0.25, signal.cancel)
        timer.start()
        try:
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaisesRegex(RunStopped, "cancelled"):
                    _controlled([sys.executable, "-I", "-c", "import time; time.sleep(12)"],
                                b"{}", folder, None, 10, signal)
        finally:
            timer.cancel()

    def test_untrusted_is_not_isolated_by_python_alone(self):
        with self.assertRaises(PermissionError):
            ProcessExecutor({}, trusted=False)
