"""Install a verified portable ZIP with an adjacent rollback directory."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import uuid
import zipfile

ROOT_PREFIX="REA-Windows-Suite/"
REQUIRED={"README.md","VERSION","INICIAR.cmd","CONFIGURAR.cmd","DOCTOR.cmd","DEMO.cmd"}
VERSION_RE=re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
MAX_MEMBERS=50000
MAX_UNPACKED=4*1024*1024*1024
PRESERVE_FILES=("config/config.json","config.local.json","claude-mcp.generated.json","codex-mcp.generated.toml","chatgpt-transport.generated.json")
PRESERVE_DIRS=("analysis_store","events")

def safe_component(part):
    stem=part.split(".",1)[0].upper()
    return (part not in ("", ".", "..") and not part.endswith(("."," ")) and ":" not in part
            and stem not in {"CON","PRN","AUX","NUL",*("COM"+str(i) for i in range(1,10)),*("LPT"+str(i) for i in range(1,10))})

def cleanup_stage(stage,parent,prefix):
    if stage.exists() and not stage.is_symlink() and stage.parent.resolve()==parent.resolve() and stage.name.startswith(prefix):
        def repair_and_retry(function,path,error):
            try:Path(path).chmod(stat.S_IWRITE|stat.S_IREAD|stat.S_IEXEC);function(path)
            except OSError:raise error[1]
        shutil.rmtree(stage,onerror=repair_and_retry)

def inspect_archive(archive):
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist())>MAX_MEMBERS:raise ValueError("El paquete contiene demasiadas entradas.")
        files={};names=set();folded=set();total=0
        for info in z.infolist():
            name=info.filename
            if not name.startswith(ROOT_PREFIX) or "\\" in name:raise ValueError("Ruta de paquete inválida.")
            relative=name[len(ROOT_PREFIX):]
            p=PurePosixPath(relative)
            if not relative or p.is_absolute() or any(not safe_component(part) for part in p.parts):raise ValueError("Ruta de paquete inválida.")
            if relative in names:raise ValueError("El paquete contiene rutas duplicadas.")
            key=relative.rstrip("/").casefold()
            if key in folded:raise ValueError("El paquete contiene rutas que colisionan en Windows.")
            folded.add(key)
            names.add(relative)
            mode=(info.external_attr>>16)&0xFFFF
            if mode and (mode&0o170000)==0o120000:raise ValueError("El paquete contiene enlaces simbólicos.")
            if not info.is_dir():
                total+=info.file_size
                if total>MAX_UNPACKED:raise ValueError("El paquete excede el tamaño de extracción permitido.")
                files[relative]=info
        if not REQUIRED.issubset(files):raise ValueError("El paquete está incompleto.")
        version=z.read(ROOT_PREFIX+"VERSION").decode("utf-8-sig").strip()
        if not VERSION_RE.fullmatch(version):raise ValueError("Versión de paquete inválida.")
        manifest_name="apps/dashboard/bin/manifest.json"
        native={n for n in files if n.startswith("apps/dashboard/bin/")}
        if native:
            if native!={manifest_name,"apps/dashboard/bin/ProcessCollector.exe","apps/dashboard/bin/net_probe.exe"}:
                raise ValueError("Payload nativo incompleto.")
            manifest=json.loads(z.read(ROOT_PREFIX+manifest_name))
            if set(manifest)!={"ProcessCollector.exe","net_probe.exe"}:raise ValueError("Manifiesto nativo inválido.")
            for name,digest in manifest.items():
                payload=z.read(ROOT_PREFIX+"apps/dashboard/bin/"+name)
                if not payload.startswith(b"MZ") or hashlib.sha256(payload).hexdigest()!=digest:raise ValueError("La integridad del payload nativo no coincide.")
        return version

def install(archive,destination):
    archive=Path(archive).resolve();raw_dest=Path(destination).expanduser().absolute()
    if not raw_dest.name:raise ValueError("No se puede usar la raíz del volumen como destino.")
    version=inspect_archive(archive)
    raw_dest.parent.mkdir(parents=True,exist_ok=True)
    dest=raw_dest.parent.resolve()/raw_dest.name
    if dest.exists() and (dest.is_symlink() or not dest.is_dir()):raise ValueError("El destino debe ser una carpeta normal.")
    if dest.exists() and any(dest.iterdir()) and not ((dest/"VERSION").is_file() and (dest/"README.md").is_file()):raise ValueError("El destino contiene datos y no parece una instalación REA; no se reemplazó.")
    stage=dest.parent/("."+dest.name+".stage-"+uuid.uuid4().hex)
    backup=dest.parent/(dest.name+".rollback-"+uuid.uuid4().hex[:12]) if dest.exists() else None
    try:
        stage.mkdir()
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if info.is_dir():continue
                relative=info.filename[len(ROOT_PREFIX):]
                target=stage.joinpath(*PurePosixPath(relative).parts)
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as src,target.open("wb") as out:shutil.copyfileobj(src,out,1024*1024)
        if dest.exists():
            for relative in PRESERVE_FILES:
                source=dest/relative
                if source.is_symlink():raise ValueError("Hay un enlace en la configuración local; actualización cancelada.")
                if source.is_file():
                    target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            for relative in PRESERVE_DIRS:
                source=dest/relative
                if source.is_symlink():raise ValueError("Hay un enlace en los datos locales; actualización cancelada.")
                if source.is_dir():
                    if any(p.is_symlink() for p in source.rglob("*")):raise ValueError("Hay un enlace dentro de los datos locales; actualización cancelada.")
                    shutil.copytree(source,stage/relative)
        if dest.exists():dest.replace(backup)
        try:stage.replace(dest)
        except OSError:
            if backup and backup.exists():backup.replace(dest)
            raise
        return {"version":version,"destination":str(dest),"rollback":str(backup) if backup else None}
    finally:
        cleanup_stage(stage,dest.parent,"."+dest.name+".stage-")

def rollback(backup,destination):
    backup=Path(backup).expanduser().absolute();dest=Path(destination).expanduser().absolute()
    if not backup.is_dir() or backup.is_symlink():raise ValueError("La copia de rollback no es una carpeta válida.")
    if not ((backup/"VERSION").is_file() and (backup/"README.md").is_file()):raise ValueError("La carpeta no parece un respaldo de REA Windows Suite.")
    if not dest.name:raise ValueError("No se puede usar la raíz del volumen como destino.")
    if dest.exists():raise ValueError("Para evitar sobrescribir datos, el destino de rollback debe estar vacío o ausente.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    backup.replace(dest)
    return str(dest)

def main():
    p=argparse.ArgumentParser(description="Instalador portable con respaldo y rollback")
    p.add_argument("archive",type=Path,nargs="?");p.add_argument("--destination",type=Path)
    p.add_argument("--rollback",type=Path);p.add_argument("--restore-to",type=Path)
    a=p.parse_args()
    try:
        if a.rollback:
            if not a.restore_to:raise ValueError("Indica --restore-to para rollback.")
            result=rollback(a.rollback,a.restore_to);print("Rollback restaurado.");return 0
        if not a.archive or not a.destination:raise ValueError("Indica ZIP y --destination.")
        result=install(a.archive,a.destination)
        print("REA Windows Suite "+result["version"]+" instalado.")
        if result["rollback"]:print("Rollback guardado: "+Path(result["rollback"]).name)
        return 0
    except (OSError,ValueError,zipfile.BadZipFile,KeyError,TypeError,json.JSONDecodeError) as e:
        print("Instalación no aplicada: "+(str(e) if isinstance(e,ValueError) else type(e).__name__))
        return 2
if __name__=="__main__":raise SystemExit(main())
