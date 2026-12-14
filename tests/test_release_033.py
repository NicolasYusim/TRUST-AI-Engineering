"""Exercise the real adapter and its subprocesses, without a mocked timeout."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from trustlib.execution import TIMEOUT, TIMINGS, _run_adapter


class AdapterTimeoutTests(unittest.TestCase):
    def check_helper(self, keep_parent):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "helper.py").write_text("""
from pathlib import Path
import time
Path("started").touch()
time.sleep(1.8)
Path("late").touch()
""", encoding="utf-8")
            (root / "test_example.py").write_text(f"""
import subprocess, sys, time, unittest

class Example(unittest.TestCase):
    def test_spawn(self):
        subprocess.Popen([sys.executable, "helper.py"])
        if {keep_parent}:
            time.sleep(20)
""", encoding="utf-8")
            timeout = TIMEOUT.set(1)
            timings = TIMINGS.set([])
            try:
                data, errors = _run_adapter((sys.executable, "-m", "unittest", "test_example"), root)
                self.assertEqual({}, data)
                self.assertEqual(["evaluation command timed out after 1s"], errors)
                self.assertEqual("timeout", TIMINGS.get()[0]["status"])
            finally:
                TIMEOUT.reset(timeout)
                TIMINGS.reset(timings)
            started = root / "started"
            self.assertTrue(started.exists(), "helper did not start before timeout")
            time.sleep(max(0, started.stat().st_mtime + 2.2 - time.time()))
            self.assertFalse((root / "late").exists(), "helper continued after timeout")

    def test_timeout_stops_test_and_helper(self):
        self.check_helper(True)

    @unittest.skipUnless(os.name == "posix", "POSIX group survives its leader")
    def test_helper_holds_output_after_runner_exits(self):
        self.check_helper(False)
