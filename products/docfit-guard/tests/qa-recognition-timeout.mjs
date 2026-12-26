import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/tmp/chromium',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
const ctx=await b.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
const external=[];
await ctx.route('**/*',r=>r.request().url().startsWith('http://127.0.0.1:4174/')?r.continue():(external.push(r.request().url()),r.abort()));
await ctx.addInitScript(()=>{const W=window.Worker,orig=W.prototype.terminate,post=W.prototype.postMessage;window.qa={created:0,terminated:0,active:0,dropRecognize:true,actions:[]};window.Worker=new Proxy(W,{construct(t,args){const w=Reflect.construct(t,args);window.qa.created++;window.qa.active++;let ended=false;w.terminate=function(){if(!ended){ended=true;window.qa.terminated++;window.qa.active--}return orig.call(w)};return w}});W.prototype.postMessage=function(...args){if(args[0]?.action){window.qa.actions.push(args[0].action);if(args[0].action==='recognize'&&window.qa.dropRecognize)return}return post.apply(this,args)}});
const p=await ctx.newPage();const go=async()=>{await p.getByText('Generate & verify').click();await p.waitForFunction(()=>!Array.from(document.querySelectorAll('button')).some(x=>x.textContent==='Cancel'),undefined,{timeout:100000})};
try{
 await p.goto('http://127.0.0.1:4174');await p.getByText('English',{exact:true}).click();await p.getByLabel('Import JPG PNG').setInputFiles('tests/qa-fixtures/normal.jpg');await p.getByLabel('ROI x').waitFor();
 for(const [k,v] of Object.entries({x:7,y:13,w:80,h:24}))await p.getByLabel('ROI '+k).fill(String(v));
 await p.getByLabel('OCR language').selectOption('eng');await p.getByLabel('Reference text').fill('CODE 000123');await p.getByLabel('Confirm reference').check();
 const start=performance.now();await go();const elapsed=performance.now()-start,fail=await p.evaluate(()=>window.qa);const unknown=await p.locator('.review b').innerText();console.log('FAULT',elapsed,JSON.stringify(fail),unknown);
 assert(elapsed>=44000&&elapsed<75000);assert(fail.actions.includes('load')&&fail.actions.includes('recognize'));assert.equal(fail.created,1);assert.equal(fail.terminated,1);assert.equal(fail.active,0);assert.match(unknown,/UNKNOWN/);assert(await p.getByText('Download verified material').isDisabled());
 await p.evaluate(()=>{window.qa.dropRecognize=false});await go();const recover=await p.evaluate(()=>window.qa);const success=await p.locator('.review b').innerText();assert.match(success,/EXACT/);assert.equal(recover.created,2);assert.equal(recover.terminated,2);assert.equal(recover.active,0);assert(await p.getByText('Download verified material').isDisabled());assert.equal(external.length,0);
 const result={status:'PASS',faultInjection:'intercept outgoing recognize job after actual model initialization',elapsed_ms:Math.round(elapsed),fault:fail,failedReview:unknown,recovery:recover,recoveredReview:success,noNonLocalRequests:external.length===0,gateDisabledBeforeManualReview:true};fs.writeFileSync('docs/qa/round2/recognition-timeout.json',JSON.stringify(result,null,2));console.log('PASS',JSON.stringify(result));
}finally{await b.close()}
