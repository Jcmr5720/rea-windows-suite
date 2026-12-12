import json
import hashlib
import tempfile
import unittest
from pathlib import Path
import monitor

class Tests(unittest.TestCase):
    def test_async_signals_and_cached_age(self):
        from unittest.mock import patch
        raw=dict(operation_id="demo",operation="open_binary",status="running",started_at=1000,
                 progress=dict(sequence=12,updated_at=1050,message="private"),
                 heartbeat_at=1399,worker_health=dict(heartbeat_at=1398,active_processes=4,path="private"),
                 stall_detection=dict(idle_window_ms=240000,suspected=False),timeout_seconds=10,
                 error="rea_provider_inactive_private")
        with patch("monitor.time.time",return_value=1400):
            op=monitor.normalize_operation(raw)
        self.assertEqual((op["elapsed_seconds"],op["age_seconds"],op["heartbeat_seconds"],op["worker_seconds"]),(400,350,1,2))
        self.assertEqual((op["step"],op["worker_count"],op["idle_window_ms"],op["timeout_seconds"]),(12,4,240000,10))
        self.assertEqual(op["error"],"rea_provider_inactive")
        self.assertNotIn("private",json.dumps(op))
        with patch("monitor.time.time",return_value=1420):
            self.assertEqual(monitor.operation_ages(op)["worker_seconds"],22)

    def test_missing_and_untrusted_signals(self):
        op=monitor.normalize_operation(dict(operation_id="x",operation="open_binary",heartbeat_at=1000,
            worker_health=[],progress=None,stall_detection=dict(suspected="false",idle_window_ms=-1),
            timeout_seconds=True,phase="cleanup_unconfirmed_gate_retained"))
        self.assertFalse(op["stall_suspected"])
        self.assertEqual(op["cleanup"],"unconfirmed")
        for field in ("age_seconds","worker_seconds","timeout_seconds","idle_window_ms"):
            self.assertIsNone(op[field])

    def test_connections(self):
        data=monitor.parse_socket_lines("  TCP  127.0.0.1:8000  0.0.0.0:0  LISTENING  10\nTCP [::1]:90 [::1]:100 ESTABLECIDO 20\nUDP 0.0.0.0:44 *:* 30\n")
        self.assertEqual([(r["state"],r["pid"]) for r in data],[("LISTENING",10),("ESTABLISHED",20),("BOUND",30)])
    def test_process_links(self):
        rows=[dict(pid=11,ppid=5,name="node.exe",rea_hint=True,engine_hint=True),dict(pid=12,ppid=11,name="cloudflared.exe",tunnel_hint=True),dict(pid=13,ppid=100,name="ssh.exe",tunnel_hint=True)]
        out=monitor.classify(rows,{})
        self.assertTrue(next(p for p in out if p["pid"]==12)["linked"])
        self.assertFalse(next(p for p in out if p["pid"]==13)["linked"])
    def test_orphan_worker_candidate_is_only_observed(self):
        rows=[dict(pid=10,ppid=0,name="node.exe",rea_hint=True,client_hint="chatgpt"),
              dict(pid=11,ppid=10,name="node.exe",rea_hint=True,worker_hint=True),
              dict(pid=12,ppid=99,name="java.exe",rea_hint=True,worker_hint=True)]
        out=monitor.classify(rows,{})
        self.assertFalse(next(p for p in out if p["pid"]==11)["orphan_candidate"])
        self.assertTrue(next(p for p in out if p["pid"]==12)["orphan_candidate"])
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
            self.assertEqual(monitor.safe_error("worker_job_assignment_timeout"),"worker_job_assignment_timeout")
            self.assertEqual(monitor.safe_error("worker_job_cleanup_unconfirmed"),"worker_job_cleanup_unconfirmed")
            p2=Path(t)/"status.json";p2.write_text('{"gate":{"state":"free"}}')
            cfg["status_file"]=str(p2)
            self.assertEqual(monitor.gate_from(cfg,rows,journal)["kind"],"confirmed")
    def test_daemon_identity_requires_exact_script(self):
        expected=r"C:\REA Windows\rea_persistent_daemon.cjs"
        self.assertEqual(monitor.node_script_identity('"C:\\Program Files\\node.exe" "'+expected+'"',"node.exe",expected),(True,True,""))
        self.assertEqual(monitor.node_script_identity('node.exe "'+expected+'.bak"',"node.exe",expected),(False,False,""))
        self.assertEqual(monitor.node_script_identity('node.exe other.js "'+expected+'"',"node.exe",expected),(False,False,""))
        self.assertEqual(monitor.node_script_identity(r'node.exe "C:\chatgpt\rea_proxy.cjs" claude "C:\chatgpt\config.json"',"node.exe",expected),(False,False,"claude"))
    def test_invalid_config_and_nonfinite_operation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config.json";p.write_text('{"refresh_seconds":null}')
            with self.assertRaises(ValueError):monitor.load_config(p)
            p.write_text('{"pinned_rea_pids":["wrong"]}')
            with self.assertRaises(ValueError):monitor.load_config(p)
            p.write_text('{"schema_version":1,"clients":{"chatgpt":{"enabled":false},"claude":{"enabled":true}}}')
            old=monitor.load_config(p)
            self.assertIn("codex",old["clients"])
            self.assertFalse(old["clients"]["chatgpt"]["enabled"])
        op=monitor.normalize_operation({"operation":"open_binary","operation_id":"x","duration_ms":float("nan"),"started_at":float("inf")})
        self.assertIsNone(op["duration_ms"]);self.assertIsNone(op["started_at"])
        json.dumps(op,allow_nan=False)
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
        self.assertGreater(len(s["history"]),1)
        self.assertEqual({c["id"]:c["processes"] for c in s["clients"]},{"chatgpt":3,"claude":2,"codex":0})

if __name__=="__main__":unittest.main()
