const test=require('node:test'),assert=require('node:assert/strict');
const {createObserver,createTracker}=require('../core/transport/rea_proxy.cjs');
test('observes newline + content-length frames without changing bytes',()=>{
  const messages=[];const observer=createObserver(m=>messages.push(m));
  const first=JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:'open_binary'}})+'\n';
  const body=JSON.stringify({jsonrpc:'2.0',id:1,result:{isError:false}});
  const frame=Buffer.from('Content-Length: '+Buffer.byteLength(body)+'\r\n\r\n'+body);
  observer(Buffer.from(first.slice(0,8)));observer(Buffer.from(first.slice(8)));
  observer(frame.subarray(0,7));observer(frame.subarray(7,20));observer(frame.subarray(20));
  assert.equal(messages.length,2);assert.equal(messages[0].params.name,'open_binary');assert.equal(messages[1].id,1);
});
test('attributes calls without recording args/results',()=>{
  let now=1000;const events=[];const tracker=createTracker('claude',e=>events.push(e),()=>now);
  tracker.request({id:'x',method:'tools/call',params:{name:'rea_analysis_start',arguments:{operation:'open_binary',path:'secret-path'}}});
  now+=28;
  tracker.response({id:'x',result:{structuredContent:{operation_id:'1234567890abcdef',private:'secret-result'}}});
  assert.equal(events[1].duration_ms,28);assert.equal(events[1].operation_id,'1234567890abcdef');
  assert.equal(events[1].client,'claude');assert.doesNotMatch(JSON.stringify(events),/secret/);
});
test('records dynamically paged MCP catalogs by count and digest only',()=>{
  const events=[];const tracker=createTracker('codex',e=>events.push(e));
  tracker.request({id:1,method:'initialize',params:{protocolVersion:'2026-07-28'}});
  tracker.response({id:1,result:{protocolVersion:'2026-07-28',capabilities:{tools:{}}}});
  tracker.request({id:2,method:'tools/list',params:{}});
  tracker.response({id:2,result:{tools:[{name:'alpha',description:'secret description'}],nextCursor:'secret-cursor'}});
  tracker.request({id:3,method:'tools/list',params:{cursor:'secret-cursor'}});
  tracker.response({id:3,result:{tools:[{name:'beta',inputSchema:{secret:'schema'}}]}});
  const catalog=events.find(e=>e.type==='catalog');
  assert.equal(catalog.catalog_tools,2);assert.equal(catalog.catalog_pages,2);assert.equal(catalog.catalog_complete,true);
  assert.equal(catalog.protocol_version,'2026-07-28');assert.match(catalog.catalog_sha256,/^[a-f0-9]{64}$/);
  assert.doesNotMatch(JSON.stringify(events),/secret|alpha|beta/);
});
test('malformed telemetry does not throw',()=>{
  const observer=createObserver(()=>{throw Error('unexpected')});assert.doesNotThrow(()=>observer(Buffer.from('not-json\n')));
});
test('real local proxy round trip and telemetry',()=>{
  const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),cp=require('node:child_process');
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'rea-suite-test-'));
  try {
    const mux=path.join(root,'mock.cjs');
    fs.writeFileSync(mux,"const rl=require('node:readline').createInterface({input:process.stdin});rl.on('line',line=>{const m=JSON.parse(line);process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:m.id,result:{content:[{type:'text',text:'private-result'}]}})+'\\n')});");
    const cfg=path.join(root,'config.json'),eventDir=path.join(root,'events');
    fs.writeFileSync(cfg,JSON.stringify({runtime:{node_path:process.execPath,mux_path:mux},event_dir:eventDir}));
    const req={jsonrpc:'2.0',id:'t',method:'tools/call',params:{name:'open_binary',arguments:{path:'private-input'}}};
    const result=cp.spawnSync(process.execPath,[path.join(__dirname,'../core/transport/rea_proxy.cjs'),'claude',cfg],{input:JSON.stringify(req)+'\n',encoding:'utf8',timeout:8000,env:{...process.env,LOCALAPPDATA:root}});
    assert.equal(result.status,0,result.stderr);assert.equal(JSON.parse(result.stdout).id,'t');
    const trace=fs.readdirSync(eventDir).map(f=>fs.readFileSync(path.join(eventDir,f),'utf8')).join('');
    assert.match(trace,/"client":"claude"/);assert.match(trace,/"type":"response"/);assert.doesNotMatch(trace,/private-(input|result)/);
    // Deliberately make event_dir a file, so mkdir/append must fail without breaking MCP.
    const blocked=path.join(root,'blocked-events');fs.writeFileSync(blocked,'blocked');
    fs.writeFileSync(cfg,JSON.stringify({runtime:{node_path:process.execPath,mux_path:mux},event_dir:blocked}));
    const withoutTelemetry=cp.spawnSync(process.execPath,[path.join(__dirname,'../core/transport/rea_proxy.cjs'),'claude',cfg],{input:JSON.stringify(req)+'\n',encoding:'utf8',timeout:8000,env:{...process.env,LOCALAPPDATA:root}});
    assert.equal(withoutTelemetry.status,0,withoutTelemetry.stderr);assert.equal(JSON.parse(withoutTelemetry.stdout).id,'t');
    const refused=cp.spawnSync(process.execPath,[path.join(__dirname,'../core/transport/rea_proxy.cjs'),'chatgpt',cfg],{encoding:'utf8',timeout:8000,env:{...process.env,LOCALAPPDATA:root}});
    assert.equal(refused.status,2);assert.equal(refused.stdout,'');
  } finally {fs.rmSync(root,{recursive:true,force:true});}
});
test('Codex proxy forwards an MCP catalog and child-only Java/Ghidra settings',()=>{
  const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),cp=require('node:child_process');
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'rea-codex-proxy-test-'));
  try {
    const jdk=path.join(root,'jdk25'),ghidra=path.join(root,'ghidra12');
    fs.mkdirSync(path.join(jdk,'bin'),{recursive:true});fs.writeFileSync(path.join(jdk,'bin',process.platform==='win32'?'java.exe':'java'),'fixture');
    fs.mkdirSync(path.join(ghidra,'Ghidra'),{recursive:true});fs.writeFileSync(path.join(ghidra,'Ghidra','application.properties'),'application.version=12.2');
    const mux=path.join(root,'mock.cjs');
    fs.writeFileSync(mux,"const rl=require('node:readline').createInterface({input:process.stdin});rl.on('line',line=>{const m=JSON.parse(line);let result;if(m.method==='initialize')result={protocolVersion:'2026-07-28'};else if(m.method==='tools/list')result=m.params?.cursor?{tools:[{name:'second'}]}:{tools:[{name:'first'}],nextCursor:'cursor-private'};else result={env:{java:process.env.JAVA_HOME,ghidra:process.env.GHIDRA_INSTALL_DIR}};process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:m.id,result})+'\\n')});");
    const cfg=path.join(root,'config.json'),eventDir=path.join(root,'events');
    fs.writeFileSync(cfg,JSON.stringify({runtime:{node_path:process.execPath,mux_path:mux,java_home:jdk,ghidra_home:ghidra},event_dir:eventDir}));
    const requests=[{id:1,method:'initialize',params:{protocolVersion:'2026-07-28'}},{id:2,method:'tools/list',params:{}},{id:3,method:'tools/list',params:{cursor:'cursor-private'}},{id:4,method:'tools/call',params:{name:'inspect_artifact',arguments:{token:'private'}}}];
    const input=requests.map(x=>JSON.stringify({jsonrpc:'2.0',...x})).join('\n')+'\n';
    const result=cp.spawnSync(process.execPath,[path.join(__dirname,'../core/transport/rea_proxy.cjs'),'codex',cfg],{input,encoding:'utf8',timeout:8000,env:{...process.env,LOCALAPPDATA:root}});
    assert.equal(result.status,0,result.stderr);const responses=result.stdout.trim().split(/\r?\n/).map(JSON.parse);
    assert.deepEqual(responses.map(x=>x.id),[1,2,3,4]);assert.equal(responses[3].result.env.java,jdk);assert.equal(responses[3].result.env.ghidra,ghidra);
    const events=fs.readdirSync(eventDir).map(f=>fs.readFileSync(path.join(eventDir,f),'utf8')).join('');
    const catalog=events.split(/\r?\n/).filter(Boolean).map(JSON.parse).find(x=>x.type==='catalog');
    assert.equal(catalog.client,'codex');assert.equal(catalog.catalog_tools,2);assert.equal(catalog.catalog_pages,2);assert.equal(catalog.catalog_complete,true);
    assert.doesNotMatch(events,/cursor-private|private|first|second|jdk25|ghidra12/);
  } finally {fs.rmSync(root,{recursive:true,force:true});}
});

test('rejects stale, cyclic and orphaned catalog telemetry without logging cursors',()=>{
  const events=[], t=createTracker('codex',e=>events.push(e));
  const page=(id,cursor)=>t.request({id,method:'tools/list',params:{cursor}});
  const reply=(id,name,nextCursor)=>t.response({id,result:{tools:[{name}],nextCursor}});
  page(1);page(2);reply(1,'old');reply(2,'new');
  page(3,'private');reply(3,'partial');
  page(4);reply(4,'one','private');page(5,'private');reply(5,'two','private');
  page(6);t.response({method:'notifications/tools/list_changed'});reply(6,'stale');
  page(7);reply(7,'fresh');
  assert.deepEqual(events.map(e=>[e.catalog_tools,e.catalog_complete]),[[1,true],[1,false],[2,false],[1,true]]);
  assert.doesNotMatch(JSON.stringify(events),/private|partial|stale|fresh/);
});
