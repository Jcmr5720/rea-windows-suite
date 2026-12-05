import sys
import subprocess
import json
from pathlib import Path
import unittest
import urllib.request
import urllib.error
import time

class HttpTests(unittest.TestCase):
    def test_local_http_dashboard(self):
        path=Path(__file__).resolve().parents[1]/"apps"/"dashboard"/"monitor.py"
        process=subprocess.Popen([sys.executable,str(path),"--demo","--no-browser"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8")
        try:
            url=process.stdout.readline().strip().split("  |  ")[1]
            self.assertTrue(url.startswith("http://127.0.0.1:"))
            for _ in range(40):
                with urllib.request.urlopen(url+"api",timeout=3) as response:data=json.load(response)
                if not data["loading"]:break
                time.sleep(.1)
            self.assertEqual(data["mode"],"demo")
            self.assertEqual({c["id"] for c in data["clients"]},{"chatgpt","claude","codex"})
            with urllib.request.urlopen(url,timeout=3) as response:
                self.assertIn("REA Windows Suite",response.read().decode())
                self.assertEqual(response.headers.get("Cache-Control"),"no-store")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(url.split('/')[0]+"//"+url.split('/')[2]+"/api",timeout=3)
            self.assertEqual(e.exception.code,404)
            e.exception.close()
        finally:
            process.terminate();process.communicate(timeout=5)

if __name__=="__main__":unittest.main()
