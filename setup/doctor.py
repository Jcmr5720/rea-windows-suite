"""Local diagnostic: no launches, no resets, no modifications."""
import argparse
from pathlib import Path
import sys
import shutil
import os
import re
import subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps"/"dashboard"))
import monitor
import rea_clients
import runtime_support

def node_major(path):
    try:
        result=subprocess.run([str(path),"--version"],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True,text=True,timeout=5,check=False)
        match=re.search(r"v?(\d+)\.",result.stdout+result.stderr)
        return int(match.group(1)) if result.returncode==0 and match else None
    except (OSError,ValueError,subprocess.TimeoutExpired):return None

def main():
    p=argparse.ArgumentParser();p.add_argument("--config");a=p.parse_args()
    try:config=monitor.load_config(a.config)
    except ValueError:print("Configuración inválida.");return 2
    if config.get("schema_version",1)<2:print("[AVISO] Configuración anterior detectada; CONFIGURAR.cmd preserva las preferencias compatibles y añade Codex/JDK/Ghidra opcionales.")
    runtime=config.get("runtime",{})
    node_ok=bool(runtime.get("node_path")) and Path(runtime["node_path"]).is_file() and (node_major(runtime["node_path"]) or 0)>=20
    toolchain=runtime_support.inspect(runtime)
    toolchain_configured=bool(runtime.get("java_home") or runtime.get("ghidra_home"))
    checks=[("Python",sys.version_info>=(3,9)),("Node.js 20+ configurado",node_ok),
            ("Mux autorizado",bool(runtime.get("mux_path")) and Path(runtime["mux_path"]).is_file()),
            ("Daemon ChatGPT",bool(runtime.get("runtime_dir")) and (Path(runtime["runtime_dir"])/"rea_persistent_daemon.cjs").is_file()),
            ("Archivo de autenticación ChatGPT",bool(config.get("clients",{}).get("chatgpt",{}).get("token_file")) and rea_clients.expand(config["clients"]["chatgpt"]["token_file"]).is_file()),
            ("Proxy Claude", (monitor.ROOT/"core"/"transport"/"rea_proxy.cjs").is_file()),
            ("Colector Rust disponible (opcional)","net_probe.exe" in monitor.bundled_collectors() or bool(shutil.which("rustc"))),
            ("Windows",os.name=="nt")]
    if toolchain_configured:
        checks.append(("JDK 25 + Ghidra 12.2+",toolchain["compatible"]))
    for name,ok in checks: print(("[OK] " if ok else "[PENDIENTE] ")+name)
    if os.name=="nt":
        # Use PowerShell/netstat fallback only, no compilations in diagnostic.
        collector=monitor.Collectors.__new__(monitor.Collectors)
        collector.exe=collector.rust=None;collector.notes=[]
        collector.expected_daemon=str(Path(runtime["runtime_dir"])/"rea_persistent_daemon.cjs") if runtime.get("runtime_dir") else ""
        rows,_,err=collector.processes();sockets,_,ne=collector.sockets()
        if err or ne:print("Observación local parcial.")
        procs=monitor.classify(rows,config)
        active_java=runtime_support.active_java_status(runtime,rows,procs)
        if active_java["status"] in ("match","mismatch"):
            label="Procesos Java REA usan el JDK configurado"
            ok=active_java["status"]=="match"
            checks.append((label,ok));print(("[OK] " if ok else "[PENDIENTE] ")+label+" ("+str(active_java["count"])+" procesos)")
        if active_java["status"]=="not_observed":print("Java REA: no hay proceso para comparar (servicios intactos).")
        if active_java["status"]=="unknown":print("Java REA: ruta del ejecutable no disponible para verificar.")
        live=rea_clients.probe_chatgpt(config,procs,sockets)
        print("ChatGPT: "+live["status"])
        print("Resource Gate: "+((live.get("gate") or {}).get("state","no confirmado")))
        for client in ("Claude","Codex"):
            key=client.lower()
            print(client+": "+("proxy stdio detectado" if any(p.get("client")==key and p.get("proxy_hint") for p in procs) else "sin proxy confirmado"))
    if toolchain["java_major"] is not None:print("Java detectado: JDK "+str(toolchain["java_major"]))
    if toolchain["ghidra_version"]:print("Ghidra detectado: "+toolchain["ghidra_version"])
    for client in rea_clients.summarize(config,[],[],[],{"status":"no verificado","source":"diagnóstico","pending":None,"gate":None,"operations":[]},rea_clients.read_events(config)):
        if client.get("catalog_tools") is not None:
            print(client["name"]+" MCP: catálogo dinámico observado ("+str(client["catalog_tools"])+" herramientas; completo="+str(bool(client.get("catalog_complete"))).lower()+")")
    required=("Python","Node.js 20+ configurado","Mux autorizado","Proxy Claude","Windows","Procesos Java REA usan el JDK configurado")
    failed=any(not ok for name,ok in checks if name in required)
    return 1 if failed or (toolchain_configured and not toolchain["compatible"]) else 0
if __name__=="__main__":raise SystemExit(main())
