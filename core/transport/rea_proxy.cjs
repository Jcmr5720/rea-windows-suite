'use strict';
// Transparent local MCP stdio transport. No tools, arguments, results or credentials
// are written to telemetry; only bounded metadata extracted from messages.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');
const MAX_FRAME = 8 * 1024 * 1024, MAX_EVENTS = 4 * 1024 * 1024, MAX_CATALOG_BYTES = 32 * 1024 * 1024;
const NAME = /^[A-Za-z][A-Za-z0-9_.:/-]{0,100}$/;
const OP_ID = /^[a-f0-9-]{16,64}$/i;
const validName = v => typeof v === 'string' && NAME.test(v) ? v : null;
const validOp = v => typeof v === 'string' && OP_ID.test(v) ? v : null;
function createObserver(onMessage) {
  let data = Buffer.alloc(0), disabled=false;
  return chunk => {
    if (disabled) return;
    data = Buffer.concat([data, Buffer.from(chunk)]);
    if (data.length > MAX_FRAME) { disabled=true; data=Buffer.alloc(0); return; }
    try {
      for (;;) {
        while (data.length && (data[0]===10 || data[0]===13)) data=data.subarray(1);
        if (!data.length) return;
        const marker = 'Content-Length:';
        const prefix = data.subarray(0,Math.min(marker.length,data.length)).toString('ascii').toLowerCase();
        if (marker.toLowerCase().startsWith(prefix) && data.length<marker.length) return;
        if (prefix===marker.toLowerCase()) {
          const separator=data.indexOf('\r\n\r\n');
          if (separator<0) return;
          const header=data.subarray(0,separator).toString('ascii');
          const lengthMatch=header.match(/^Content-Length:\s*(\d+)\s*$/im);
          const length=lengthMatch?Number(lengthMatch[1]):0;
          if (!length || length>MAX_FRAME) throw Error('frame');
          const end=separator+4+length;
          if (data.length<end) return;
          const body=data.subarray(separator+4,end);
          data=data.subarray(end);
          onMessage(JSON.parse(body.toString('utf8')));
        } else {
          const end=data.indexOf(10);
          if (end<0) return;
          const body=data.subarray(0,end).toString('utf8').trim();
          data=data.subarray(end+1);
          if (body) onMessage(JSON.parse(body));
        }
      }
    } catch { disabled=true; data=Buffer.alloc(0); }
  };
}
function resultStatus(msg) {
  const result=msg.result;
  if(msg.error || result?.isError) return 'error';
  return 'completed';
}
function operationId(msg) {
  const result=msg.result;
  if (!result || typeof result!=='object') return null;
  for (const obj of [result,result.structuredContent,result.data,result.result]) {
    if(obj && validOp(obj.operation_id)) return obj.operation_id;
  }
  for (const item of Array.isArray(result.content)?result.content.slice(0,2):[]) {
    if(item.type==='text' && typeof item.text==='string' && item.text.length<65536) {
      try { const ob=JSON.parse(item.text); if(validOp(ob.operation_id)) return ob.operation_id; } catch {}
    }
  }
  return null;
}
function createTracker(client, write, clock=()=>Date.now()) {
  const pending=new Map();
  const catalogNames=new Set();
  let catalogPages=0, catalogBytes=0, catalogIncomplete=false, protocolVersion=null;
  let generation=0, expected=null;
  const cursors=new Set();
  const digest=s=>crypto.createHash('sha256').update(s).digest('hex');
  function resetCatalog(incomplete=false) {
    generation++; expected=null; cursors.clear(); catalogNames.clear();
    catalogPages=0; catalogBytes=0; catalogIncomplete=incomplete;
  }
  const key=id=>typeof id+':'+JSON.stringify(id);
  const record=event=>write({v:1,client,timestamp:new Date(clock()).toISOString(),...event});
  return {
    request(msg) {
      if(!msg || !Object.hasOwn(msg,'id'))return;
      const id=key(msg.id);
      if(!pending.has(id) && pending.size>=2048)pending.delete(pending.keys().next().value);
      if(msg.method==='initialize') { pending.set(key(msg.id),{kind:'initialize'}); return; }
      if(msg.method==='tools/list') {
        if(msg.params?.cursor==null)resetCatalog();
        const cursor=typeof msg.params?.cursor==='string'?digest(msg.params.cursor):null;
        pending.set(id,{kind:'catalog',generation,cursor,continuation:msg.params?.cursor!=null}); return;
      }
      if(msg.method!=='tools/call')return;
      const tool=validName(msg.params?.name); if(!tool)return;
      const k=key(msg.id);
      const operation=msg.params?.name==='rea_analysis_start'?validName(msg.params?.arguments?.operation):null;
      pending.set(k,{tool,operation,at:clock()});
      record({type:'request',tool,operation});
    },
    response(msg) {
      if(msg?.method==='notifications/tools/list_changed'){resetCatalog();return;}
      if(!msg || !Object.hasOwn(msg,'id') || msg.method)return;
      const k=key(msg.id), req=pending.get(k); if(!req)return;
      pending.delete(k);
      if(req.kind==='initialize') {
        const value=msg.result?.protocolVersion;
        protocolVersion=typeof value==='string'&&value.length<=40?value:null;
        record({type:'protocol',protocol_version:protocolVersion});
        return;
      }
      if(req.kind==='catalog') {
        // Compare on response: a pipelined request may precede the first page.
        if(req.generation!==generation)return;
        if(req.continuation && (!expected || req.cursor!==expected))catalogIncomplete=true;
        const tools=msg.result?.tools;
        if(!Array.isArray(tools)) catalogIncomplete=true;
        else {
          catalogPages++;
          for(const item of tools) {
            if(typeof item?.name!=='string'||!NAME.test(item.name)) { catalogIncomplete=true; continue; }
            if(catalogBytes>MAX_CATALOG_BYTES) { catalogIncomplete=true; continue; }
            if(catalogNames.has(item.name)) { catalogIncomplete=true; continue; }
            catalogNames.add(item.name);catalogBytes+=Buffer.byteLength(item.name,'utf8');
            if(catalogBytes>MAX_CATALOG_BYTES) { catalogIncomplete=true; catalogNames.clear(); break; }
          }
        }
        const next=msg.result?.nextCursor;
        expected=typeof next==='string' && next.length?digest(next):null;
        if(next!=null && (!expected || cursors.has(expected) || catalogPages>=128)) {
          catalogIncomplete=true; expected=null;
        }
        if(expected)cursors.add(expected);
        else {
          const names=[...catalogNames].sort();
          record({type:'catalog',catalog_tools:names.length,catalog_sha256:crypto.createHash('sha256').update(names.join('\n')).digest('hex'),
            catalog_pages:catalogPages,catalog_complete:!catalogIncomplete,protocol_version:protocolVersion});
          resetCatalog();
        }
        return;
      }
      record({type:'response',tool:req.tool,operation:req.operation,status:resultStatus(msg),duration_ms:Math.max(0,clock()-req.at),operation_id:operationId(msg)});
    },
    record
  };
}
function main() {
  const [client, configPath]=process.argv.slice(2);
  if(!['claude','chatgpt','codex'].includes(client) || !configPath) { console.error('Usage: node rea_proxy.cjs <claude|chatgpt|codex> <config.json>');process.exitCode=2;return; }
  const config=JSON.parse(fs.readFileSync(configPath,'utf8'));
  const runtime=config.runtime || {};
  if(!runtime.mux_path || !runtime.node_path || !path.isAbsolute(runtime.mux_path) || !path.isAbsolute(runtime.node_path))throw Error('Runtime paths required');
  if(!fs.statSync(runtime.mux_path).isFile() || !fs.statSync(runtime.node_path).isFile())throw Error('Runtime unavailable');
  const base=path.join(process.env.LOCALAPPDATA||os.homedir(),'REA-Windows-Suite');
  const localPath=value=>String(value||'').replace(/%([^%]+)%/g,(_,key)=>process.env[key]||'%'+key+'%');
  const dir=config.event_dir?localPath(config.event_dir):path.join(base,'events');
  // A missing or unwritable telemetry directory must never prevent forwarding.
  try { fs.mkdirSync(dir,{recursive:true}); } catch {}
  const destination=path.join(dir,client+'-'+process.pid+'-'+Date.now()+'.jsonl');
  let size=0;
  function write(event) {
    try {
      event.proxy_pid=process.pid;
      const line=JSON.stringify(event)+'\n', bytes=Buffer.byteLength(line);
      if(size+bytes>MAX_EVENTS) return; // bounded; no rotating across a live reader
      fs.appendFileSync(destination,line,{encoding:'utf8',mode:0o600});size+=bytes;
    } catch {}  // telemetry never breaks the transport
  }
  const tracker=createTracker(client,write);
  let script=runtime.mux_path, args=[], env={...process.env};
  if(runtime.java_home) {
    if(!path.isAbsolute(runtime.java_home))throw Error('Invalid Java home');
    const javaDir=path.join(runtime.java_home,'bin');
    const javaExe=path.join(javaDir,process.platform==='win32'?'java.exe':'java');
    if(!fs.existsSync(javaExe))throw Error('Java runtime unavailable');
    env.JAVA_HOME=runtime.java_home;
    env.PATH=javaDir+path.delimiter+(env.PATH||'');
  }
  if(runtime.ghidra_home) {
    if(!path.isAbsolute(runtime.ghidra_home)||!fs.existsSync(path.join(runtime.ghidra_home,'Ghidra','application.properties')))
      throw Error('Ghidra installation unavailable');
    env.GHIDRA_INSTALL_DIR=runtime.ghidra_home;
  }
  if(client!=='chatgpt') {
    Object.assign(env,{REA_ENGINE_LABEL:client,REA_INVESTIGATION_KEY:client,REA_ANALYSIS_STORE_DIR:path.join(base,'analysis_store',client)});
  } else {
    // The user's existing stdio client adapter must already forward to its
    // persistent authenticated daemon. Never start a second ChatGPT engine.
    const adapter=config.clients?.chatgpt?.adapter_path;
    const configuredArgs=config.clients?.chatgpt?.adapter_args||[];
    if(typeof adapter!=='string'||!path.isAbsolute(adapter)||!fs.statSync(adapter).isFile()||
       (process.platform==='win32'?path.resolve(adapter).toLowerCase():path.resolve(adapter))===(process.platform==='win32'?path.resolve(runtime.mux_path).toLowerCase():path.resolve(runtime.mux_path))||
       ['rea_persistent_daemon.cjs','rea_proxy.cjs'].includes(path.basename(adapter).toLowerCase())||
       !Array.isArray(configuredArgs)||configuredArgs.some(v=>typeof v!=='string'))throw Error('Existing ChatGPT adapter required');
    script=adapter;args=configuredArgs;
  }
  const child=spawn(runtime.node_path,[script,...args],{cwd:path.dirname(script),env,stdio:['pipe','pipe','inherit'],windowsHide:true});
  tracker.record({type:'session_start',engine_pid:child.pid||null});
  const req=createObserver(tracker.request), res=createObserver(tracker.response);
  process.stdin.on('data',chunk=>req(chunk));child.stdout.on('data',chunk=>res(chunk));
  process.stdin.pipe(child.stdin);child.stdout.pipe(process.stdout,{end:false});
  child.stdin.on('error',()=>{});process.stdout.on('error',()=>{child.kill();});
  let ended=false;
  const finish=(code,signal)=>{
    if(ended)return;ended=true;
    tracker.record({type:'session_end',status:code===0?'completed':'error',exit_code:Number.isInteger(code)?code:null});
    process.stdin.unpipe(child.stdin);process.stdin.pause();process.exitCode=Number.isInteger(code)?code:1;
  };
  child.on('error',()=>finish(1));child.on('close',finish);
  for(const signal of ['SIGINT','SIGTERM'])process.once(signal,()=>{if(!ended)child.kill(signal);});
}
module.exports={createObserver,createTracker,operationId};
if(require.main===module){try{main()}catch{console.error('REA runtime/configuration unavailable. Run setup/doctor.');process.exitCode=2}}
