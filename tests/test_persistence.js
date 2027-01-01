'use strict';
// Test the exact served page's persistence functions with no actual browser or network.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'..','app','index.html'),'utf8');
const template=fs.readFileSync(path.join(__dirname,'..','app','page.template.html'),'utf8');
const seed=html.match(/<script id="seed" type="application\/json">(.*?)<\/script>/s)[1];
assert.equal(template.replace('__CATALOG__',seed),html);
const js=html.match(/<script>\s*('use strict';.*?)<\/script>/s)[1];
const definitions=js.slice(0,js.indexOf("$('claimsMore').onclick"));
const makeState=(revision=0,status='Backlog')=>({schema:1,revision,catalog:{schema:1,games:[{id:'synthetic',title:'Fictional title',store:'Steam',priority:'Worth Trying',tags:[],history:false}]},progress:{synthetic:{status,date:'2026-01-01'}},claims:[],claim_sync:{}});
const response=(status,data)=>({status,ok:status>=200&&status<300,json:async()=>data});
function harness({saved=null,readError=false,writeError=false,responses=[]}={}){
 const fields={mode:{},notice:{},importBtn:{},exportBtn:{}};
 const actions={reads:[],writes:[],fetch:[],render:0,moods:0};
 const localStorage={
  getItem(key){actions.reads.push(key);if(readError)throw Error('denied');return key==='backlog-buster-v1'&&saved?JSON.stringify(saved):null},
  setItem(key,value){actions.writes.push({key,value});if(writeError)throw Error('quota exceeded')}
 };
 const fetch=async(url,opts)=>{actions.fetch.push({url,opts});assert.equal(url,'/api/state');assert.ok(responses.length,'unexpected request');const x=responses.shift();if(x instanceof Error)throw x;return x};
 const sandbox={document:{getElementById:id=>id==='seed'?{textContent:seed}:fields[id]},localStorage,fetch,recordRender:()=>actions.render++,recordMoods:()=>actions.moods++};
 vm.createContext(sandbox);vm.runInContext(definitions,sandbox);
 vm.runInContext('render=recordRender;function initMoods(){recordMoods()}',sandbox);
 function run(expression){return vm.runInContext(expression,sandbox)}
 function current(){return JSON.parse(run('JSON.stringify(state)'))}
 async function init(protocol){return await run('initializePersistence('+JSON.stringify(protocol)+')')}
 async function commit(next){sandbox.next=next;return await run('commit(next)')}
 return {actions,fields,init,commit,current,run};
}
(async()=>{
 // HTTP startup failure cannot load or overwrite stale local data.
 for(const failure of [new Error('network'),response(503,{}),response(200,{wrong:true})]){
  const h=harness({saved:makeState(9,'Finished'),responses:[failure]});
  assert.equal(await h.init('http:'),false);
  assert.equal(h.fields.mode.textContent,'Server unavailable');
  assert.equal(h.fields.importBtn.disabled,true);
  assert.equal(h.fields.exportBtn.disabled,true);
  assert.match(h.fields.notice.textContent,/server backlog could not be loaded/i);
  assert.deepEqual(h.current().catalog.games,[]);
  assert.equal(await h.commit(makeState()),false);
  assert.equal(h.actions.fetch.length,1);
  assert.ok(!h.actions.reads.includes('backlog-buster-v1'));
  assert.deepEqual(h.actions.writes,[]);
 }
 console.log('HTTP startup failure: network, 503, invalid response all fail closed; no local state reads/writes.');
 // Local file startup success plus successful commit.
 const local=harness({saved:makeState(0)});
 assert.equal(await local.init('file:'),true);
 assert.equal(local.fields.mode.textContent,'Browser-local file mode');
 assert.equal(await local.commit(makeState(0,'Playing')),true);
 assert.equal(local.current().progress.synthetic.status,'Playing');
 assert.equal(JSON.parse(local.actions.writes[0].value).progress.synthetic.status,'Playing');
 assert.equal(local.actions.fetch.length,0);
 // A storage quota failure never replaces state or reports success.
 const quota=harness({saved:makeState(0),writeError:true});
 assert.equal(await quota.init('file:'),true);
 assert.equal(await quota.commit(makeState(0,'Finished')),false);
 assert.equal(quota.current().progress.synthetic.status,'Backlog');
 assert.match(quota.fields.notice.textContent,/nothing|no edit was saved/i);
 assert.equal(quota.actions.fetch.length,0);
 const disabled=harness({readError:true,writeError:true});
 assert.equal(await disabled.init('file:'),false);
 assert.equal(disabled.fields.mode.textContent,'Browser storage unavailable');
 assert.equal(disabled.fields.importBtn.disabled,true);
 assert.equal(await disabled.commit(makeState()),false);
 assert.deepEqual(disabled.actions.writes,[]);
 console.log('Local file mode: successful confirmed write, quota failure retains state, disabled storage fails closed.');
 // HTTP success confirms a valid revised state without touching browser data.
 const good=harness({saved:makeState(99,'Finished'),responses:[response(200,makeState(2)),response(200,makeState(3,'Playing'))]});
 assert.equal(await good.init('https:'),true);
 assert.equal(await good.commit(makeState(2,'Playing')),true);
 assert.equal(good.current().revision,3);
 assert.equal(good.current().progress.synthetic.status,'Playing');
 assert.equal(JSON.parse(good.actions.fetch[1].opts.body).revision,2);
 assert.ok(!good.actions.reads.includes('backlog-buster-v1'));
 assert.deepEqual(good.actions.writes,[]);
 // Request exception, HTTP error, and invalid save acknowledgement fail together.
 for(const failure of [new Error('network'),response(500,{}),response(200,{invalid:true}),response(200,makeState(2,'Playing'))]){
  const h=harness({responses:[response(200,makeState(2)),failure]});
  await h.init('http:');
  assert.equal(await h.commit(makeState(2,'Playing')),false);
  assert.equal(h.current().progress.synthetic.status,'Backlog');
  assert.match(h.fields.notice.textContent,/could not be confirmed/);
  assert.deepEqual(h.actions.writes,[]);
 }
 console.log('Server save: confirmed revision succeeds; network, 500 and malformed/stale acknowledgement never report success or write to browser.');
 // Stale case reloads latest state only if valid. Failed reload leaves old state.
 const stale=harness({responses:[response(200,makeState(1)),response(409,{}),response(200,makeState(2,'Finished'))]});
 await stale.init('http:');
 assert.equal(await stale.commit(makeState(1,'Playing')),false);
 assert.equal(stale.current().progress.synthetic.status,'Finished');
 assert.equal(stale.current().revision,2);
 assert.match(stale.fields.notice.textContent,/repeat your action/);
 assert.equal(stale.actions.render,1);
 assert.deepEqual(stale.actions.writes,[]);
 for(const failure of [new Error('network'),response(503,{}),response(200,{invalid:true})]){
  const h=harness({responses:[response(200,makeState(1)),response(409,{}),failure]});
  await h.init('http:');
  assert.equal(await h.commit(makeState(1,'Playing')),false);
  assert.equal(h.current().revision,1);
  assert.equal(h.current().progress.synthetic.status,'Backlog');
  assert.match(h.fields.notice.textContent,/could not be loaded/);
  assert.deepEqual(h.actions.writes,[]);
 }
 // Poll failures are visible and ignore older snapshots.
 const poll=harness({responses:[response(200,makeState(2)),response(200,makeState(1,'Finished')),new Error('network')]});
 await poll.init('http:');
 await poll.run('refreshServerState()');
 assert.equal(poll.current().revision,2);
 await poll.run('refreshServerState()');
 assert.match(poll.fields.mode.textContent,/Server unavailable/);
 assert.deepEqual(poll.actions.writes,[]);
 console.log('Optimistic revision conflict handling, failed reloads and stale/unavailable read refreshes preserve authoritative state.');
})().catch(e=>{console.error(e);process.exitCode=1});
