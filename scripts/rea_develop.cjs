'use strict';
// Only Git blobs. Never check out untrusted code or run repository hooks.
module.exports=function develop(a,{git,hash,check,home,fs,path,audit,launch}){
 const ref='refs/heads/rea/development', op=a.operation;
 const valid=p=>/^(?:tools|admin|web|native-lab)\/(?:[a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*\.(?:py|cjs|mjs|js|css|html|md)$/.test(p)&&!/(?:secret|credential|password|private|vendor|node_modules)/i.test(p);
 const refs=git(['for-each-ref','--format=%(refname)',ref]).split('\n');
 const exists=refs.includes(ref),head=git(['rev-parse',exists?ref:'origin/main']);
 if(op==='git_status')return {head,ref,exists};
 const names=git(['ls-tree','-r','--name-only',head,'--','tools','admin','web','native-lab']).split('\n').filter(valid);
 if(op==='list')return names.filter(x=>x.startsWith(a.path||'')).slice(0,200);
 if(op==='search'){
   check(typeof a.query==='string'&&a.query.length>0&&a.query.length<=128);
   return names.filter(x=>x.includes(a.query)).slice(0,200);
 }
 const p=a.path;check(typeof p==='string'&&valid(p)&&p.length<=180);
 const key=hash(p),draft=path.join(home,key+'.draft');
 const spec=head+':'+p;
 const entry=git(['ls-tree',head,'--',p]);
 if(entry)check(entry.startsWith('100644 blob ')&&Number(git(['cat-file','-s',spec]))<=60000);
 const base=entry?git(['cat-file','blob',spec],undefined,true):null;
 const pending=fs.existsSync(draft)?JSON.parse(fs.readFileSync(draft,'utf8')):null;
 const text=pending?pending.text:base,sha=text===null?'absent':hash(text);
 if(op==='read')return {text,sha256:sha,head,draft:!!pending};
 check(a.expectedSha256===sha);
 if(op==='restore'){if(pending)fs.unlinkSync(draft);return {head}}
 if(op==='git_sync'){
   check(exists&&!pending&&a.query===head);
   const changes=git(['diff','--name-only','--no-renames','origin/main',head]).split('\n');
   check(changes.includes(p)&&changes.every(valid));
   return {head,result:git(['push','--no-force','origin',head+':'+ref])};
 }
 check(!pending||pending.head===head);
 if(op==='git_commit'){
   check(pending&&a.query===head);
   const blob=git(['hash-object','-w','--stdin'],text);
   git(['read-tree',head]);git(['update-index','--add','--cacheinfo','100644',blob,p]);
   const tree=git(['write-tree','--missing-ok']);
   check(git(['diff','--name-only',head,tree])===p);
   const id=git(['commit-tree',tree,'-p',head,'-m','Update '+p]);
   git(['update-ref',ref,id,exists?head:'0'.repeat(40)]);
   fs.unlinkSync(draft);audit('commit',id);return {id};
 }
 if(['run','build','test'].includes(op)){
   check(text!==null&&/\.(?:js|cjs)$/.test(p)&&Buffer.byteLength(text)<=16000);
   return launch(text,sha);
 }
 check(op==='write'||op==='patch');
 let data=a.content;
 if(op==='patch'){
   check(typeof a.before==='string'&&a.before&&typeof a.after==='string'&&text.split(a.before).length===2);
   data=text.replace(a.before,()=>a.after);
 }
 check(typeof data==='string'&&!data.includes('\0')&&Buffer.byteLength(data)<=60000);
 const tmp=draft+'.'+require('crypto').randomUUID();
 fs.writeFileSync(tmp,JSON.stringify({head,text:data}),{flag:'wx'});fs.renameSync(tmp,draft);
 audit('draft',hash(data));return {sha256:hash(data),head};
};
