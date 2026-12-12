"""Read-only REA adapters. Local credentials never leave loopback or enter returned snapshots."""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import time
import uuid

CLIENTS=("chatgpt","claude","codex")
DAEMON_PORT=49377
MCP_PROTOCOL="2026-07-28"
MAX_REPLY=2*1024*1024
SAFE_TOOL=re.compile(r"^[A-Za-z][A-Za-z0-9_.:/-]{0,100}$")
SAFE_OPERATION_ID=re.compile(r"^[a-fA-F0-9-]{16,64}$")
def expand(path):
    return Path(os.path.expandvars(str(path))).expanduser()
def inv_hash(key):
    key=re.sub(r"[^A-Za-z0-9:_.-]","",str(key))[:80] or "default"
    return hashlib.sha256(key.encode()).hexdigest()[:16]
def journal_client(config,data,path):
    ctx=(data.get("context") or {}) if isinstance(data,dict) else {}
    h=ctx.get("investigation_key_hash") if isinstance(ctx,dict) else None
    h=h or path.stem
    matches=[client for client in CLIENTS if h in {inv_hash(k) for k in config.get("clients",{}).get(client,{}).get("investigation_keys",[])}]
    return matches[0] if len(matches)==1 else "unknown"
def verified_listener(processes,sockets,port):
    if not isinstance(port,int) or not 1<=port<=65535:return False
    pids={p.get("pid") for p in processes if p.get("daemon_hint") and p.get("daemon_verified_path") and p.get("client")=="chatgpt" and p.get("linked")}
    listeners=[s for s in sockets if s.get("protocol")=="TCP" and s.get("state")=="LISTENING" and s.get("local","").rsplit(":",1)[-1]==str(port)]
    return bool(listeners) and all(s.get("local")=="127.0.0.1:"+str(port) and s.get("pid") in pids for s in listeners)
def read_line(file):
    raw=file.readline(MAX_REPLY+1)
    if not raw or len(raw)>MAX_REPLY or not raw.endswith(b"\n"):raise ValueError("invalid_reply")
    return json.loads(raw)
def exchange(port,request,token=None,request_id=None):
    with socket.create_connection(("127.0.0.1",port),timeout=2.0) as sock:
        sock.settimeout(2.5)
        with sock.makefile("rb") as response:
            if token is not None:sock.sendall(token+b"\n")
            sock.sendall(json.dumps(request,separators=(",",":")).encode()+b"\n")
            for _ in range(12):
                obj=read_line(response)
                if request_id is None or obj.get("id")==request_id:return obj
    raise ValueError("missing_response")
def unpack_tool(result):
    if not isinstance(result,dict):return {}
    for item in (result,result.get("structuredContent"),result.get("data"),result.get("result")):
        if isinstance(item,dict) and ("gate" in item or "operations" in item):return item
    content=result.get("content")
    for item in content[:3] if isinstance(content,list) else []:
        if isinstance(item,dict) and item.get("type")=="text":
            try:
                parsed=json.loads(item.get("text",""))
                if isinstance(parsed,dict) and ("gate" in parsed or "operations" in parsed):return parsed
            except (ValueError,TypeError):pass
    return {}
def safe_gate(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get("busy"),bool):return None
    holder=raw.get("holder") or {}
    if not isinstance(holder,dict):holder={}
    state=str(raw.get("state","unknown"))
    return {"state":state[:60],"kind":"confirmed","source":"Daemon local REA · rea_analysis_list","age":0,
            "busy":raw["busy"],"owner":holder.get("owner") if holder.get("owner") in CLIENTS else "unknown",
            "operation":holder.get("operation") if SAFE_TOOL.fullmatch(str(holder.get("operation") or "")) else None}
def probe_chatgpt(config,processes,sockets):
    selected=config.get("clients",{}).get("chatgpt",{})
    result={"status":"no verificado","source":"Observación local","pending":None,"gate":None,"operations":[]}
    if not selected.get("enabled",True):result["status"]="deshabilitado";return result
    port=selected.get("daemon_port",DAEMON_PORT)
    if not verified_listener(processes,sockets,port):
        result["source"]="Sin listener REA verificado";return result
    token_path=selected.get("token_file")
    if not token_path:
        result["status"]="listener detectado";result["source"]="Autenticación sin configurar";return result
    try:
        p=expand(token_path)
        with p.open("rb") as f:token=f.read(8193).strip()
        if not 8<=len(token)<=8192 or b"\n" in token or b"\r" in token:raise ValueError()
        status=exchange(port,{"hello":token.decode("utf-8"),"status":True})
        expected={p.get("pid") for p in processes if p.get("daemon_verified_path") and p.get("linked")}
        if status.get("ok") is not True or status.get("pid") not in expected:raise ValueError()
        result.update(status="daemon autenticado",source="Daemon persistente local",pending=status.get("pending") if isinstance(status.get("pending"),int) else None)
        rid=uuid.uuid4().hex
        response=exchange(port,{"jsonrpc":"2.0","id":rid,"method":"tools/call","params":{"name":"rea_analysis_list","arguments":{"limit":25},"_meta":{"io.modelcontextprotocol/protocolVersion":MCP_PROTOCOL}}},token=token,request_id=rid)
        parsed=unpack_tool(response.get("result"))
        result["gate"]=safe_gate(parsed.get("gate"))
        result["operations"]=parsed.get("operations",[]) if isinstance(parsed.get("operations"),list) else []
    except (OSError,ValueError,UnicodeError,TypeError,AttributeError):
        if result["status"]!="daemon autenticado":result.update(status="sin confirmar",source="Sondeo local no disponible")
    return result
def read_events(config, limit=150, cache=None):
    """Only sanitize bounded event records; not arbitrary runtime logs."""
    event_dir=config.get("event_dir")
    if not event_dir:return []
    root=expand(event_dir);events=[]
    try: paths=sorted(root.glob("*.jsonl"),key=lambda f:f.stat().st_mtime,reverse=True)[:12]
    except OSError:return []
    if cache is None: cache={}
    for old in list(cache):
        if old not in paths: cache.pop(old)
    for p in paths:
        try:
            info=p.stat()
            signature=(info.st_ino, info.st_mtime_ns, info.st_size, limit)
            previous=cache.get(p)
            if previous and previous[0]==signature:
                events.extend(previous[1])
                continue
            parsed=[]
            with p.open("rb") as f:
                size=f.seek(0,2);f.seek(max(0,size-256*1024))
                if size>256*1024:f.readline()
                lines=f.read(256*1024).splitlines()
            for raw in lines:
                try:
                    x=json.loads(raw)
                    if not isinstance(x,dict) or x.get("client") not in CLIENTS or x.get("type") not in ("request","response","session_start","session_end","catalog","protocol"):continue
                    tool=x.get("tool")
                    event={"client":x["client"],"type":x["type"],"tool":tool if isinstance(tool,str) and SAFE_TOOL.fullmatch(tool) else None,
                           "timestamp":str(x.get("timestamp",""))[:40],"status":x.get("status") if x.get("status") in ("completed","error") else None}
                    for field in ("duration_ms","proxy_pid","engine_pid"):
                        v=x.get(field)
                        if isinstance(v,int) and 0<=v<2**53:event[field]=v
                    if SAFE_OPERATION_ID.fullmatch(str(x.get("operation_id") or "")):event["operation_id"]=x["operation_id"]
                    if x.get("type")=="catalog":
                        count=x.get("catalog_tools"); pages=x.get("catalog_pages"); digest=x.get("catalog_sha256")
                        if isinstance(count,int) and 0<=count<2**53 and isinstance(pages,int) and 0<=pages<2**53 and re.fullmatch(r"[a-f0-9]{64}",str(digest or "")):
                            event.update(catalog_tools=count,catalog_pages=pages,catalog_sha256=digest,catalog_complete=x.get("catalog_complete") is True)
                            version=x.get("protocol_version")
                            if isinstance(version,str) and re.fullmatch(r"[0-9A-Za-z_.-]{1,40}",version):event["protocol_version"]=version
                    if x.get("type")=="protocol":
                        version=x.get("protocol_version")
                        if isinstance(version,str) and re.fullmatch(r"[0-9A-Za-z_.-]{1,40}",version):event["protocol_version"]=version
                    parsed.append(event)
                except (ValueError,AttributeError,TypeError):continue
            recent=sorted(parsed,key=lambda x:x["timestamp"],reverse=True)[:limit]
            cache[p]=(signature,recent)
            events.extend(recent)
        except OSError:continue
    return sorted(events,key=lambda x:x["timestamp"],reverse=True)[:limit]
def summarize(config,processes,connections,operations,live,events):
    result=[]
    for client in CLIENTS:
        config_client=config.get("clients",{}).get(client,{})
        ps=[p for p in processes if p.get("client")==client and p.get("linked")]
        pid_set={p["pid"] for p in ps}
        ops=[x for x in operations if x.get("client")==client]
        ev=[x for x in events if x.get("client")==client]
        cpu=[p["cpu_pct"] for p in ps if p.get("cpu_pct") is not None]
        memory=[p["memory_bytes"] for p in ps if p.get("memory_bytes") is not None]
        if client=="chatgpt":
            st=live.get("status","no verificado");source=live.get("source","Observación local");pending=live.get("pending")
        else:
            # A live proxy is local stdio evidence, not proof of a remote conversation.
            session=any(p.get("proxy_hint") for p in ps)
            st="stdio observado" if session else "procesos detectados" if ps else "no verificado"
            source="Proxy local etiquetado" if session else "Observación de procesos y diarios";pending=None
        if not config_client.get("enabled",True):st="deshabilitado"
        catalog=next((x for x in ev if x.get("type")=="catalog"),{})
        protocol=next((x.get("protocol_version") for x in ev if x.get("type")=="protocol"),None) or catalog.get("protocol_version")
        result.append({"id":client,"name":{"chatgpt":"ChatGPT","claude":"Claude","codex":"Codex"}[client],"state":st,"source":source,"pending":pending,
                       "processes":len(ps),"tunnels":sum(p["role"]=="Túnel" for p in ps),"connections":sum(c["pid"] in pid_set and c["state"]=="ESTABLISHED" for c in connections),
                       "active":sum(x.get("status") in ("running","queued") for x in ops),"failed":sum(x.get("status") in ("failed","interrupted") for x in ops),
                       "cpu_pct":min(100,round(sum(cpu),2)) if cpu else None,"memory_mb":round(sum(memory)/1048576,1) if memory else None,
                       "events":len(ev),"last_tool":next((x["tool"] for x in ev if x.get("tool")),None),
                       "catalog_tools":catalog.get("catalog_tools"),"catalog_complete":catalog.get("catalog_complete"),
                       "catalog_digest":catalog.get("catalog_sha256"),"protocol_version":protocol})
    return result
