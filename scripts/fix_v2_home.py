from pathlib import Path
import sys,shutil
p=Path(sys.argv[1])/'v2'/'activate_when_safe.ps1'
s=p.read_text(encoding='utf-8-sig')
old='if ($proc.CommandLine -notlike "*$v2Home*")'
new="""$scriptPath = Join-Path $PSScriptRoot 'rea_v2_daemon.cjs'
  if ($proc.CommandLine -notmatch ('\\s"?' + [regex]::Escape($scriptPath) + '"?\\s*$') -or $v2Status.pid -ne $daemonPid)"""
if old in s:
 s=s.replace(old,new).replace("$($PSScriptRoot.Replace('\\','\\\\'))","$PSScriptRoot").replace('hello:process.argv[1]',"hello:require('fs').readFileSync(process.argv[1],'utf8').trim()").replace('" $tok 2>$null','" $daemonKeyFile 2>$null')
 if not p.with_suffix('.before-home').exists():shutil.copy2(p,p.with_suffix('.before-home'))
 p.write_text(s,encoding='utf-8-sig')
elif new not in s:raise SystemExit('Unexpected activation guard')
