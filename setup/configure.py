"""Configure an existing authorized REA Windows installation without publishing secrets."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import re
import runtime_support

ROOT=Path(__file__).resolve().parents[1]
BASE=Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "REA-Windows-Suite"

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".rea-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def atomic_text(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".rea-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:
            f.write(text);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def detect_node():
    binary=shutil.which("node")
    if binary:return binary
    root=Path.home()/".local"/"share"/"rea-toolchains"
    if root.is_dir():
        nodes=sorted(root.glob("node-*/node.exe"),reverse=True)
        if nodes:return str(nodes[0])
    return ""

def canonical(value):
    return Path(os.path.expandvars(value.strip().strip('"'))).expanduser().resolve()

def prompt(label,default=None):
    suffix=" ["+str(default)+"]" if default else ""
    return input(label+suffix+": ").strip() or str(default or "")

def build_config(runtime_dir,node,token_file,port,old=None,claude_journal_keys=None,chatgpt_adapter=None,chatgpt_adapter_args=None,java_home="",ghidra_home=""):
    root=canonical(runtime_dir); node=canonical(node)
    mux=root/"rea_mcp_mux.cjs"
    if not mux.is_file():raise ValueError("No se encontró rea_mcp_mux.cjs en la carpeta elegida.")
    if not node.is_file():raise ValueError("No se encontró Node.js.")
    if not 1<=port<=65535:raise ValueError("El puerto local es inválido.")
    conf=read(ROOT/"config"/"defaults.json")
    if old:
        # Preserve existing local preferences when updating, but not raw unknown data.
        for key in ("refresh_seconds","store_dirs","status_file","pinned_rea_pids","pinned_tunnel_pids","pinned_client_pids","journal_max_megabytes","event_dir"):
            if key in old:conf[key]=old[key]
    if old:
        for client in ("chatgpt","claude","codex"):
            previous=old.get("clients",{}).get(client,{})
            if isinstance(previous.get("enabled"),bool):conf["clients"][client]["enabled"]=previous["enabled"]
            if isinstance(previous.get("investigation_keys"),list):
                conf["clients"][client]["investigation_keys"]=previous["investigation_keys"]
    previous_runtime=(old or {}).get("runtime",{})
    java_value=java_home or previous_runtime.get("java_home") or ""
    ghidra_value=ghidra_home or previous_runtime.get("ghidra_home") or ""
    conf["runtime"]={"runtime_dir":str(root),"mux_path":str(mux),"node_path":str(node),
                      "java_home":str(canonical(java_value)) if java_value else "",
                      "ghidra_home":str(canonical(ghidra_value)) if ghidra_value else ""}
    selected=conf["runtime"]
    if selected["java_home"]:
        detected=runtime_support.inspect({"java_home":selected["java_home"]})
        if detected["java_major"] is None or detected["java_major"]<25:raise ValueError("El JDK seleccionado no se pudo verificar como versión 25 o posterior.")
    if selected["ghidra_home"]:
        detected=runtime_support.ghidra_info(selected["ghidra_home"])
        if not detected or not detected.get("version") or tuple(map(int,detected["version"].split(".")))<(12,2):raise ValueError("Selecciona una instalación válida de Ghidra 12.2 o posterior.")
        if not runtime_support.inspect(selected)["compatible"]:raise ValueError("Ghidra 12.2 o posterior necesita que selecciones JDK 25 o posterior.")
    if token_file:
        token=canonical(token_file)
        if not token.is_file():raise ValueError("El archivo local de autenticación no existe.")
        conf["clients"]["chatgpt"]["token_file"]=str(token)
    conf["clients"]["chatgpt"]["daemon_port"]=port
    if chatgpt_adapter:
        adapter=canonical(chatgpt_adapter)
        if not adapter.is_file() or adapter==mux or adapter.name.lower() in ("rea_persistent_daemon.cjs","rea_proxy.cjs"):raise ValueError("Selecciona un adaptador stdio existente del túnel, no el mux o daemon.")
        conf["clients"]["chatgpt"]["adapter_path"]=str(adapter)
        conf["clients"]["chatgpt"]["adapter_args"]=list(chatgpt_adapter_args or [])
    keys=["claude"]
    for key in claude_journal_keys or []:
        if key and key not in keys and key!="chatgpt":keys.append(key)
    conf["clients"]["claude"]["investigation_keys"]=keys
    return conf

def client_entry(config,config_path,client):
    runtime=config["runtime"]
    env={}
    if runtime.get("java_home"):env["JAVA_HOME"]=runtime["java_home"]
    if runtime.get("ghidra_home"):env["GHIDRA_INSTALL_DIR"]=runtime["ghidra_home"]
    return {"command":runtime["node_path"],"args":[str(ROOT/"core"/"transport"/"rea_proxy.cjs"),client,str(config_path.resolve())],**({"env":env} if env else {})}

def claude_entry(config,config_path):return client_entry(config,config_path,"claude")

def codex_toml(config,config_path,server_name="rea_windows_suite"):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",server_name):raise ValueError("Nombre de servidor Codex inválido.")
    entry=client_entry(config,config_path,"codex")
    lines=["[mcp_servers."+server_name+"]","command = "+json.dumps(entry["command"],ensure_ascii=False),
           "args = "+json.dumps(entry["args"],ensure_ascii=False)]
    if entry.get("env"):
        pairs=[key+" = "+json.dumps(value,ensure_ascii=False) for key,value in sorted(entry["env"].items())]
        lines.append("env = { "+", ".join(pairs)+" }")
    return "\n".join(lines)+"\n"

def apply_claude(config,config_path,dest,server_name,replace=False):
    old=read(dest) if dest.exists() else {}
    if not isinstance(old,dict):raise ValueError("La configuración de Claude no es un objeto JSON.")
    servers=old.setdefault("mcpServers",{})
    if not isinstance(servers,dict):raise ValueError("mcpServers inválido.")
    existing=[name for name,value in servers.items() if "rea" in name.lower() or "rea_mcp_mux.cjs" in json.dumps(value).lower() or "rea_proxy.cjs" in json.dumps(value).lower()]
    if any(name!=server_name for name in existing):raise ValueError("Existe otro servidor REA en Claude. Elige su mismo nombre para evitar duplicados.")
    if server_name in servers and servers[server_name]!=claude_entry(config,config_path) and not replace:
        raise ValueError("El servidor ya existe; usa --replace-claude solo si deseas reemplazar esa entrada.")
    if dest.exists():
        backup=dest.with_name(dest.name+".rea-backup-"+str(time.time_ns()))
        shutil.copy2(dest,backup)
    servers[server_name]=claude_entry(config,config_path)
    atomic_json(dest,old)

def main():
    parser=argparse.ArgumentParser(description="REA Windows Suite — asistente local")
    parser.add_argument("--version",action="version",version=(ROOT/"VERSION").read_text().strip())
    parser.add_argument("--runtime-dir")
    parser.add_argument("--node")
    parser.add_argument("--token-file",help="Ruta local del archivo de autenticación; no su contenido")
    parser.add_argument("--daemon-port",type=int)
    parser.add_argument("--chatgpt-adapter",help="Script stdio existente que conecta al daemon persistente; opcional")
    parser.add_argument("--chatgpt-adapter-arg",action="append",default=None)
    parser.add_argument("--java-home",help="JDK 25+ para el proceso MCP y sus workers hijos; no cambia JAVA_HOME global")
    parser.add_argument("--ghidra-home",help="Carpeta local de Ghidra 12.2+; no instala ni reinicia procesos")
    parser.add_argument("--claude-journal-key",action="append",default=[])
    parser.add_argument("--config",type=Path,default=BASE/"config.json")
    parser.add_argument("--apply-claude",action="store_true",help="Aplica la entrada MCP a la configuración local, con respaldo")
    parser.add_argument("--replace-claude",action="store_true")
    parser.add_argument("--claude-server-name",default="rea-windows-suite")
    parser.add_argument("--claude-config",type=Path,default=Path(os.environ.get("APPDATA",str(Path.home())))/"Claude"/"claude_desktop_config.json")
    args=parser.parse_args()
    try:
        old=read(args.config) if args.config.exists() else {}
        if not isinstance(old,dict) or not isinstance(old.get("clients",{}),dict) or not isinstance(old.get("runtime",{}),dict):raise ValueError("Configuración anterior inválida.")
        runtime=args.runtime_dir or prompt("Carpeta existente REA_MCP_Windows",old.get("runtime",{}).get("runtime_dir") or os.environ.get("REA_MCP_HOME"))
        if not runtime:raise ValueError("Selecciona una instalación autorizada de REA.")
        node=args.node or prompt("Ruta de node.exe",old.get("runtime",{}).get("node_path") or detect_node())
        if not node:raise ValueError("Node.js es necesario.")
        default_token=canonical(runtime)/"rea_persistent.token"
        known=old.get("clients",{}).get("chatgpt",{})
        token=args.token_file if args.token_file is not None else (known.get("token_file") or (str(default_token) if default_token.is_file() else ""))
        port=args.daemon_port if args.daemon_port is not None else int(known.get("daemon_port",49377))
        keys=args.claude_journal_key or old.get("clients",{}).get("claude",{}).get("investigation_keys",[])
        config=build_config(runtime,node,token,port,old,keys,args.chatgpt_adapter or known.get("adapter_path"),args.chatgpt_adapter_arg if args.chatgpt_adapter_arg is not None else known.get("adapter_args"),args.java_home or "",args.ghidra_home or "")
        atomic_json(args.config,config)
        snippet=args.config.parent/"claude-mcp.generated.json"
        atomic_json(snippet,{"mcpServers":{args.claude_server_name:claude_entry(config,args.config)}})
        if config["clients"]["chatgpt"].get("adapter_path"):
            atomic_json(args.config.parent/"chatgpt-transport.generated.json",client_entry(config,args.config,"chatgpt"))
        atomic_text(args.config.parent/"codex-mcp.generated.toml",codex_toml(config,args.config))
        if args.apply_claude:
            apply_claude(config,args.config,args.claude_config,args.claude_server_name,args.replace_claude)
        print("Configuración local guardada. No se modificaron los túneles existentes.")
        print("Entrada de Claude generada: "+str(snippet))
        print("Monitor silencioso opcional con la configuración predeterminada: pyw -3 setup/supervise.py")
        print("Consulta local de catálogos exportados: py -3 setup/discover.py --help")
        if not token:print("ChatGPT: sin archivo de autenticación local; se mostrará solo observación de procesos.")
        print("Ejecuta INICIAR.cmd. Si migras Claude, inicia una nueva sesión con la entrada generada.")
    except (OSError,ValueError,TypeError,AttributeError,EOFError) as error:
        # Avoid printing raw exceptions from JSON/files containing private data.
        print("Configuración no completada: "+(str(error) if isinstance(error,ValueError) and not isinstance(error,json.JSONDecodeError) else type(error).__name__),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":raise SystemExit(main())
