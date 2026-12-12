"""Create a portable archive from an explicit allowlist, not arbitrary local files."""
from pathlib import Path
import argparse
import hashlib
import json
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]
SELECTED=("setup/discover.py","setup/supervise.py","docs/OPERATIONS.md","README.md","VERSION","INICIAR.cmd","CONFIGURAR.cmd","DEMO.cmd","DOCTOR.cmd","apps/dashboard/dashboard.html","apps/dashboard/monitor.py","apps/dashboard/rea_clients.py","apps/dashboard/src/ProcessCollector.cs","apps/dashboard/src/net_probe.rs","config/defaults.json","core/transport/rea_proxy.cjs","setup/configure.py","setup/doctor.py","setup/runtime_support.py","setup/update.py","setup/store_backup.py","setup/install_toolchain.ps1","docs/ARCHITECTURE.md","docs/RECOVERY.md","docs/SECURITY.md","docs/THIRD_PARTY.md","docs/images/rea-windows-suite.svg","docs/images/dashboard-overview.jpg","docs/images/dashboard-operations.jpg","docs/images/dashboard-mcp.jpg","CHANGELOG.md","SECURITY.md","CONTRIBUTING.md","scripts/capture_demo.py")
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--include-native",action="store_true");args=parser.parse_args()
    dest=ROOT/"dist"/("REA-Windows-Suite-"+(ROOT/"VERSION").read_text().strip()+"-Portable.zip")
    dest.parent.mkdir(exist_ok=True)
    with ZipFile(dest,"w",ZIP_DEFLATED) as archive:
        for relative in SELECTED:
            source=ROOT/relative
            if not source.is_file():raise FileNotFoundError(relative)
            archive.write(source,"REA-Windows-Suite/"+relative)
        if args.include_native:
            manifest={}
            for name in ("ProcessCollector.exe","net_probe.exe"):
                source=ROOT/"build"/name
                if not source.is_file() or not 1<=source.stat().st_size<=50*1024*1024:raise FileNotFoundError(name)
                payload=source.read_bytes()
                if not payload.startswith(b"MZ"):raise ValueError("Not a Windows executable: "+name)
                manifest[name]=hashlib.sha256(payload).hexdigest()
                archive.writestr("REA-Windows-Suite/apps/dashboard/bin/"+name,payload)
            archive.writestr("REA-Windows-Suite/apps/dashboard/bin/manifest.json",json.dumps(manifest,indent=2))
    with ZipFile(dest) as archive:
        if archive.testzip():raise RuntimeError("Archive verification failed.")
    print(dest.name)
if __name__=="__main__":main()
