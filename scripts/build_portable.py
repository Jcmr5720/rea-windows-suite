"""Create a portable archive from an explicit allowlist, not arbitrary local files."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]
SELECTED=("README.md","VERSION","INICIAR.cmd","CONFIGURAR.cmd","DEMO.cmd","DOCTOR.cmd","apps/dashboard/dashboard.html","apps/dashboard/monitor.py","apps/dashboard/rea_clients.py","apps/dashboard/src/ProcessCollector.cs","apps/dashboard/src/net_probe.rs","config/defaults.json","core/transport/rea_proxy.cjs","setup/configure.py","setup/doctor.py","docs/ARCHITECTURE.md","docs/SECURITY.md")
def main():
    dest=ROOT/"dist"/("REA-Windows-Suite-"+(ROOT/"VERSION").read_text().strip()+"-Portable.zip")
    dest.parent.mkdir(exist_ok=True)
    with ZipFile(dest,"w",ZIP_DEFLATED) as archive:
        for relative in SELECTED:
            source=ROOT/relative
            if not source.is_file():raise FileNotFoundError(relative)
            archive.write(source,"REA-Windows-Suite/"+relative)
    with ZipFile(dest) as archive:
        if archive.testzip():raise RuntimeError("Archive verification failed.")
    print(dest.name)
if __name__=="__main__":main()
