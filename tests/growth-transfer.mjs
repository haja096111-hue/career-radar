import assert from "node:assert/strict";
import {chromium} from "playwright";
import {gunzipSync} from "node:zlib";
import {createHash} from "node:crypto";
const base=process.env.TEST_URL||"http://127.0.0.1:8765/";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{
 const c=await browser.newContext();
 const core=await(await c.request.get(new URL("data/core.json",base).href)).json(),ref=core.growth_ref;
 const get=async path=>{const r=await c.request.get(new URL("data/"+path,base).href);assert.ok(r.ok());return r.body()};
 const raw=await get(ref.file);const chunks=[];
 for(const p of ref.parts){const packed=await get(p.file);assert.equal(packed.length,p.packed_bytes);const bytes=gunzipSync(packed);assert.equal(bytes.length,p.bytes);assert.equal(createHash("sha256").update(bytes).digest("hex"),p.sha256);chunks.push(bytes)}
 assert.deepEqual(Buffer.concat(chunks),raw);
 assert.equal(createHash('sha256').update(raw).digest('hex'),ref.sha256);
 assert.equal(raw.length,ref.bytes);
 assert.ok(ref.parts.every(p=>p.packed_bytes<50*1024*1024));
 console.log("GROWTH TRANSFER PASS "+JSON.stringify({raw:raw.length,gzip:ref.parts.reduce((n,p)=>n+p.packed_bytes,0),parts:ref.parts.length,records:ref.count}));
 await c.close();
 for(const mode of ["normal","corrupt"]){
  const p=await browser.newPage(),requests=[],errors=[];p.on("request",r=>requests.push(r.url()));p.on("pageerror",e=>errors.push(String(e)));
  if(mode==="corrupt")await p.route("**/"+ref.parts[0].file,r=>r.fulfill({status:200,body:"invalid"}));
  await p.goto(base);await p.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4);
  assert.ok(!requests.some(u=>u.includes("/data/growth-")));
  const b=p.locator('nav [data-tab="growth"]');if(!await b.isVisible())await b.locator("xpath=ancestor::details").locator("summary").click();await b.click();
  await p.waitForFunction(n=>document.querySelector("#growthmetrics .metric strong")?.textContent===String(n),ref.count);
  assert.equal(await p.locator("#growthmetrics .metric strong").first().innerText(),String(ref.count));
  assert.ok(ref.parts.every(x=>requests.some(u=>u.endsWith("/"+x.file))));
  assert.equal(requests.some(u=>u.endsWith("/"+ref.file)),mode==="corrupt");
  assert.deepEqual(errors,[]);console.log("GROWTH BROWSER PASS "+mode);await p.close();
 }
}finally{await browser.close()}
