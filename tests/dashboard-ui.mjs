import assert from "node:assert/strict";
import { chromium } from "playwright";
import {mkdir} from "node:fs/promises";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const base=process.env.TEST_URL||"http://127.0.0.1:8765/";
await mkdir("ui-screenshots",{recursive:true});
try{
 for(const [width,height] of [[1440,900],[1920,1080],[390,844],[360,800]]){
  const p=await browser.newPage({viewport:{width,height},timezoneId:"Asia/Seoul"});
  const errors=[],requests=[];p.on("pageerror",e=>errors.push(String(e)));p.on("request",r=>requests.push(r.url()));
  await p.goto(base);await p.waitForFunction(()=>document.querySelector("#status")?.textContent!=="데이터 확인 중"&&document.querySelector("#healthmetrics")?.children.length===4);
  const overflow=async(label)=>{const n=await p.evaluate(()=>({w:document.documentElement.clientWidth,s:document.documentElement.scrollWidth}));assert.ok(n.s<=n.w+2,label+" "+JSON.stringify(n))};
  await overflow("home");
  assert.match(await p.locator("#status").innerText(),/KST/);
  if(width<=650){const q=await p.locator("#q").boundingBox();assert.ok(q&&q.y+q.height<=height,"mobile search input below fold "+JSON.stringify(q))}
  assert.equal(await p.locator("main>section").count(),28);
  assert.equal(await p.locator("nav button[data-tab]").count(),28);
  assert.ok(requests.some(u=>u.includes("/data/core.json")));
  assert.ok(!requests.some(u=>/\/data\/(growth|compensation|corporate)-[a-f0-9]+\.json|\/data\/jobs\.json/.test(u)));
  await p.screenshot({path:"ui-screenshots/home-"+width+".png"});
  const mobile=width<=960;
  if(mobile){
   assert.equal(await p.locator("#navtoggle").isVisible(),true);
   await p.locator("#navtoggle").click();assert.equal(await p.locator("#navtoggle").getAttribute("aria-expanded"),"true");
   assert.equal(await p.locator("main").evaluate(e=>e.inert),true);
   await p.waitForFunction(()=>Math.abs(document.querySelector("#primary-nav").getBoundingClientRect().left)<1);
   assert.equal(await p.locator("#navclose").evaluate(e=>e===document.activeElement),true);
   await p.screenshot({path:"ui-screenshots/drawer-"+width+".png",animations:"disabled"});
   await p.keyboard.press("Escape");assert.equal(await p.locator("#navtoggle").getAttribute("aria-expanded"),"false");
   assert.equal(await p.locator("#navtoggle").evaluate(e=>e===document.activeElement),true);
   await p.locator("#navtoggle").click();
   await p.locator("nav details").first().locator("summary").click();
  }else{
   assert.equal(await p.locator("#navtoggle").isVisible(),false);
   assert.equal(await p.locator("#primary-nav").isVisible(),true);
   await p.locator("nav details").first().locator("summary").click();
  }
  await p.locator('nav [data-tab="calendar"]').click();assert.equal(await p.locator("#calendargrid").isVisible(),true);
  await overflow("calendar");
  assert.equal(await p.locator("main").evaluate(e=>e.inert),false);
  if(mobile)assert.equal(await p.locator("#navtoggle").getAttribute("aria-expanded"),"false");
  await p.locator("#headersearchbtn").click();assert.equal(await p.locator("#q").evaluate(e=>e===document.activeElement),true);
  await p.locator("#q").fill("");await p.keyboard.type("/");assert.equal(await p.locator("#q").inputValue(),"/");
  await p.locator("#q").fill("");await p.locator("#resetfilter").click();
  await p.locator(".header-titles h1").click();await p.keyboard.press("/");
  assert.equal(await p.locator("#q").evaluate(e=>e===document.activeElement),true);
  await p.locator("#jobs .comparecheck input").nth(0).check();await p.locator("#jobs .comparecheck input").nth(1).check();
  await p.locator("#comparego").click();
  const first=p.locator("#comparebody table tr").first().locator("th").first();
  assert.equal(await first.evaluate(e=>getComputedStyle(e).position),"sticky");
  await overflow("compare");await p.screenshot({path:"ui-screenshots/compare-"+width+".png",animations:"disabled"});
  assert.deepEqual(errors,[]);
  console.log("UI PASS "+width+"x"+height+" drawer, search, no root overflow, lazy requests, 28 sections");
  await p.close();
 }
}finally{await browser.close()}
