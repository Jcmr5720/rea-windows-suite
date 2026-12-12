import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "setup"))
import discover
import supervise


class OperationsTests(unittest.TestCase):
    def test_selection(self):
        first = {"tools": [{"name": "alpha", "description": "private"}], "nextCursor": "private"}
        last = {"tools": [{"name": "beta", "description": "alpha"}]}
        raw = json.dumps([{"result": first}, last]).encode()
        result = discover.select(raw, "alpha", limit=1)
        self.assertEqual(result, {"total": 2, "items": ["alpha"], "next_offset": 1})
        self.assertEqual(discover.select(raw, "alpha", 1, 1, True)["items"], last["tools"])
        for data in [first, [first, first, last], {"tools": [{"name": "x"}]*2}, {"tools": [{"name": "x\n"}]}]:
            with self.assertRaises(ValueError):
                discover.select(json.dumps(data).encode())

    def test_retry_limit(self):
        self.assertEqual([supervise.delay(i) for i in range(1,6)], [2,5,15,60,None])

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_supervisor(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, LOCALAPPDATA=tmp)
            command = [sys.executable, str(ROOT / "setup/supervise.py"), "--demo", "--no-browser"]
            log = Path(tmp) / "REA-Windows-Suite/monitor/supervisor.log"
            proc = subprocess.Popen(command, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                for _ in range(100):
                    if log.exists() and "started pid=" in log.read_text():
                        break
                    time.sleep(.1)
                self.assertIn("started pid=", log.read_text())
                self.assertEqual(subprocess.run(command, env=env, timeout=5).returncode, 1)
            finally:
                subprocess.run(command + ["--stop"], env=env, timeout=5, check=True)
                self.assertEqual(proc.wait(timeout=12), 0)
            self.assertNotIn("http", log.read_text())
            self.assertIn("stopped", log.read_text())
