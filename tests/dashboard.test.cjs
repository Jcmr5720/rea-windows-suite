const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),cp=require('node:child_process');
test('dashboard renders independently attributed clients and filtered activity',()=>{
 const home=path.resolve(__dirname,'..');
 const python=process.env.PYTHON_BIN||'python';
 const sample=JSON.parse(cp.execFileSync(python,[path.join(home,'apps/dashboard/monitor.py'),'--demo','--once'],{encoding:'utf8'}));
 const html=fs.readFileSync(path.join(home,'apps/dashboard/dashboard.html'),'utf8');
 let script=html.match(/<script>([\s\S]*?)<\/script>/)[1].replace('refresh();setInterval(refresh,2000);','');
 const nodes=new Map();
 const make=()=>({textContent:'',innerHTML:'',className:'',value:'',dataset:{},setAttribute(){},addEventListener(){}});
 const doc={getElementById(id){if(!nodes.has(id))nodes.set(id,make());return nodes.get(id)},querySelectorAll(){return []}};
 const ctx=vm.createContext({document:doc,sample});
 vm.runInContext(script+'\nrender(sample);',ctx);
 assert.match(nodes.get('client_grid').innerHTML,/ChatGPT/);assert.match(nodes.get('client_grid').innerHTML,/Claude/);
 assert.match(nodes.get('mode').innerHTML,/DEMO/);
 vm.runInContext("current='events';renderDetail();",ctx);
 assert.match(nodes.get('detail').innerHTML,/rea_analysis_start/);
 vm.runInContext("current='operations';renderDetail();el('search').value='interrupted';renderDetail();",ctx);
 assert.match(nodes.get('detail').innerHTML,/worker_job_assignment_failed/);assert.doesNotMatch(nodes.get('detail').innerHTML,/list_frida_devices/);
});
