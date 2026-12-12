"""REA Monitor — local, read-only observations. Python standard library only."""
import argparse
import datetime as dt
import http.server
import hashlib
import json
import math
import ntpath
import os
from pathlib import Path
import re
import secrets
import sys
import shutil
import subprocess
import threading
import time
import webbrowser
from collections import deque
from urllib.parse import urlsplit
import rea_clients

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
WIN = os.name == "nt"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KNOWN_ERRORS = ("worker_job_assignment_failed", "worker_job_assignment_timeout", "worker_job_cleanup_unconfirmed",
                "rea_tools/call_timeout", "rea_provider_inactive", "worker_fence_release_unconfirmed",
                "worker_fence_protect_unconfirmed", "evidence_integrity_mismatch",
                "target_unavailable", "invalid_request", "capability_unavailable")
TUNNEL_NAMES = ("cloudflared","ngrok","ssh.exe","frpc","chisel","tailscale","inlets","bore.exe","localtunnel")
REA_MARKERS = ("rea_mcp_mux","rea_chatgpt","rea_worker","rea_analysis_manager","rea_reconcile_worker",
               "rea_worker_guardian","rea-windows-tunnel","rea_mcp_windows","a1_rea","rea_emulador")
ENGINE_NAMES = ("java.exe","javaw.exe","ghidra","rizin","frida","x64dbg","python","node.exe")

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def to_time(v):
    if isinstance(v, (int,float)):
        return (v / 1000 if v > 1e12 else v) if math.isfinite(v) else None
    try:
        return dt.datetime.fromisoformat(str(v).replace("Z","+00:00")).timestamp()
    except (ValueError,TypeError,OverflowError):
        return None

def run(args, timeout=10):
    cp = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL,
                        capture_output=True, timeout=timeout, creationflags=FLAGS)
    if cp.returncode:
        raise RuntimeError("exit_" + str(cp.returncode))
    return cp.stdout.decode("utf-8-sig", errors="replace")

def safe_string(value, limit=100):
    return str(value or "")[:limit]

def safe_error(value):
    if not value: return ""
    s = str(value)
    for e in KNOWN_ERRORS:
        if e in s: return e
    try:
        parsed = json.loads(s)
        code = parsed.get("error",{}).get("code","")
        if re.fullmatch(r"[a-zA-Z0-9_./-]{1,80}",str(code)): return str(code)
    except (ValueError,AttributeError): pass
    if re.fullmatch(r"[a-zA-Z0-9_./-]{1,80}",s): return s
    return "error registrado (detalle omitido)"

def read_json(path, maximum):
    if path.stat().st_size > maximum:
        raise ValueError("too_large")
    with path.open("rb") as f:
        data = f.read(maximum + 1)
    if len(data) > maximum: raise ValueError("too_large")
    return json.loads(data.decode("utf-8-sig"))

def load_config(config_path=None):
    defaults = {"refresh_seconds":5,"store_dirs":["%LOCALAPPDATA%\\REA-Windows-Tunnel\\analysis_store\\ops"],
                "status_file":"","pinned_rea_pids":[],"pinned_tunnel_pids":[],"journal_max_megabytes":24}
    try: defaults.update(read_json(ROOT / "config" / "defaults.json", 65536))
    except (OSError, ValueError): pass
    path=Path(config_path) if config_path else Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "REA-Windows-Suite" / "config.json"
    try:
        custom=read_json(path,65536)
        if not isinstance(custom,dict): raise ValueError("invalid_config")
        for key,value in custom.items():
            if key in ("runtime","clients","pinned_client_pids") and isinstance(value,dict):
                section=dict(defaults.get(key,{}))
                for name,item in value.items():
                    if isinstance(item,dict) and isinstance(section.get(name),dict):
                        merged=dict(section[name]);merged.update(item);section[name]=merged
                    else:section[name]=item
                defaults[key]=section
            else:defaults[key]=value
    except FileNotFoundError: pass
    except (OSError,ValueError) as exc: raise ValueError("No se pudo cargar config.json") from exc
    # Validate the shape once so bad edits fail explicitly instead of leaving a stale dashboard.
    for key in ("store_dirs", "pinned_rea_pids", "pinned_tunnel_pids"):
        if not isinstance(defaults.get(key),list):raise ValueError("Configuración inválida: "+key)
    if any(not isinstance(p,str) for p in defaults["store_dirs"]):raise ValueError("Configuración inválida: store_dirs")
    for key in ("runtime","clients","pinned_client_pids"):
        if not isinstance(defaults.get(key,{}),dict):raise ValueError("Configuración inválida: "+key)
    if type(defaults.get("schema_version",1)) is not int or not 1<=defaults["schema_version"]<=2:
        raise ValueError("Versión de configuración no compatible; actualiza la suite antes de editarla.")
    for key in ("status_file","event_dir"):
        if not isinstance(defaults.get(key,""),str):raise ValueError("Configuración inválida: "+key)
    if any(not isinstance(defaults["runtime"].get(key,""),str) for key in ("runtime_dir","mux_path","node_path","java_home","ghidra_home")):
        raise ValueError("Configuración inválida: runtime")
    for client in rea_clients.CLIENTS:
        entry=defaults.get("clients",{}).get(client,{})
        if not isinstance(entry,dict) or not isinstance(entry.get("investigation_keys",[]),list) or any(not isinstance(v,str) for v in entry.get("investigation_keys",[])):
            raise ValueError("Configuración inválida: clients")
        if "enabled" in entry and not isinstance(entry["enabled"],bool):raise ValueError("Configuración inválida: clients")
        for field in ("token_file","adapter_path"):
            if field in entry and not isinstance(entry[field],str):raise ValueError("Configuración inválida: clients")
        if "adapter_args" in entry and (not isinstance(entry["adapter_args"],list) or any(not isinstance(v,str) for v in entry["adapter_args"])):
            raise ValueError("Configuración inválida: clients")
        if "daemon_port" in entry and (type(entry["daemon_port"]) is not int or not 1<=entry["daemon_port"]<=65535):
            raise ValueError("Configuración inválida: clients")
        pids=defaults.get("pinned_client_pids",{}).get(client,[])
        if not isinstance(pids,list) or any(type(p) is not int or p<=0 for p in pids):raise ValueError("Configuración inválida: pinned_client_pids")
    for key in ("pinned_rea_pids","pinned_tunnel_pids"):
        if any(type(p) is not int or p<=0 for p in defaults[key]):raise ValueError("Configuración inválida: "+key)
    try:
        defaults["refresh_seconds"] = min(60,max(3,int(defaults["refresh_seconds"])))
        defaults["journal_max_megabytes"] = min(100,max(1,int(defaults["journal_max_megabytes"])))
    except (TypeError,ValueError,OverflowError) as exc:raise ValueError("Configuración inválida: intervalos o límites") from exc
    return defaults

def bundled_collectors(root=None):
    """Verify the exact files listed in the CI portable bundle manifest."""
    root=Path(root) if root else BASE/"bin"
    verified={}
    try: manifest=read_json(root/"manifest.json",65536)
    except (OSError,ValueError):return verified
    if not isinstance(manifest,dict):return verified
    for name in ("ProcessCollector.exe","net_probe.exe"):
        expected=manifest.get(name)
        if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected):continue
        path=root/name
        try:
            if not path.is_file() or path.stat().st_size>50*1024*1024:continue
            h=hashlib.sha256()
            with path.open("rb") as f:
                for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
            if h.hexdigest()==expected:verified[name]=path
        except OSError:continue
    return verified

def node_script_identity(command,name,expected):
    """Only the direct Node script and its next argument establish identity.

    Deliberately fail closed for unconventional or ambiguous launch commands.
    """
    if ntpath.basename(name).lower() not in ("node.exe","node"):return False,False,""
    parts=re.findall(r'"[^"\r\n]*"|[^\s"]+',command or "")
    if len(parts)<2:return False,False,""
    script=parts[1].strip('"')
    base=ntpath.basename(script).lower()
    daemon=base=="rea_persistent_daemon.cjs"
    verified=bool(daemon and expected and ntpath.isabs(script) and ntpath.normcase(ntpath.normpath(script))==ntpath.normcase(ntpath.normpath(expected)))
    proxy=base=="rea_proxy.cjs"
    client=parts[2].strip('"').lower() if proxy and len(parts)>2 else ""
    return daemon,verified,client if client in rea_clients.CLIENTS else ""

class Collectors:
    def __init__(self,config=None):
        self.expected_daemon=str(Path(config["runtime"]["runtime_dir"])/"rea_persistent_daemon.cjs") if config and config.get("runtime",{}).get("runtime_dir") else ""
        self.exe = None
        self.rust = None
        self.notes = []
        if not WIN: return
        bundled=bundled_collectors()
        self.exe=bundled.get("ProcessCollector.exe")
        self.rust=bundled.get("net_probe.exe")
        if self.exe and self.rust:
            return
        if (BASE/"bin"/"manifest.json").exists():
            self.notes.append("El paquete nativo está incompleto o no pasó la comprobación de integridad; se usarán respaldos.")
        build = Path(os.environ.get("LOCALAPPDATA",str(BASE))) / "REA-Windows-Suite" / "build"
        try:
            build.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.notes.append("No se pudo preparar compiladores; respaldo PowerShell/netstat.")
            return
        src = BASE / "src" / "ProcessCollector.cs"
        dest = build / "ProcessCollector.exe"
        frameworks = Path(os.environ.get("WINDIR",r"C:\Windows")) / "Microsoft.NET"
        try:
            csc = next((p for p in [frameworks/"Framework64"/"v4.0.30319"/"csc.exe", frameworks/"Framework"/"v4.0.30319"/"csc.exe"] if p.exists()),None)
            if not self.exe and csc and (not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime):
                run([csc,"/nologo","/target:exe","/out:"+str(dest),"/r:System.Management.dll","/r:System.Web.Extensions.dll",src],45)
            if not self.exe and csc and dest.exists(): self.exe = dest
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            self.notes.append("No se compiló el colector C#; respaldo PowerShell.")
        rustc = shutil.which("rustc")
        if not rustc:
            candidate = Path.home()/".cargo"/"bin"/"rustc.exe"
            if candidate.exists(): rustc = str(candidate)
        src = BASE/"src"/"net_probe.rs"
        dest = build/"net_probe.exe"
        try:
            if not self.rust and rustc and (not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime):
                run([rustc,"--edition=2021","-O",src,"-o",dest],60)
            if not self.rust and rustc and dest.exists(): self.rust = dest
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            self.notes.append("Rust no se pudo compilar; respaldo netstat en Python.")
        if not self.rust:
            self.notes.append("Rust opcional: instala rustc y reinicia para activar ese colector.")
        if not self.exe:
            self.notes.append("C# no disponible; se usará el respaldo nativo de Windows.")

    def processes(self):
        if self.exe:
            try: return json.loads(run([self.exe,self.expected_daemon],12)), "C# / WMI", None
            except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired): pass
        # Fallback never publishes the command line or executable path.
        ps = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$all = @(Get-CimInstance Win32_Process)
$stats = @{}; Get-Process | ForEach-Object { $stats[[int]$_.Id] = $_ }
$out = @($all | ForEach-Object {
  $p = $stats[[int]$_.ProcessId]; $started = $null; $cpu = $null; $mem = $null
  if ($p) { try {$cpu = $p.TotalProcessorTime.TotalSeconds; $mem = $p.WorkingSet64; $started = $p.StartTime.ToUniversalTime().ToString('o')} catch {} }
  @{pid=[int]$_.ProcessId; ppid=[int]$_.ParentProcessId; name=$_.Name; path=$_.ExecutablePath; cmd=$_.CommandLine; cpu_seconds=$cpu; memory_bytes=$mem; started_at=$started}
})
ConvertTo-Json -InputObject $out -Compress -Depth 3
"""
        try:
            rows = json.loads(run([Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe","-NoProfile","-NonInteractive","-Command",ps],15))
            for p in rows:
                name = (p.get("name") or "").lower()
                command=p.pop("cmd",None) or ""
                executable_path=p.pop("path",None) or ""
                text = (command+" "+executable_path).lower()
                p["tunnel_hint"]=any(x in name for x in TUNNEL_NAMES)
                p["engine_hint"]=any(x in name for x in ENGINE_NAMES)
                p["daemon_hint"],p["daemon_verified_path"],proxy_client=node_script_identity(command,name,self.expected_daemon)
                p["proxy_hint"]=bool(proxy_client)
                p["client_hint"]=proxy_client or ("chatgpt" if p["daemon_hint"] or ("rea-windows-tunnel" in text and p["tunnel_hint"]) or "rea_chatgpt" in text else "")
                p["claude_parent"]=name in ("claude.exe","claude")
                p["codex_parent"]=name in ("codex.exe","codex")
                p["java_path"]=executable_path if name in ("java.exe","javaw.exe") else ""
                p["worker_hint"]=any(x in text for x in ("rea_worker","worker_guardian","reconcile_worker","analysis_manager"))
                p["service_hint"]=any(x in text for x in ("rea_mcp_mux","rea_chatgpt","bridge.js","rea_analysis_manager","rea_persistent_daemon.cjs","rea_proxy.cjs"))
                p["rea_hint"]=(any(x in text for x in REA_MARKERS) or p["daemon_hint"] or p["proxy_hint"]) and (p["engine_hint"] or p["tunnel_hint"] or any(x in name for x in ("rea","powershell","pwsh","cmd.exe"))) and not any(x in text for x in ("rea-monitor","monitor.py","processcollector.exe"))
            return rows,"PowerShell / WMI",None
        except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired):
            return [],"No disponible","No se pudo leer la tabla de procesos."

    def sockets(self):
        try:
            if self.rust:
                try:
                    return parse_socket_lines(run([self.rust],12)), "Rust / netstat", None
                except (OSError,RuntimeError,subprocess.TimeoutExpired): pass
            return parse_socket_lines(run([Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"netstat.exe","-a","-n","-o"],12)), "Python / netstat", None
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            return [],"No disponible","No se pudo leer la tabla de conexiones."

def parse_socket_lines(raw):
    rows=[]
    for line in raw.splitlines():
        p=line.split()
        if len(p)>=5 and p[0].upper()=="TCP" and p[-1].isdigit():
            proto, local, remote, state, pid = p[0], p[1], p[2], p[3], p[-1]
        elif len(p)>=4 and p[0].upper()=="UDP" and p[-1].isdigit():
            proto, local, remote, state, pid = p[0],p[1],p[2],"BOUND",p[-1]
        else: continue
        st=state.upper()
        if st.startswith(("ESTABLISHED","ESTABLEC")): st="ESTABLISHED"
        elif st.startswith(("LISTEN","ESCUCH")): st="LISTENING"
        rows.append({"pid":int(pid),"protocol":proto.upper(),"local":local[:100],"remote":remote[:100],"state":st[:32]})
    return rows

def classify(rows, config):
    items = {int(p["pid"]): p for p in rows if type(p.get("pid")) is int and p["pid"]>0}
    pinned_clients=config.get("pinned_client_pids",{})
    pins = set(config.get("pinned_rea_pids",[])) | set(config.get("pinned_tunnel_pids",[])) | {pid for client in rea_clients.CLIENTS for pid in pinned_clients.get(client,[])}
    known = {pid for pid,p in items.items() if p.get("rea_hint")} | (pins & items.keys())
    roots = set(known)
    # Follow descendants only, and never assume unrelated similarly named processes are REA.
    for _ in range(20):
        more = {pid for pid,p in items.items() if p.get("ppid") in known and pid not in known and pid>0}
        if not more: break
        known |= more
    result=[]
    def client_for(pid):
        visited=set()
        current=pid
        for _ in range(20):
            if current in visited or current not in items:break
            visited.add(current)
            row=items[current]
            explicit=[client for client in rea_clients.CLIENTS if current in pinned_clients.get(client,[])]
            if len(explicit)==1:return explicit[0]
            if len(explicit)>1:return "unknown"
            if row.get("client_hint") in rea_clients.CLIENTS: return row["client_hint"]
            parent_name=(row.get("name") or "").lower()
            if current!=pid and (row.get("claude_parent") or parent_name in ("claude.exe","claude")): return "claude"
            if current!=pid and (row.get("codex_parent") or parent_name in ("codex.exe","codex")): return "codex"
            current=row.get("ppid")
        return "unknown"
    for pid,p in items.items():
        if pid not in known and not p.get("tunnel_hint"): continue
        role = "Túnel" if p.get("tunnel_hint") or pid in config.get("pinned_tunnel_pids",[]) else (
            "Servicio REA" if p.get("service_hint") and pid in roots else "Motor" if p.get("engine_hint") else "Servicio REA" if pid in roots else "Descendiente")
        evidence = "PID fijado" if pid in pins else "Ruta/argumentos REA" if p.get("rea_hint") else "Descendiente de REA" if pid in known else "Posible túnel no vinculado"
        result.append({**{k:p.get(k) for k in ("pid","ppid","name","cpu_seconds","memory_bytes","started_at")},
                       "role":role,"linked":pid in known,"evidence":evidence,"client":client_for(pid),"daemon_hint":bool(p.get("daemon_hint")),"daemon_verified_path":bool(p.get("daemon_verified_path")),"proxy_hint":bool(p.get("proxy_hint")),
                       "orphan_candidate":bool(p.get("worker_hint") and p.get("ppid") not in known)})
    return sorted(result,key=lambda p:(not p["linked"],p["role"]!="Túnel",p["pid"]))

def operation_ages(op):
    """Refresh cached observations without reading the original journal again."""
    clock=time.time()
    def age(field):
        stamp=to_time(op.get(field))
        return max(0,round(clock-stamp)) if stamp is not None else None
    return dict(op,age_seconds=age("last_progress"),heartbeat_seconds=age("heartbeat_at"),
                worker_seconds=age("worker_at"),elapsed_seconds=age("started_at") if op["status"]=="running" else None)

def normalize_operation(raw, client="unknown", origin="journal"):
    if not isinstance(raw,dict): return None
    oid = raw.get("operation_id") or raw.get("id")
    if not oid or not raw.get("operation"): return None
    phase=safe_string(raw.get("phase"),120)
    status=safe_string(raw.get("status"),40)
    progress=raw.get("progress") or {}
    if not isinstance(progress,dict): progress={}
    target=raw.get("target") or {}
    if not isinstance(target,dict): target={}
    path=target.get("path") or raw.get("target_path") or ""
    # Basename only; no full user paths or raw result/payload.
    name=re.split(r"[\\/]",str(path).rstrip("\\/"))[-1]
    worker=raw.get("worker_health")
    stall=raw.get("stall_detection")
    worker=worker if isinstance(worker,dict) else {}
    stall=stall if isinstance(stall,dict) else {}
    def counter(value):
        return value if type(value) is int and 0<=value<=2**53-1 else None
    # A requested timeout need not be the effective idle window.
    idle=counter(stall.get("idle_window_ms"))
    cleanup="unconfirmed" if "cleanup_unconfirmed" in phase else (
        "verified" if raw.get("cleanup_verified") is True else None)
    duration=raw.get("duration_ms")
    if not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration<0:duration=None
    def timestamp(value):return value if isinstance(value,str) and to_time(value) is not None else (value if isinstance(value,(int,float)) and math.isfinite(value) else None)
    return operation_ages({"id":safe_string(oid,80),"client":client,"origin":origin,"operation":safe_string(raw.get("operation"),120),"status":status,"phase":phase,
            "target":safe_string(name,100),"started_at":timestamp(raw.get("started_at")),"ended_at":timestamp(raw.get("ended_at")),
            "created_at":timestamp(raw.get("created_at")),"last_progress":timestamp(progress.get("updated_at")),
            "heartbeat_at":timestamp(raw.get("heartbeat_at")),"worker_at":timestamp(worker.get("heartbeat_at")),
            "worker_count":counter(worker.get("active_processes")),"cleanup":cleanup,
            "step":counter(progress.get("sequence")),"idle_window_ms":idle or None,
            "timeout_seconds":counter(raw.get("timeout_seconds")),"stall_suspected":stall.get("suspected") is True,
            "duration_ms":duration,"error":safe_error(raw.get("error")),"cancel_requested":bool(raw.get("cancellation_requested"))})

def extract_ops(data):
    if isinstance(data,list): return data
    if not isinstance(data,dict): return []
    rows=data.get("operations")
    if isinstance(rows,dict): return list(rows.values())
    if isinstance(rows,list): return rows
    return [data] if data.get("operation_id") else []

def get_journals(config, cache=None):
    if cache is None: cache={}
    files=[]
    maximum=config["journal_max_megabytes"]*1024*1024
    errors=0
    for raw in config.get("store_dirs",[]):
        path=Path(os.path.expandvars(raw)).expanduser()
        try:
            if path.is_file(): files.append((path.stat().st_mtime,path))
            elif path.is_dir():
                for f in path.glob("*.json"):
                    try: files.append((f.stat().st_mtime,f))
                    except OSError: pass
        except OSError: errors+=1
    files.sort(key=lambda pair:pair[0],reverse=True)
    ops={}; budget=64*1024*1024
    seen=set()
    for _,path in files[:32]:
        key=str(path); seen.add(key)
        try:
            info=path.stat()
            sig=(info.st_mtime_ns,info.st_size,maximum)
            previous=cache.get(key)
            if previous and previous[0]==sig:
                parsed=previous[1]
            else:
                if info.st_size>maximum or info.st_size>budget: errors+=1; continue
                budget-=info.st_size
                data=read_json(path,maximum)
                client=rea_clients.journal_client(config,data,path)
                parsed=[op for raw in extract_ops(data) if (op:=normalize_operation(raw,client))]
                cache[key]=(sig,parsed)
        except (OSError,ValueError,UnicodeError): errors+=1; continue
        for op in parsed:
            if op["id"] not in ops:
                ops[op["id"]]=operation_ages(op)
    for key in list(cache):
        if key not in seen: cache.pop(key,None)
    timestamp=lambda op: max(to_time(op.get("started_at")) or 0,to_time(op.get("created_at")) or 0)
    return sorted(ops.values(),key=timestamp,reverse=True), {"files":min(len(files),32),"skipped":errors+max(0,len(files)-32),"last_write":dt.datetime.fromtimestamp(files[0][0],dt.timezone.utc).isoformat() if files else None}

def gate_from(config, operations, journal):
    path=config.get("status_file")
    if path:
        try:
            p=Path(os.path.expandvars(path)).expanduser()
            data=read_json(p,4*1024*1024)
            g=data.get("gate") or {}
            if isinstance(g,dict) and g.get("state"):
                age=max(0,time.time()-p.stat().st_mtime)
                return {"state":safe_string(g.get("state"),80),"source":"Snapshot REA local","kind":"confirmed" if age<30 else "stale","age":round(age)}
        except (OSError,ValueError,AttributeError): pass
    active=[p for p in operations if p["status"] in ("running","queued")]
    if any("cleanup_unconfirmed" in p["phase"] or "cancellation_in_progress" in p["phase"] for p in active):
        state="retención registrada"
    elif active: state="actividad registrada"
    elif journal["files"]: state="sin actividad registrada"
    else: state="sin datos"
    return {"state":state,"source":"Historial persistido (no estado en vivo)","kind":"inferred","age":None}

class Monitor:
    def __init__(self,config,demo=False):
        self.config=config; self.demo=demo
        self.collectors=None if demo else Collectors(config)
        self.lock=threading.Lock(); self.stop=threading.Event(); self.history=deque(maxlen=120)
        self.last_cpu={}; self.last_sample=None; self.journal_cache={}; self.event_cache={}
        self.data={"mode":"demo" if demo else "live","loading":True,"updated_at":None,
                   "processes":[],"connections":[],"operations":[],"history":[],"notes":[]}
    def snapshot(self):
        if self.demo: return self.demo_snapshot()
        if not WIN: raise RuntimeError("El monitor real requiere Windows.")
        rows,process_source,p_error=self.collectors.processes()
        socket_rows,network_source,n_error=self.collectors.sockets()
        proc=classify(rows,self.config)
        tick=time.monotonic()
        new_cpu={}
        for p in proc:
            key=(p["pid"],p.get("started_at")); seconds=p.pop("cpu_seconds",None)
            prev=self.last_cpu.get(key); p["cpu_pct"]=None
            if isinstance(seconds,(int,float)):
                new_cpu[key]=seconds
                if prev is not None and self.last_sample and tick>self.last_sample and seconds>=prev:
                    p["cpu_pct"]=round(min(100,100*(seconds-prev)/(tick-self.last_sample)/(os.cpu_count() or 1)),2)
        self.last_cpu=new_cpu; self.last_sample=tick
        by_pid={p["pid"]:p for p in proc}
        connections=[dict(s,process=by_pid[s["pid"]]["name"],role=by_pid[s["pid"]]["role"],linked=by_pid[s["pid"]]["linked"],client=by_pid[s["pid"]]["client"]) for s in socket_rows if s["pid"] in by_pid]
        ops,journal=get_journals(self.config,self.journal_cache)
        live=rea_clients.probe_chatgpt(self.config,proc,socket_rows)
        merged={o["id"]:o for o in ops}
        for raw in live.get("operations",[]):
            op=normalize_operation(raw,"chatgpt","daemon")
            if op:merged[op["id"]]=op
        ops=sorted(merged.values(),key=lambda o:max(to_time(o.get("started_at")) or 0,to_time(o.get("created_at")) or 0),reverse=True)
        gate=live.get("gate") or gate_from(self.config,ops,journal)
        events=rea_clients.read_events(self.config,cache=self.event_cache)
        notes=list(self.collectors.notes)
        if p_error: notes.append(p_error)
        if n_error: notes.append(n_error)
        if not journal["files"]: notes.append("No se localizaron registros asíncronos. Ajusta store_dirs en config.json si REA usa otra ruta.")
        if journal["skipped"]: notes.append("Algunos archivos de historial no se pudieron leer o excedieron los límites.")
        return self.pack(proc,connections,ops,journal,gate,notes,process_source,network_source,live,events)
    def pack(self,proc,conns,ops,journal,gate,notes,ps,ns,live=None,events=None):
        live=live or {}; events=events or []
        linked=[p for p in proc if p["linked"]]
        tunnels=[p for p in linked if p["role"]=="Túnel"]
        tunnel_pids={p["pid"] for p in tunnels}
        established=[c for c in conns if c["linked"] and c["state"]=="ESTABLISHED"]
        active=[o for o in ops if o["status"] in ("queued","running")]
        cpu_values=[p["cpu_pct"] for p in linked if p.get("cpu_pct") is not None]
        memory=[p["memory_bytes"] for p in linked if p.get("memory_bytes") is not None]
        metrics={"processes":len(linked),"tunnels":len(tunnels),"tunnel_candidates":sum(1 for p in proc if not p["linked"]),
                 "established":len(established),"tunnel_connections":sum(c["pid"] in tunnel_pids for c in established),
                 "listeners":sum(c["linked"] and c["state"]=="LISTENING" for c in conns),
                 "cpu_pct":min(100,round(sum(cpu_values),2)) if cpu_values else None,
                 "memory_mb":round(sum(memory)/1048576,1) if memory else None,
                 "active":len(active),"failed":sum(o["status"] in ("failed","interrupted") for o in ops),"operations":len(ops)}
        stamp=now(); self.history.append({"time":stamp,"cpu":metrics["cpu_pct"],"connections":metrics["established"],"operations":metrics["active"]})
        return {"mode":"demo" if self.demo else "live","loading":False,"updated_at":stamp,"processes":proc,
                "connections":conns[:1000],"operations":ops[:150],"metrics":metrics,"journal":journal,"gate":gate,
                "notes":notes,"clients":rea_clients.summarize(self.config,proc,conns,ops,live,events),"events":events,"unknown_ops":sum(o.get("client","unknown")=="unknown" for o in ops),"sources":{"processes":ps,"network":ns},"history":list(self.history),"refresh_seconds":self.config["refresh_seconds"]}
    def demo_snapshot(self):
        # Synthetic examples only. The demo never probes the host or reads private journals.
        stamp=now()
        def proc(pid,ppid,name,role,client,ram,cpu,linked=True,proxy=False):
            return dict(pid=pid,ppid=ppid,name=name,role=role,client=client,linked=linked,evidence="Datos simulados" if linked else "Posible túnel no vinculado",memory_bytes=ram*1048576,cpu_pct=cpu,proxy_hint=proxy)
        procs=[proc(16720,0,"node.exe","Servicio REA","chatgpt",110,4.2),
               proc(16742,16720,"node.exe","Motor","chatgpt",74,2.5),
               proc(19522,16720,"cloudflared.exe","Túnel","chatgpt",36,1.1),
               proc(17888,0,"node.exe","Servicio REA","claude",85,1.4,proxy=True),
               proc(17910,17888,"java.exe","Motor","claude",340,13.6),
               dict(proc(18002,1,"node.exe","Motor","unknown",50,0.1),orphan_candidate=True),
               proc(20101,0,"ssh.exe","Túnel","unknown",15,0.1,linked=False)]
        conns=[dict(pid=19522,protocol="TCP",local="127.0.0.1:60000",remote="192.0.2.10:443",state="ESTABLISHED",linked=True,role="Túnel",process="cloudflared.exe",client="chatgpt"),
               dict(pid=16720,protocol="TCP",local="127.0.0.1:49377",remote="0.0.0.0:0",state="LISTENING",linked=True,role="Servicio REA",process="node.exe",client="chatgpt")]
        ops=[dict(id="demo-1",client="claude",origin="demo",operation="open_binary",status="running",phase="ghidra_initial_analysis",target="sample.exe",age_seconds=31,step=12,heartbeat_seconds=1,worker_seconds=2,worker_count=4,idle_window_ms=240000,elapsed_seconds=320,duration_ms=None,error=""),
             dict(id="demo-2",client="chatgpt",origin="demo",operation="list_frida_devices",status="completed",phase="completed",target="",age_seconds=65,duration_ms=5827,error=""),
             dict(id="demo-3",client="chatgpt",origin="demo",operation="inspect_desktop_application",status="interrupted",phase="cleanup_unconfirmed_gate_retained",target="sample.exe",age_seconds=180,duration_ms=2145,error="worker_job_cleanup_unconfirmed"),
             dict(id="demo-4",client="codex",origin="demo",operation="analyze_javascript_application",status="failed",phase="worker_assignment",target="sample-folder",age_seconds=48,duration_ms=5000,error="worker_job_assignment_timeout")]
        events=[dict(client="claude",type="response",tool="rea_analysis_start",status="completed",duration_ms=12,timestamp=stamp),
                dict(client="chatgpt",type="response",tool="rea_analysis_list",status="completed",duration_ms=148,timestamp=stamp),
                dict(client="claude",type="request",tool="rea_analysis_status",timestamp=stamp),
                dict(client="codex",type="catalog",catalog_tools=317,catalog_pages=5,catalog_sha256="c"*64,catalog_complete=True,protocol_version=rea_clients.MCP_PROTOCOL,timestamp=stamp)]
        if not self.history:
            for i,(cpu,tcp,active) in enumerate(zip([7,9,8,12,14,11,12,19,24,20,18,22],[0,1,1,1,2,2,1,1,2,2,1,1],[0,0,0,1,1,1,0,1,2,1,1,1])):
                self.history.append(dict(time=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=(12-i)*5)).isoformat(),cpu=cpu,connections=tcp,operations=active))
        return self.pack(procs,conns,ops,{"files":2,"skipped":0,"last_write":stamp},{"state":"actividad registrada","source":"Simulación","kind":"inferred","age":None},["MODO DEMO: datos ilustrativos, no corresponden a procesos actualmente activos."],"C# (simulado)","Rust (simulado)",{"status":"daemon simulado","source":"Datos de demostración","pending":0},events)
    def loop(self):
        while not self.stop.is_set():
            try:
                snapshot=self.snapshot()
            except Exception as exc:
                with self.lock:
                    self.data=dict(self.data,loading=False,notes=["Error de lectura: "+type(exc).__name__],error=True)
            else:
                with self.lock: self.data=snapshot
            self.stop.wait(self.config["refresh_seconds"])

def main():
    parser=argparse.ArgumentParser(description="Monitor local REA")
    parser.add_argument("--demo",action="store_true")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--once",action="store_true",help="Emite una muestra JSON y termina")
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--config",help="Ruta al archivo de configuración local")
    parser.add_argument("--supervised", action="store_true", help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not WIN and not args.demo: parser.error("En este sistema solo está disponible --demo.")
    try: config=load_config(args.config) if not args.demo or args.config else read_json(ROOT/"config"/"defaults.json",65536)
    except ValueError as exc:parser.error(str(exc))
    if not args.demo: print("Preparando colectores locales; la primera ejecución puede tardar un momento...",flush=True)
    monitor=Monitor(config,args.demo)
    if args.once:
        print(json.dumps(monitor.snapshot(),ensure_ascii=False))
        return
    token=secrets.token_urlsafe(20)
    prefix="/"+token
    html=(BASE/"dashboard.html").read_bytes()
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path=urlsplit(self.path).path
            if path in (prefix,prefix+"/"):
                data=html; content="text/html; charset=utf-8"
            elif path==prefix+"/api":
                with monitor.lock: data=json.dumps(monitor.data,ensure_ascii=False,allow_nan=False).encode("utf-8")
                content="application/json; charset=utf-8"
            else:
                self.send_error(404); return
            self.send_response(200)
            self.send_header("Content-Type",content)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers(); self.wfile.write(data)
        def log_message(self,*args): pass
    httpd=http.server.ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url="http://127.0.0.1:"+str(httpd.server_address[1])+prefix+"/"
    thread=threading.Thread(target=monitor.loop,daemon=True); thread.start()
    print("REA Monitor  |  "+url,flush=True)
    print("Cierra esta ventana o pulsa Ctrl+C para detener el monitor. REA no se modifica.",flush=True)
    if not args.no_browser: webbrowser.open(url,new=1)
    if args.supervised:
        def watch_parent():
            try:
                sys.stdin.buffer.read(1)
            finally:
                httpd.shutdown()
        threading.Thread(target=watch_parent, daemon=True).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: monitor.stop.set(); httpd.server_close()
if __name__=="__main__": main()
