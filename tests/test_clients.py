import json
import socketserver
import threading
import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
import rea_clients
import monitor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"setup"))
import configure

class ClientTests(unittest.TestCase):
    def test_identity(self):
        cfg=monitor.load_config()
        self.assertEqual(rea_clients.inv_hash("chatgpt"),"60965168ce762e94")
        self.assertEqual(rea_clients.journal_client(cfg,{"context":{"investigation_key_hash":rea_clients.inv_hash("claude")}},Path("other.json")),"claude")
        self.assertEqual(rea_clients.journal_client(cfg,{},Path("unknown.json")),"unknown")
    def test_proxy_processes(self):
        rows=[dict(pid=1,ppid=0,name="codex.exe",codex_parent=True),dict(pid=2,ppid=1,name="node.exe",rea_hint=True,proxy_hint=True,client_hint="codex"),dict(pid=3,ppid=2,name="java.exe",engine_hint=True),dict(pid=4,ppid=0,name="node.exe",rea_hint=True,daemon_hint=True,client_hint="chatgpt")]
        a=monitor.classify(rows,{})
        self.assertEqual({p["pid"]:p["client"] for p in a},{2:"codex",3:"codex",4:"chatgpt"})
    def test_authenticated_monitor_read_only(self):
        calls=[]
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                raw=self.rfile.readline()
                if raw.startswith(b"{"):
                    message=json.loads(raw);calls.append("status")
                    self.assertion(message["hello"]=="fixture-auth")
                    self.wfile.write(b'{"ok":true,"pid":100,"pending":2}\n')
                else:
                    self.assertion(raw==b"fixture-auth\n")
                    message=json.loads(self.rfile.readline());calls.append(message["params"]["name"])
                    self.assertion(message["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"]==rea_clients.MCP_PROTOCOL)
                    data={"gate":{"busy":True,"state":"held","holder":{"owner":"claude","operation":"open_binary"}},"operations":[{"operation_id":"fixture","status":"running","operation":"open_binary"}]}
                    self.wfile.write((json.dumps({"jsonrpc":"2.0","id":message["id"],"result":{"content":[{"type":"text","text":json.dumps(data)}]}})+"\n").encode())
            def assertion(self,value):
                if not value:raise AssertionError()
        with socketserver.TCPServer(("127.0.0.1",0),Handler) as server, tempfile.TemporaryDirectory() as tmp:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                token=Path(tmp)/"fixture.token";token.write_text("fixture-auth")
                port=server.server_address[1]
                cfg={"clients":{"chatgpt":{"daemon_port":port,"token_file":str(token)}}}
                processes=[{"pid":100,"daemon_hint":True,"daemon_verified_path":True,"client":"chatgpt","linked":True}]
                sockets=[{"protocol":"TCP","state":"LISTENING","local":f"127.0.0.1:{port}","pid":100}]
                result=rea_clients.probe_chatgpt(cfg,processes,sockets)
                self.assertEqual(calls,["status","rea_analysis_list"])
                self.assertEqual(result["gate"]["owner"],"claude")
                self.assertEqual(result["pending"],2)
                self.assertNotIn("fixture-auth",json.dumps(result))
                calls.clear()
                processes[0]["daemon_verified_path"]=False
                self.assertEqual(rea_clients.probe_chatgpt(cfg,processes,sockets)["status"],"no verificado")
                self.assertEqual(calls,[])
            finally:server.shutdown();thread.join()
    def test_events_redacted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.jsonl"
            rows=[{"client":"claude","type":"response","tool":"rea_analysis_start","timestamp":"2026-01-01T00:00:00Z","status":"completed","arguments":"private","result":"private","duration_ms":12},
                  {"client":"codex","type":"catalog","timestamp":"2026-01-01T00:00:01Z","catalog_tools":317,"catalog_pages":4,"catalog_sha256":"a"*64,"catalog_complete":True,"tool_names":["private-name"],"protocol_version":"2026-07-28"}]
            p.write_text("".join(json.dumps(row)+"\n" for row in rows))
            rows=rea_clients.read_events({"event_dir":d})
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["catalog_tools"],317)
            self.assertNotIn("private",json.dumps(rows))
    def test_config_and_no_duplicate_claude(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);runtime=root/"runtime";runtime.mkdir()
            (runtime/"rea_mcp_mux.cjs").write_text("//fixture")
            node=root/"node.exe";node.write_text("fixture")
            token=root/"local.token";token.write_text("fixture-auth")
            conf=configure.build_config(str(runtime),str(node),str(token),49377)
            self.assertNotIn("fixture-auth",json.dumps(conf))
            conf["clients"]["chatgpt"]["enabled"]=False
            conf["clients"]["chatgpt"]["investigation_keys"]=["custom"]
            updated=configure.build_config(str(runtime),str(node),str(token),49377,old=conf)
            self.assertFalse(updated["clients"]["chatgpt"]["enabled"])
            self.assertEqual(updated["clients"]["chatgpt"]["investigation_keys"],["custom"])
            self.assertEqual(configure.client_entry(updated,root/"config.json","codex")["args"][1],"codex")
            self.assertIn("[mcp_servers.rea_windows_suite]",configure.codex_toml(updated,root/"config.json"))
            config_path=root/"config.json";configure.atomic_json(config_path,conf)
            dest=root/"claude.json"
            configure.atomic_json(dest,{"mcpServers":{"rea-existing":{"command":"node","args":[]}},"unrelated":True})
            with self.assertRaises(ValueError):configure.apply_claude(conf,config_path,dest,"rea-new")
            configure.apply_claude(conf,config_path,dest,"rea-existing",True)
            new=configure.read(dest)
            self.assertTrue(new["unrelated"])
            self.assertEqual(list(new["mcpServers"]),["rea-existing"])
            self.assertEqual(len(list(root.glob("claude.json.rea-backup-*"))),1)



class EventCacheTests(unittest.TestCase):
    def test_cache_reuses_only_unchanged_sanitized_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "events.jsonl"
            config = {"event_dir": tmp}
            cache = {}
            line = json.dumps(dict(client="codex", type="request", tool="alpha", arguments="private")) + "\n"
            file.write_text(line)
            initial = rea_clients.read_events(config, cache=cache)
            self.assertEqual(len(initial), 1)
            self.assertNotIn("private", repr(cache))
            with patch.object(Path, "open", side_effect=AssertionError("unexpected read")):
                self.assertEqual(initial, rea_clients.read_events(config, cache=cache))
            file.write_text(line * 2)
            self.assertEqual(len(rea_clients.read_events(config, cache=cache)), 2)
            file.unlink()
            self.assertEqual(rea_clients.read_events(config, cache=cache), [])
            self.assertFalse(cache)

if __name__=="__main__":unittest.main()
