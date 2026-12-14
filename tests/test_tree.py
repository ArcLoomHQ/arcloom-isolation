import sys
import tempfile
import time
import unittest
from pathlib import Path

from arcloom import RunControl
from arcloom.control import RunStopped
from arcloom_isolation import _controlled


CHILD = """
import os, subprocess, sys, time
from pathlib import Path
sys.stdin.buffer.read()
subprocess.Popen([sys.executable, "-I", "-c",
    "from pathlib import Path; import time; Path('started').touch(); time.sleep(0.7); Path('late').touch()"])
while not Path(os.environ['ARCLOOM_STOP_FILE']).exists():
    time.sleep(0.01)
Path("ack").touch()
print("partial")
time.sleep(5)
"""


class Tree(unittest.TestCase):
    def test_notify_then_reap_owned_descendants(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            control = RunControl(poll=lambda: "cancel" if (root / "started").exists() else None)
            with self.assertRaisesRegex(RunStopped, "cancelled"):
                _controlled([sys.executable, "-I", "-c", CHILD], b"{}", folder, None, 10, control)
            self.assertTrue((root / "ack").exists())
            time.sleep(0.8)
            self.assertFalse((root / "late").exists())
        self.assertFalse(root.exists())
