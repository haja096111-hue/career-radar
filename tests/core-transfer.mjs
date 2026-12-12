import assert from "node:assert/strict";
import {chromium} from "playwright";
import {gunzipSync} from "node:zlib";
const base=process.env.TEST_URL||"http://127.0.0.1:8765/";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const median=xs=>[...xs].sort((a,b)=>a-b)[Math.floor(xs.length/2)];
try{
 const ctx=await browser.newContext();
 const raw=await(await ctx.request.get(new URL("data/core.json.compact",base).href)).body();
 const packed=await(await ctx.request.get(new URL("data/core.json.compact.gz",base).href)).body();
 assert.deepEqual(gunzipSync(packed),raw);
 assert.ok(raw.length<3000000);assert.ok(packed.length<3000000,"compressed transfer exceeds 3 MB");
 console.log("CORE TRANSFER BYTES "+JSON.stringify({raw:raw.length,gzip:packed.length,reduction:100*(1-packed.length/raw.length)}));
 await ctx.close();
 const results={gzip:[],raw:[]};
 for(let i=0;i<3;i++)for(const mode of i%2?["raw","gzip"]:["gzip","raw"]){
  const context=await browser.newContext({viewport:{width:390,height:844},timezoneId:"Asia/Seoul"});
  const p=await context.newPage();const errors=[],requests=[];
  p.on("pageerror",e=>errors.push(String(e)));p.on("request",r=>requests.push(r.url()));
  if(mode==="raw")await p.addInitScript(()=>Object.defineProperty(window,"DecompressionStream",{value:undefined,configurable:true}));
  const cdp=await context.newCDPSession(p);await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions",{offline:false,latency:50,downloadThroughput:1250000,uploadThroughput:500000});
  await cdp.send("Emulation.setCPUThrottlingRate",{rate:4});
  const start=performance.now();await p.goto(base,{waitUntil:"domcontentloaded"});
  await p.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4);
  const ready=Math.round(performance.now()-start);
  const count=await p.locator("#resultcount").innerText();
  const before=performance.now();await p.locator("#q").fill("PLC");await p.waitForTimeout(100);
  const search=Math.round(performance.now()-before);const filtered=await p.locator("#resultcount").innerText();
  const resources=await p.evaluate(()=>performance.getEntriesByType("resource").filter(e=>/\/data\/core\.json\.compact(?:\.gz)?$/.test(e.name)).map(e=>({url:e.name,transfer:e.transferSize,encoded:e.encodedBodySize})));
  assert.equal(requests.filter(u=>u.includes("/data/core.json.compact")).length,1);
  assert.ok(requests.some(u=>u.endsWith(mode==="gzip"?"/data/core.json.compact.gz":"/data/core.json.compact")));
  assert.ok(!requests.some(u=>/\/data\/(growth|compensation|corporate)-[a-f0-9]+\.json|\/data\/jobs\.json/.test(u)));
  assert.deepEqual(errors,[]);
  results[mode].push({ready,search,count,filtered,resources});await context.close();
 }
 assert.equal(new Set([...results.raw,...results.gzip].map(x=>x.count)).size,1);
 assert.equal(new Set([...results.raw,...results.gzip].map(x=>x.filtered)).size,1);
 for(const mode of ["gzip","raw"])console.log("CORE BENCH "+mode+" "+JSON.stringify({ready_median_ms:median(results[mode].map(x=>x.ready)),search_median_ms:median(results[mode].map(x=>x.search)),samples:results[mode]}));
 const fallback=await browser.newPage();let requests=[];fallback.on("request",r=>requests.push(r.url()));
 await fallback.route("**/data/core.json*.gz",route=>route.fulfill({status:200,body:"corrupt"}));
 await fallback.goto(base);await fallback.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4);
 assert.ok(requests.some(u=>u.endsWith("/data/core.json.compact")));assert.ok(!requests.some(u=>u.endsWith("/data/jobs.json")));
 assert.equal(await fallback.locator("#resultcount").innerText(),results.raw[0].count);
 console.log("CORE FALLBACK PASS: invalid compressed payload uses unchanged plain core");await fallback.close();
}finally{await browser.close()}
