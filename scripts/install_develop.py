from pathlib import Path
import shutil,sys,subprocess
root=Path(sys.argv[1]).resolve()
p=root/'rea_workspace.cjs'
s=p.read_text()
if 'rea_develop.cjs' not in s:
 start=s.index('  const d=fs.mkdtempSync')
 end=s.index('\n }',start)
 block=s[start:end]
 s=s[:start]+'  return launch(old,sha);'+s[end:]
 pos=s.index(' const dir=')
 s=s[:pos]+" function launch(old,sha){\n"+block+"\n }\n if(a.repo==='mu-libre-dev')return require('./rea_develop.cjs')(a,{git,hash,check,home,fs,path,audit,launch});\n"+s[pos:]
 s=s.replace("enum:['mu-libre']","enum:['mu-libre','mu-libre-dev']").replace("a.repo==='mu-libre'","['mu-libre','mu-libre-dev'].includes(a.repo)").replace('function git(args,input)','function git(args,input,raw=false)').replace('return p.stdout.trim()','return raw?p.stdout:p.stdout.trim()').replace('maxBuffer:65536','maxBuffer:1048576')
if "startsWith('dev/')" not in s:
 s=s.replace(" const op=a.operation;", " if(a.repo==='mu-libre'&&typeof a.path==='string'&&a.path.startsWith('dev/'))a={...a,repo:'mu-libre-dev',path:a.path.slice(4)};\n const op=a.operation;")
b=root/'bridge.js'
t=b.read_text()
i=t.index("rea_workspace:{description:'")+len("rea_workspace:{description:'")
j=t.index("',inputSchema:workspace.schema",i)
t=t[:i]+"mu-libre with dev/ path prefix or mu-libre-dev: authorized source paths in tools/admin/web/native-lab. list prefix path, search filenames by query, read SHA256, write/patch drafts with expectedSha256 or absent. git_commit/git_sync require query=head and expectedSha256, only rea/development. JS/CJS isolated jobs up to 16KB. mu-libre retains case_name.cjs acceptance."+t[j:]
for f,data in [(root/'rea_develop.cjs',Path(__file__).with_name('rea_develop.cjs').read_text()),(p,s),(b,t)]:
 subprocess.run(['node','--check','-'],input=data.encode(),check=True)
 if f.exists() and not f.with_suffix('.predev').exists():shutil.copy2(f,f.with_suffix('.predev'))
 tmp=f.with_suffix('.devtmp')
 with tmp.open('x',encoding='utf8') as out:out.write(data)
 tmp.replace(f)
