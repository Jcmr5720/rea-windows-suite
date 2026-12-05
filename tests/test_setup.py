import json
from pathlib import Path
import tempfile
import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"setup"))
import runtime_support
import store_backup
import update

class SetupTests(unittest.TestCase):
    def make_archive(self,root,version="0.2.0"):
        import zipfile
        path=Path(root)/"portable.zip"
        with zipfile.ZipFile(path,"w") as z:
            for name,value in {"README.md":"docs","VERSION":version,"INICIAR.cmd":"@echo off","CONFIGURAR.cmd":"@echo off","DOCTOR.cmd":"@echo off","DEMO.cmd":"@echo off"}.items():
                z.writestr("REA-Windows-Suite/"+name,value)
        return path

    def test_clean_install_upgrade_and_rollback_preserves_external_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=self.make_archive(root);dest=root/"suite"
            config=root/"user-config.json";config.write_text('{"credential_path":"external-only"}')
            store=root/"analysis-store";store.mkdir();(store/"op.json").write_text("persistent")
            first=update.install(archive,dest)
            self.assertEqual(first["version"],"0.2.0");self.assertTrue((dest/"VERSION").is_file())
            self.assertIsNone(first["rollback"])
            (dest/"legacy-local.txt").write_text("prior install")
            (dest/"config").mkdir();(dest/"config"/"config.json").write_text('{"keep":"local"}')
            (dest/"analysis_store").mkdir();(dest/"analysis_store"/"evidence.json").write_text("keep-local-analysis")
            second=update.install(archive,dest)
            backup=Path(second["rollback"])
            self.assertTrue((backup/"legacy-local.txt").is_file())
            self.assertEqual(json.loads((dest/"config"/"config.json").read_text())["keep"],"local")
            self.assertEqual((dest/"analysis_store"/"evidence.json").read_text(),"keep-local-analysis")
            self.assertEqual(config.read_text(),'{"credential_path":"external-only"}')
            self.assertEqual((store/"op.json").read_text(),"persistent")
            restored=root/"rollback-restored"
            update.rollback(backup,restored)
            self.assertEqual((restored/"legacy-local.txt").read_text(),"prior install")

    def test_rejects_traversal_before_replacing_install(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/"suite";dest.mkdir();marker=dest/"old.txt";marker.write_text("keep")
            bad=root/"bad.zip"
            with zipfile.ZipFile(bad,"w") as z:
                z.writestr("REA-Windows-Suite/../escape.txt","bad")
            with self.assertRaises(ValueError):update.install(bad,dest)
            self.assertEqual(marker.read_text(),"keep");self.assertFalse((root/"escape.txt").exists())

    def test_analysis_store_snapshot_verify_restore_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/"store";source.mkdir();(source/"nested").mkdir()
            (source/"nested"/"evidence.json").write_text('{"private":"local"}')
            snap=root/"backup";report=store_backup.snapshot(source,snap)
            self.assertEqual(report["files"],1);self.assertTrue(store_backup.verify(snap)["valid"])
            restored=root/"restored";store_backup.restore(snap,restored)
            self.assertEqual((restored/"nested"/"evidence.json").read_text(),'{"private":"local"}')
            (snap/"nested"/"evidence.json").write_text("changed")
            with self.assertRaises(ValueError):store_backup.verify(snap)

    def test_java_25_and_ghidra_12_2_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/"jdk";java=home/"bin"/"java.exe";java.parent.mkdir(parents=True);java.write_text("")
            ghidra=root/"ghidra";(ghidra/"Ghidra").mkdir(parents=True);(ghidra/"ghidraRun.bat").write_text("")
            (ghidra/"Ghidra"/"application.properties").write_text("application.version=12.2\n")
            mock=SimpleNamespace(returncode=0,stdout="",stderr='openjdk version "25.0.5"')
            with patch.object(runtime_support.subprocess,"run",return_value=mock):
                data=runtime_support.inspect({"java_home":str(home),"ghidra_home":str(ghidra)},environ={})
            self.assertEqual(data["java_major"],25);self.assertEqual(data["ghidra_version"],"12.2");self.assertTrue(data["compatible"])
            with patch.object(runtime_support.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="",stderr='openjdk version "21.0.9"')):
                self.assertFalse(runtime_support.inspect({"java_home":str(home),"ghidra_home":str(ghidra)},environ={})["compatible"])
            processes=[{"pid":77,"name":"java.exe","java_path":str(home/"bin"/"java.exe")}]
            linked=[{"pid":77,"linked":True,"client":"claude"}]
            self.assertEqual(runtime_support.active_java_status({"java_home":str(home)},processes,linked)["status"],"match")
            processes[0]["java_path"]=str(root/"jdk21"/"bin"/"java.exe")
            self.assertEqual(runtime_support.active_java_status({"java_home":str(home)},processes,linked)["status"],"mismatch")

if __name__=="__main__":unittest.main()
