'use strict';
// Zero-dependency regression test of the actual HTML served in the container.
// Run: node tests/test_status.js
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'..','app','index.html'),'utf8');
const template=fs.readFileSync(path.join(__dirname,'..','app','page.template.html'),'utf8');
const seed=html.match(/<script id="seed" type="application\/json">(.*?)<\/script>/s)[1];
assert.equal(template.replace('__CATALOG__',seed),html,'template and served page must match');
const actual=html.match(/<script>\s*('use strict';.*?)<\/script>/s)[1];
// Load real page definitions through renderers without starting networking/event handlers.
const definitions=actual.slice(0,actual.indexOf("$('claimsMore').onclick"));
const fields={session:{value:''},mood:{value:''},pickStore:{value:''},pickMode:{value:''}};
const sandbox={document:{getElementById:id=>id==='seed'?{textContent:seed}:fields[id]},localStorage:{getItem:()=>null}};
vm.createContext(sandbox);
vm.runInContext(definitions,sandbox);
const game=(id,title,store,playtime,history=false)=>({id,title,store,playtime,history,priority:'Should Definitely Play',tags:[]});
sandbox.fixture=[
 game('g0','Zero','Steam',0),game('g59','59 minutes','Steam',59),game('g60','Exactly one hour','Steam',60),game('g61','Over one hour','Steam',61),
 game('gN','Unknown time','Steam',null),game('gS','String time','Steam','61'),game('gE','Non-Steam time','Epic',100),
 game('gH','Heroic history','GOG',null,true),
 game('gD1','Dupe®','Epic',null),game('gD2','Dupe','Steam',120),
 game('gM1','Manual override','Epic',null),game('gM2','Manual override','Steam',120),
 game('gF','Manual finished','Steam',120),game('gP','Manual playing','Steam',120),
 game('gO','Manual parked','Steam',120),game('gX','Manual dropped','Steam',120),
 game('gB','Manual backlog over Heroic history','Epic',null,true),
 game('gL','Less than an hour marked played','Steam',1)
];
sandbox.progress={gM1:{status:'Backlog',date:'2026-12-27'},gF:{status:'Finished',date:'2026-12-27'},gP:{status:'Playing',date:'2026-12-27'},gO:{status:'Parked',date:'2026-12-27'},gX:{status:'Dropped',date:'2026-12-27'},gB:{status:'Backlog',date:'2026-12-27'},gL:{status:'Played / unknown',date:'2026-12-27'}};
const result=JSON.parse(vm.runInContext(`state={schema:1,catalog:{games:fixture},progress,revision:0};JSON.stringify(groups().map(a=>({key:a.key,status:a.status,available:available(a),candidate:candidate(a)})))`,sandbox));
const byKey=Object.fromEntries(result.map(a=>[a.key,a]));
for(const k of ['zero','59 minutes','exactly one hour','unknown time','string time','non steam time','manual override','manual backlog over heroic history']){
 assert.equal(byKey[k].status,'Backlog',k);assert.equal(byKey[k].available,true,k);assert.equal(byKey[k].candidate,true,k);
}
for(const k of ['over one hour','heroic history','dupe','less than an hour marked played']){
 assert.equal(byKey[k].status,'Played / unknown',k);assert.equal(byKey[k].available,false,k);assert.equal(byKey[k].candidate,false,k);
}
for(const [k,status] of [['manual finished','Finished'],['manual parked','Parked'],['manual dropped','Dropped']]){
 assert.equal(byKey[k].status,status,k);assert.equal(byKey[k].available,false,k);assert.equal(byKey[k].candidate,false,k);
}
assert.equal(byKey['manual playing'].status,'Playing');assert.equal(byKey['manual playing'].candidate,true);
assert.equal(result.filter(a=>a.key==='dupe').length,1,'duplicate title grouped');
assert.equal(result.filter(a=>a.status==='Finished').length,1,'only explicit completion is Finished');
assert.equal(Object.keys(sandbox.progress).length,7,'automatic rule never writes manual state');
console.log('Backlog status regressions passed:',result.length,'title groups');

// Merge tests use the actual browser import helper.
sandbox.oldGames=[{id:'a',priority:'Worth Trying',title:'Old title',tags:['old']},{id:'b',priority:'Maybe Someday'},{id:'c',priority:'Unranked'},{id:'d',priority:'Probably Not Interested'}];
sandbox.newGames=[{id:'a',priority:'Unranked',title:'New title',tags:['new']},{id:'b',priority:'Should Definitely Play'},{id:'c',priority:'Unranked'},{id:'e',priority:'Unranked'}];
const merged=JSON.parse(vm.runInContext(`JSON.stringify((()=>{const {all,added}=mergeCatalogGames(oldGames,newGames);return {games:[...all.values()],added}})())`,sandbox));
assert.equal(merged.added,1);
const byId=Object.fromEntries(merged.games.map(g=>[g.id,g]));
assert.equal(byId.a.priority,'Worth Trying');
assert.equal(byId.a.title,'New title');assert.equal(byId.a.tags[0],'new');
assert.equal(byId.b.priority,'Should Definitely Play');
assert.equal(byId.c.priority,'Unranked');assert.equal(byId.d.priority,'Probably Not Interested');
assert.equal(byId.e.priority,'Unranked');
assert.equal(sandbox.newGames[0].priority,'Unranked','incoming record not mutated');
assert.equal(sandbox.oldGames[0].title,'Old title','existing record not mutated');
// Reconcile only exact normalized titles and the five evidence-backed alias pairs.
sandbox.aliasPairs=[
 ['Bread & Fred','Bread and Fred'],
 ['Grow & Go: Cozy Deliveries','Grow and Go: Cozy Deliveries'],
 ['GMH - Good Morning Human','Good Morning Human'],
 ['Wargame Construction Set III: Age of Rifles 1846-1905','Wargame Construction Set III: Age of Rifles 1846-1905 + Campaigns'],
 ['Warhammer 40,000 : Speed Freeks','Warhammer 40K Speed Freeks']
];
sandbox.aliasGames=sandbox.aliasPairs.map((p,i)=>({id:'g'+i,title:p[1],store:'Epic'}));
sandbox.aliasClaims=sandbox.aliasPairs.map((p,i)=>({id:'c'+i,title:p[0],service:'Epic'}));
sandbox.aliasClaims.push({id:'unmatched1',title:'Bread & Butter'},{id:'unmatched2',title:'Grow & Go: Cozy Deliveries Deluxe'},{id:'unmatched3',title:'Wargame Construction Set II'},{id:'unmatched4',title:'Unknown title'},{id:'exact',title:'BREAD AND FRED'});
const remaining=JSON.parse(vm.runInContext('JSON.stringify(unmatchedClaims(aliasGames,aliasClaims).map(c=>c.id))',sandbox));
assert.equal(remaining.join(','),'unmatched1,unmatched2,unmatched3,unmatched4');
assert.equal(sandbox.aliasGames.length,5,'claims not added to catalog');
assert.equal(sandbox.aliasClaims.length,10,'claim records remain intact');
assert.equal(vm.runInContext("claimKey('Something & Else')===claimKey('Something and Else')",sandbox),false,'no global ampersand substitution');
console.log('Preserved ranks and exact claim aliases passed; 5 aliases and 1 exact match, 4 unmatched retained');

// Verified non-PC evidence matches exact normalized title AND service; PC ownership wins.
sandbox.npc=(title,checked='2026-12-27',reason='No PC-installable asset in Legendary entitlement list')=>({title,service:'Epic',reason,checked});
sandbox.npcRecords=[sandbox.npc('Example Phone Game'),sandbox.npc('Now PC'),sandbox.npc('Example Add-on','2026-12-27','Confirmed cosmetics add-on, no standalone title')];
sandbox.npcGames=[{id:'pc',title:'Now PC',store:'Steam'}];
sandbox.npcClaims=[{id:'a',title:'example phone game!',service:'Epic'},{id:'b',title:'Example Phone Game',service:'Steam'},{id:'c',title:'Example Phone Game Deluxe',service:'Epic'},{id:'d',title:'Now PC',service:'Epic'},{id:'e',title:'Example Add-on',service:'Epic'}];
const classified=JSON.parse(vm.runInContext('JSON.stringify(partitionClaims(npcGames,npcClaims,npcRecords))',sandbox));
assert.equal(classified.unmatched.map(c=>c.id).join(','),'b,c');
assert.equal(classified.verified.map(x=>x.claim.id).join(','),'a,e');
assert.equal(classified.verified[1].evidence.reason,'Confirmed cosmetics add-on, no standalone title');
assert.equal(sandbox.npcGames.length,1,'no non-PC games added');
assert.equal(sandbox.npcRecords.length,3,'original evidence not mutated');
const preserved=JSON.parse(vm.runInContext('JSON.stringify(mergeNonPc(npcRecords,undefined,npcGames))',sandbox));
assert.equal(preserved.map(r=>r.title).join(','),'Example Phone Game,Example Add-on','omitted import retains evidence, PC title retires');
sandbox.later=[sandbox.npc('EXAMPLE PHONE GAME!','2026-12-28'),sandbox.npc('New Non-PC')];
const refreshed=JSON.parse(vm.runInContext('JSON.stringify(mergeNonPc(npcRecords,later,npcGames))',sandbox));
assert.equal(refreshed.length,3);assert.equal(refreshed[0].checked,'2026-12-28');
assert.equal(vm.runInContext('validNonPc(npcRecords)',sandbox),true);
assert.equal(vm.runInContext("validNonPc([{...npcRecords[0],service:'Steam'}])",sandbox),false);
assert.equal(vm.runInContext("validNonPc([{...npcRecords[0],reason:''}])",sandbox),false);
assert.equal(vm.runInContext("validNonPc([{...npcRecords[0],reason:'x'.repeat(501)}])",sandbox),false);
assert.equal(vm.runInContext("validNonPc([{...npcRecords[0],checked:'yesterday'}])",sandbox),false);
assert.equal(vm.runInContext("validNonPc([{...npcRecords[0],token:'unexpected'}])",sandbox),false);
assert.equal(vm.runInContext("validNonPc(Array(2001).fill(npcRecords[0]))",sandbox),false);
assert.equal(vm.runInContext("validCatalog({schema:1,games:[],non_pc_claims:npcRecords})",sandbox),true);
assert.equal(vm.runInContext("validCatalog({schema:1,games:[],non_pc_claims:null})",sandbox),false);
console.log('Non-PC claims: exact service/title, PC ownership, preservation, updated evidence, validation passed.');

// Exercise real claim-panel renderer against a minimal DOM stub.
for(const id of ['nonPcCount','nonPcClaims','claimCount','claims','claimsMore','claimSync'])fields[id]={};
vm.runInContext("state={catalog:{games:npcGames,non_pc_claims:npcRecords},claims:npcClaims,claim_sync:{}};renderClaims()",sandbox);
assert.equal(fields.nonPcCount.textContent,'2 verified');
assert.equal(fields.claimCount.textContent,'2 unmatched');
assert.equal(fields.nonPcClaims.innerHTML.includes('Confirmed cosmetics add-on'),true);
assert.equal(fields.nonPcClaims.innerHTML.includes('Now PC'),false);
assert.equal(fields.claims.innerHTML.includes('Example Phone Game Deluxe'),true);
assert.equal(fields.claims.innerHTML.includes('Example Add-on'),false);
console.log('Claim panel rendering: 2 verified, 2 unresolved, 1 PC-owned omitted.');


// Rotation: every pick set is eligible, non-overlapping with previous while
// enough candidates exist; history is scoped by filters and kept browser-local.
sandbox.rotationFixture=Array.from({length:9},(_,i)=>game('r'+i,'Fictional '+i,'Steam',0));
const rotation=JSON.parse(vm.runInContext("(()=>{state={schema:1,catalog:{games:rotationFixture},progress:{},revision:0};const pool=groups().filter(candidate),one=choose(pool,[]),two=choose(pool,one,[],one),three=choose(pool,[...two,...one],[],two);return JSON.stringify({one,two,three,kept:choose(pool,[...two,...one],one)})})()",sandbox));
assert.equal(new Set([...rotation.one,...rotation.two,...rotation.three]).size,9);
assert.deepEqual(rotation.kept,rotation.one);
console.log('Rotation: 9 unique eligible titles across three consecutive batches; kept picks preserved.');

// Mode eligibility, unknown review, store-specific grouping, manual overrides.
const ev=(deck,controller,keyboard)=>({...(deck?{deck}:{}),...(controller?{controller}:{}),...(keyboard?{keyboard}:{}),source:'Fictional test',checked:'2027-01-01'});
sandbox.modeGames=[
 {...game('s','Overlap','Steam',0),play_evidence:ev('verified','full','full')},
 game('e','Overlap','Epic',null),
 {...game('g','Desk','GOG',null),play_evidence:ev(null,'none','full')},
 {...game('p','Playable','Steam',0),play_evidence:ev('playable','full')},
 {...game('u','Unknown','Steam',0),play_evidence:ev('unknown','partial')},
 {...game('x','Unsupported','Steam',0),play_evidence:ev('unsupported','full')},
 {...game('m','Manual','GOG',null),play_modes:{handheld:true,desktop:false,couch:false}},
 {...game('f','Finished mode','Steam',90),play_evidence:ev('verified','full','full')}
];
vm.runInContext("state={schema:1,catalog:{schema:1,games:modeGames},progress:{},revision:0}",sandbox);
const modes=(filter,store='')=>JSON.parse(vm.runInContext("JSON.stringify(groups().filter(a=>modeMatches(a,"+JSON.stringify(filter)+","+JSON.stringify(store)+")).map(a=>a.title))",sandbox));
assert.deepEqual(modes('handheld'),['Overlap','Playable','Manual','Finished mode']);
assert.deepEqual(modes('desktop'),['Overlap','Desk','Finished mode']);
assert.deepEqual(modes('couch'),['Overlap','Playable','Unsupported','Finished mode']);
assert.deepEqual(modes('handheld','Epic'),[]);
assert.deepEqual(modes('handheld-unknown','Epic'),['Overlap']);
assert.deepEqual(modes('handheld-unknown'),['Unknown']);
fields.pickMode.value='handheld';
assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(groups().filter(candidate).map(a=>a.title))",sandbox)),['Overlap','Playable','Manual']);
assert.equal(vm.runInContext("validCatalog(state.catalog)",sandbox),true);
sandbox.evidenceRows=[{id:'e',play_evidence:ev(null,'full','full')}];
assert.equal(vm.runInContext("mergeModeEvidence(modeGames,evidenceRows).games[1].play_evidence.controller",sandbox),'full');
assert.equal(vm.runInContext("modeGames[1].play_evidence",sandbox),undefined);
assert.throws(()=>vm.runInContext("mergeModeEvidence(modeGames,[{id:'e',play_evidence:{...modeGames[0].play_evidence}}])",sandbox),/Invalid play-mode evidence/);
assert.throws(()=>vm.runInContext("mergeModeEvidence(modeGames,[{id:'bad',play_evidence:evidenceRows[0].play_evidence}])",sandbox),/No evidence IDs match/);
assert.throws(()=>vm.runInContext("mergeModeEvidence(modeGames,[...evidenceRows,...evidenceRows])",sandbox),/unique store IDs/);
assert.equal(vm.runInContext("mergeCatalogGames(modeGames,[{id:'m',priority:'Unranked'}]).all.get('m').play_modes.handheld",sandbox),true);
assert.equal(vm.runInContext("mergeCatalogGames(modeGames,[{id:'s',priority:'Unranked'}]).all.get('s').play_evidence.deck",sandbox),'verified');
console.log('Play modes: overlap, exact storefront, unknown/unsupported, manual override, status, evidence import and refresh passed.');

assert.equal(vm.runInContext("mergeModeEvidence(modeGames,[...evidenceRows,{id:'missing',play_evidence:evidenceRows[0].play_evidence}]).skipped",sandbox),1);

assert.equal(vm.runInContext('filterKey()',sandbox),JSON.stringify(['','','','handheld']));
fields.pickMode.value='';
assert.equal(vm.runInContext('filterKey()',sandbox),JSON.stringify(['','','']),'retain legacy unfiltered pick history');
