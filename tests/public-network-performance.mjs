import assert from "node:assert/strict";
import {chromium} from "playwright";
const base="https://haja096111-hue.github.io/career-radar/";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const median=xs=>[...xs].sort((a,b)=>a-b)[Math.floor(xs.length/2)];
const samples={desktop:[],mobile:[]};
try{
 for(const [mode,viewport] of [["desktop",{width:1440,height:900}],["mobile",{width:390,height:844}]]){
  for(let i=0;i<3;i++){
   const context=await browser.newContext({viewport,timezoneId:"Asia/Seoul"});
   const p=await context.newPage(),requests=[],errors=[];
   p.on("request",r=>requests.push(r.url()));p.on("pageerror",e=>errors.push(String(e)));
   await p.addInitScript(()=>{window.__lcp=0;try{new PerformanceObserver(list=>{for(const e of list.getEntries())window.__lcp=e.startTime}).observe({type:"largest-contentful-paint",buffered:true})}catch{}});
   const start=performance.now();
   await p.goto(base,{waitUntil:"domcontentloaded",timeout:45000});
   await p.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4,{},{timeout:45000});
   const ready=Math.round(performance.now()-start);
   await p.waitForTimeout(500);
   const metrics=await p.evaluate(()=>({lcp:Math.round(window.__lcp||0),nav:performance.getEntriesByType("navigation")[0]?.responseStart||0,count:document.querySelector("#resultcount")?.textContent,resources:performance.getEntriesByType("resource").filter(x=>x.name.includes("/data/core.json")).map(x=>({name:x.name,bytes:x.encodedBodySize,transfer:x.transferSize}))}));
   assert.ok(requests.some(u=>u.endsWith("/data/core.json.compact.gz")));
   assert.ok(!requests.some(u=>u.endsWith("/data/jobs.json")||u.includes("/data/growth-")));
   assert.deepEqual(errors,[]);
   samples[mode].push({ready,...metrics});
   await context.close();
  }
  console.log("PUBLIC NETWORK PERF "+mode+" "+JSON.stringify({ready_median_ms:median(samples[mode].map(s=>s.ready)),lcp_observed_median_ms:median(samples[mode].map(s=>s.lcp)),samples:samples[mode]}));
 }
}finally{await browser.close()}
