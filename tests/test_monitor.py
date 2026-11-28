import json
import hashlib
import tempfile
import unittest
from pathlib import Path
import monitor

class Tests(unittest.TestCase):
    def test_connections(self):
        data=monitor.parse_socket_lines("  TCP  127.0.0.1:8000  0.0.0.0:0  LISTENING  10\nTCP [::1]:90 [::1]:100 ESTABLECIDO 20\nUDP 0.0.0.0:44 *:* 30\n")
        self.assertEqual([(r["state"],r["pid"]) for r in data],[("LISTENING",10),("ESTABLISHED",20),("BOUND",30)])
    def test_process_links(self):
        rows=[dict(pid=11,ppid=5,name="node.exe",rea_hint=True,engine_hint=True),dict(pid=12,ppid=11,name="cloudflared.exe",tunnel_hint=True),dict(pid=13,ppid=100,name="ssh.exe",tunnel_hint=True)]
        out=monitor.classify(rows,{})
        self.assertTrue(next(p for p in out if p["pid"]==12)["linked"])
        self.assertFalse(next(p for p in out if p["pid"]==13)["linked"])
    def test_journal_and_gate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"ops.json"
            p.write_text(json.dumps({"operations":[{"operation_id":"abc","operation":"open_binary","status":"running","phase":"cleanup_unconfirmed_gate_retained","error":"worker_job_assignment_failed","target":{"path":"C:\\\\secret\\\\find.exe"},"result":"secret-token"}]}),encoding="utf-8")
            cfg={"store_dirs":[str(p)],"journal_max_megabytes":1,"status_file":""}
            rows,journal=monitor.get_journals(cfg)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["target"],"find.exe")
            self.assertNotIn("secret",json.dumps(rows))
            gate=monitor.gate_from(cfg,rows,journal)
            self.assertEqual(gate["state"],"retención registrada")
            self.assertEqual(gate["kind"],"inferred")
            p2=Path(t)/"status.json";p2.write_text('{"gate":{"state":"free"}}')
            cfg["status_file"]=str(p2)
            self.assertEqual(monitor.gate_from(cfg,rows,journal)["kind"],"confirmed")
    def test_native_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); names=("ProcessCollector.exe","net_probe.exe")
            for n in names:(root/n).write_bytes(b"MZ"+n.encode())
            (root/"manifest.json").write_text(json.dumps({n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names}))
            self.assertEqual(set(monitor.bundled_collectors(root)),set(names))
            (root/names[0]).write_bytes(b"modified")
            self.assertEqual(set(monitor.bundled_collectors(root)),{names[1]})
    def test_demo(self):
        s=monitor.Monitor(monitor.load_config(),True).snapshot()
        self.assertEqual(s["mode"],"demo")
        self.assertEqual(s["metrics"]["tunnels"],1)
        self.assertEqual(s["metrics"]["established"],1)
        self.assertEqual(s["metrics"]["active"],1)

if __name__=="__main__":unittest.main()
