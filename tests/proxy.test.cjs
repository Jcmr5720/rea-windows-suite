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
