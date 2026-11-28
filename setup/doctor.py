"""Local diagnostic: no launches, no resets, no modifications."""
import argparse
from pathlib import Path
import sys
import shutil
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps"/"dashboard"))
import monitor
import rea_clients

def main():
    p=argparse.ArgumentParser();p.add_argument("--config");a=p.parse_args()
    try:config=monitor.load_config(a.config)
    except ValueError:print("Configuración inválida.");return 2
    runtime=config.get("runtime",{})
    checks=[("Python",sys.version_info>=(3,9)),("Node.js configurado",bool(runtime.get("node_path")) and Path(runtime["node_path"]).is_file()),
            ("Mux autorizado",bool(runtime.get("mux_path")) and Path(runtime["mux_path"]).is_file()),
            ("Daemon ChatGPT",bool(runtime.get("runtime_dir")) and (Path(runtime["runtime_dir"])/"rea_persistent_daemon.cjs").is_file()),
            ("Archivo de autenticación ChatGPT",bool(config.get("clients",{}).get("chatgpt",{}).get("token_file")) and rea_clients.expand(config["clients"]["chatgpt"]["token_file"]).is_file()),
            ("Proxy Claude", (monitor.ROOT/"core"/"transport"/"rea_proxy.cjs").is_file()),
            ("Colector Rust disponible (opcional)","net_probe.exe" in monitor.bundled_collectors() or bool(shutil.which("rustc"))),
            ("Windows",os.name=="nt")]
    for name,ok in checks: print(("[OK] " if ok else "[PENDIENTE] ")+name)
    if os.name=="nt":
        # Use PowerShell/netstat fallback only, no compilations in diagnostic.
        collector=monitor.Collectors.__new__(monitor.Collectors)
        collector.exe=collector.rust=None;collector.notes=[]
        collector.expected_daemon=str(Path(runtime["runtime_dir"])/"rea_persistent_daemon.cjs") if runtime.get("runtime_dir") else ""
        rows,_,err=collector.processes();sockets,_,ne=collector.sockets()
        if err or ne:print("Observación local parcial.")
        procs=monitor.classify(rows,config)
        live=rea_clients.probe_chatgpt(config,procs,sockets)
        print("ChatGPT: "+live["status"])
        print("Resource Gate: "+((live.get("gate") or {}).get("state","no confirmado")))
        print("Claude: "+("proxy stdio detectado" if any(p.get("client")=="claude" and p.get("proxy_hint") for p in procs) else "sin proxy confirmado"))
    return 0 if all(ok for name,ok in checks if name in ("Python","Node.js configurado","Mux autorizado","Proxy Claude","Windows")) else 1
if __name__=="__main__":raise SystemExit(main())
