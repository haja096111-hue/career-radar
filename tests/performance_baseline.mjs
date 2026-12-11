import assert from "node:assert/strict";
import {chromium} from "playwright";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const base="http://127.0.0.1:8765/";
const median=xs=>[...xs].sort((a,b)=>a-b)[Math.floor(xs.length/2)];
try{
 for(const config of [{name:"desktop",viewport:{width:1440,height:900},cpu:1},{name:"mobile_emulated",viewport:{width:390,height:844},cpu:4}]){
  const samples=[];
  for(let i=0;i<3;i++){
   const ctx=await browser.newContext({viewport:config.viewport,isMobile:config.cpu===4,hasTouch:config.cpu===4,deviceScaleFactor:1,timezoneId:"Asia/Seoul"});
   try{
    const p=await ctx.newPage(),errors=[],requests=[];
    p.on("pageerror",e=>errors.push(String(e)));p.on("request",r=>requests.push(r.url()));
    const cdp=await ctx.newCDPSession(p);await cdp.send("Emulation.setCPUThrottlingRate",{rate:config.cpu});
    await p.goto(base,{waitUntil:"domcontentloaded"});
    await p.waitForFunction(()=>document.querySelector("#status")?.textContent!=="데이터 확인 중"&&document.querySelector("#healthmetrics")?.children.length===4);
    const timing=await p.evaluate(()=>{const t=performance.getEntriesByType("resource").find(x=>new URL(x.name).pathname.endsWith("/data/core.json"));return {ready_ms:Math.round(performance.now()),core_bytes:t?.decodedBodySize||0,core_fetch_ms:Math.round(t?.duration||0),width:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth}});
    assert.ok(timing.core_bytes>0);assert.ok(timing.scrollWidth<=timing.width+2);assert.ok(!requests.some(u=>/\/data\/(?:jobs\.json|(?:growth|corporate|compensation)-[a-f0-9]+\.json)/.test(u)));
    const search=await p.evaluate(()=>{const q=document.querySelector("#q"),start=performance.now();q.value="고유검색어테스트123";q.dispatchEvent(new Event("input",{bubbles:true}));return {ms:Math.round(performance.now()-start),count:document.querySelector("#resultcount")?.textContent}});
    assert.equal(search.count,"0건");assert.deepEqual(errors,[]);
    samples.push({...timing,search_ms:search.ms});
   }finally{await ctx.close()}
  }
  console.log("V30 PERF BASELINE "+JSON.stringify({device:config.name,cpu_slowdown:config.cpu,network:"local unthrottled",samples,median_ready_ms:median(samples.map(x=>x.ready_ms)),median_search_ms:median(samples.map(x=>x.search_ms))}));
 }
}finally{await browser.close()}
