"""Safe, read-only checks for Java and Ghidra used by the REA analysis runtime."""
import os
from pathlib import Path
import re
import shutil
import subprocess

def java_home(configured="", environ=None):
    env=environ if environ is not None else os.environ
    value=configured or env.get("JAVA_HOME") or ""
    if value:
        root=Path(os.path.expandvars(value)).expanduser()
        if (root/"bin"/"java.exe").is_file() or (root/"bin"/"java").is_file():return root
    command=shutil.which("java")
    if command:
        p=Path(command).resolve()
        return p.parent.parent
    return None

def java_version(home, timeout=5):
    if not home:return None
    binary=Path(home)/"bin"/"java.exe"
    if not binary.is_file():binary=Path(home)/"bin"/"java"
    try:
        result=subprocess.run([str(binary),"-version"],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True,text=True,timeout=timeout,check=False)
        match=re.search(r'(?:version\s+|openjdk\s+)(?:"?)(\d+)(?:[.\"+_-]|\s)',result.stderr+result.stdout,re.I)
        return int(match.group(1)) if match else None
    except (OSError,subprocess.TimeoutExpired):return None

def ghidra_info(home):
    if not home:return None
    root=Path(os.path.expandvars(str(home))).expanduser()
    props=root/"Ghidra"/"application.properties"
    runner=root/"ghidraRun.bat"
    if not props.is_file() or not runner.is_file():return None
    try:
        text=props.read_text(encoding="utf-8",errors="replace")
        match=re.search(r"^application\.version\s*=\s*([0-9]+(?:\.[0-9]+){1,3})\s*$",text,re.M)
        return {"version":match.group(1) if match else None,"root":root}
    except OSError:return None

def inspect(runtime=None,environ=None):
    runtime=runtime or {};env=environ if environ is not None else os.environ
    jhome=java_home(runtime.get("java_home", ""),env)
    jversion=java_version(jhome) if jhome else None
    ghome=runtime.get("ghidra_home") or env.get("GHIDRA_INSTALL_DIR")
    ginfo=ghidra_info(ghome) if ghome else None
    if ghome:
        compatible=bool(jversion is not None and jversion>=25 and ginfo and ginfo.get("version") and
                        tuple(map(int,ginfo["version"].split(".")))>= (12,2))
    else:
        compatible=jversion is None or jversion>=25
    return {"java_home":str(jhome) if jhome else None,"java_major":jversion,
            "ghidra_version":ginfo.get("version") if ginfo else None,
            "ghidra_home":str(ginfo["root"]) if ginfo else None,"compatible":compatible}

def active_java_status(runtime,raw_processes,classified_processes):
    configured=runtime.get("java_home")
    if not configured:return {"status":"not_configured","count":0}
    owned={p.get("pid") for p in classified_processes if p.get("linked") and p.get("client") in ("chatgpt","claude","codex")}
    java=[p for p in raw_processes if p.get("pid") in owned and str(p.get("name","")).lower() in ("java.exe","javaw.exe","java")]
    if not java:return {"status":"not_observed","count":0}
    expected=Path(os.path.expandvars(configured)).expanduser().resolve()
    for process in java:
        binary=process.get("java_path")
        if not binary:return {"status":"unknown","count":len(java)}
        try:
            actual=Path(binary).resolve()
            actual.relative_to(expected)
        except (OSError,ValueError):return {"status":"mismatch","count":len(java)}
    return {"status":"match","count":len(java)}
