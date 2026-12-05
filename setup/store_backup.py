"""Create/verify a private content-verified snapshot of an analysis store."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

MANIFEST="rea-store-backup-manifest.json"
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def cleanup_stage(stage,parent,prefix):
    if stage.exists() and not stage.is_symlink() and stage.parent.resolve()==parent.resolve() and stage.name.startswith(prefix):
        def repair_and_retry(function,path,error):
            try:os.chmod(path,stat.S_IWRITE|stat.S_IREAD|stat.S_IEXEC);function(path)
            except OSError:raise error[1]
        shutil.rmtree(stage,onerror=repair_and_retry)

def snapshot(source,destination):
    source=Path(source).expanduser().resolve();raw_dest=Path(destination).expanduser().absolute()
    if not raw_dest.name:raise ValueError("No se puede usar la raíz del volumen como respaldo.")
    dest=raw_dest.parent.resolve()/raw_dest.name
    if not source.is_dir():raise ValueError("El origen no es un directorio.")
    if source==dest or source in dest.parents or dest in source.parents:raise ValueError("Origen y respaldo deben ser carpetas independientes.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() or dest.is_symlink():raise ValueError("El destino del respaldo ya existe.")
    stage=Path(tempfile.mkdtemp(prefix=".rea-store-",dir=dest.parent));records=[]
    try:
        for item in sorted(source.rglob("*")):
            rel=item.relative_to(source)
            if item.is_symlink():raise ValueError("El almacén contiene enlaces; respaldo cancelado sin seguirlos.")
            if item.is_dir():continue
            if not item.is_file():raise ValueError("El almacén contiene un tipo de archivo no admitido.")
            if rel.as_posix()==MANIFEST:raise ValueError("El origen contiene el nombre reservado del manifiesto.")
            before=item.stat();target=stage/rel;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(item,target)
            after=item.stat()
            if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns or digest(item)!=digest(target):
                raise ValueError("El almacén cambió durante el respaldo; vuelve a intentarlo cuando esté inactivo.")
            records.append({"path":rel.as_posix(),"size":after.st_size,"sha256":digest(target)})
        manifest={"schema_version":1,"files":records}
        (stage/MANIFEST).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        stage.replace(dest)
        return {"files":len(records),"bytes":sum(x["size"] for x in records),"sha256":digest(dest/MANIFEST)}
    finally:
        cleanup_stage(stage,dest.parent,".rea-store-")

def verify(snapshot_dir):
    root=Path(snapshot_dir).expanduser().resolve();manifest_path=root/MANIFEST
    if manifest_path.is_symlink() or not manifest_path.is_file():raise ValueError("Manifiesto ausente o no válido.")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version")!=1 or not isinstance(manifest.get("files"),list):raise ValueError("Manifiesto inválido.")
    seen=set();total=0
    for row in manifest["files"]:
        if not isinstance(row,dict):raise ValueError("Manifiesto inválido.")
        rel=Path(row["path"])
        key=rel.as_posix().casefold()
        if rel.is_absolute() or ".." in rel.parts or key in seen or type(row.get("size")) is not int or row["size"]<0 or not isinstance(row.get("sha256"),str) or not re.fullmatch(r"[a-f0-9]{64}",row["sha256"]):raise ValueError("Ruta de manifiesto inválida.")
        seen.add(key);path=root
        for part in rel.parts:
            path=path/part
            if path.is_symlink():raise ValueError("La verificación del respaldo falló.")
        if not path.is_file() or path.stat().st_size!=row["size"] or digest(path)!=row["sha256"]:raise ValueError("La verificación del respaldo falló.")
        total+=row["size"]
    return {"files":len(seen),"bytes":total,"valid":True}

def restore(snapshot_dir,destination):
    source=Path(snapshot_dir).expanduser().resolve();raw_dest=Path(destination).expanduser().absolute()
    if not raw_dest.name:raise ValueError("No se puede usar la raíz del volumen como restore.")
    dest=raw_dest.parent.resolve()/raw_dest.name
    report=verify(source)
    if source==dest or source in dest.parents or dest in source.parents:raise ValueError("El restore debe quedar fuera del respaldo fuente.")
    if dest.exists() or dest.is_symlink():raise ValueError("Restore requiere un destino ausente; no sobrescribe datos.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".rea-store-restore-",dir=dest.parent))
    try:
        manifest=json.loads((source/MANIFEST).read_text(encoding="utf-8"))
        for row in manifest["files"]:
            rel=Path(row["path"]);out=stage/rel;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/rel,out)
        stage.replace(dest)
        return report
    finally:
        cleanup_stage(stage,dest.parent,".rea-store-restore-")

def main():
    p=argparse.ArgumentParser(description="Respaldo verificable de almacenes REA; no recopila ni transmite datos")
    p.add_argument("source",type=Path,nargs="?");p.add_argument("destination",type=Path,nargs="?")
    p.add_argument("--verify",type=Path);p.add_argument("--restore",type=Path);p.add_argument("--restore-to",type=Path)
    a=p.parse_args()
    try:
        if a.verify:result=verify(a.verify)
        elif a.restore:
            if not a.restore_to:raise ValueError("Indica --restore-to.")
            result=restore(a.restore,a.restore_to)
        else:
            if not a.source or not a.destination:raise ValueError("Indica origen y destino del respaldo.")
            result=snapshot(a.source,a.destination)
        print("Respaldo verificado: "+str(result["files"])+" archivos, "+str(result["bytes"])+" bytes.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,json.JSONDecodeError) as e:
        print("Operación de almacén no aplicada: "+(str(e) if isinstance(e,ValueError) else type(e).__name__))
        return 2
if __name__=="__main__":raise SystemExit(main())
