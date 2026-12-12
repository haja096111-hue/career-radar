import assert from "node:assert/strict";
import {chromium} from "playwright";
import {mkdir} from "node:fs/promises";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const base=process.env.TEST_URL||"http://127.0.0.1:8765/";
await mkdir("ui-screenshots/all-screens",{recursive:true});
const loaded={database:"#dbmetrics .metric strong",monitor:"#monmetrics .metric strong",quality:"#qualmetrics .metric strong",privatejobs:"#internationalEvidence[data-loaded=true]",compensation:"#compmetrics .metric",growth:"#growthmetrics .metric",strategy:"#strategycards table",apilifecycle:"#apilifelist table",corporate:"#corplist table",privatesources:"#officialCompanyEvidence[data-loaded=true] .sourcecard",privatepay:"#pplist table",privatefinance:"#pflist table",recommendation:"#rlist table"};
const failures=[];
try{
 for(const [width,height] of [[1440,900],[360,800]]){
  const p=await browser.newPage({viewport:{width,height},timezoneId:"Asia/Seoul"}),errors=[];
  p.on("pageerror",e=>errors.push(String(e)));
  await p.goto(base);await p.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4);
  const ids=await p.locator("nav button[data-tab]").evaluateAll(bs=>bs.map(b=>b.dataset.tab));
  assert.equal(new Set(ids).size,28);
  for(const id of ids){
   try{
    if(width<=960)await p.locator("#navtoggle").click();
    const b=p.locator('nav button[data-tab="'+id+'"]');
    const group=b.locator("xpath=ancestor::details");
    if(await group.count()&&!await group.evaluate(e=>e.open))await group.locator("summary").click();
    await b.click();
    const section=p.locator("main>section#"+id);
    assert.equal(await section.isVisible(),true);
    assert.equal(await p.locator("main>section:visible").count(),1);
    assert.equal(await b.getAttribute("aria-current"),"page");
    assert.ok(await section.getAttribute("aria-label"));
    if(loaded[id])await p.locator(loaded[id]).first().waitFor({state:"visible"});
    await p.evaluate(()=>document.fonts.ready);
    await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
    const layout=await p.evaluate(id=>{
     const root=document.documentElement,section=document.getElementById(id);
     const wraps=[...section.querySelectorAll(".tablewrap,.board,.calendar")].filter(x=>x.getClientRects().length&&x.scrollWidth>x.clientWidth+2);
     const bad=[...section.querySelectorAll("*")].filter(x=>{if(x.closest(".tablewrap,.board,.calendar")||!x.getClientRects().length)return false;const r=x.getBoundingClientRect();return r.right>root.clientWidth+3||r.left< -3}).slice(0,8).map(x=>x.tagName+"#"+x.id+"."+x.className);
     return {client:root.clientWidth,scroll:root.scrollWidth,bad,regions:wraps.length,keyboard:wraps.every(x=>x.tabIndex===0&&x.getAttribute("role")==="region"&&x.previousElementSibling?.classList.contains("scroll-hint")&&!x.previousElementSibling.hidden)};
    },id);
    await p.screenshot({path:"ui-screenshots/all-screens/"+width+"-"+id+".png",animations:"disabled"});
    assert.ok(layout.scroll<=layout.client+2,JSON.stringify(layout));
    assert.ok(layout.keyboard,JSON.stringify(layout));
    if(width<=650&&["recommendation","strategy"].includes(id)){const controls=await section.locator(".filters input:not([type=checkbox]),.filters select").evaluateAll(xs=>xs.map(x=>x.getBoundingClientRect().width));assert.ok(controls.every(w=>w>=95),JSON.stringify(controls))}
    console.log("SCREEN PASS "+width+" "+id+" "+JSON.stringify(layout));
   }catch(e){failures.push(width+" "+id+": "+e.message);console.error("SCREEN FAIL "+width+" "+id+" "+e.message);if(width<=960&&await p.locator("#navtoggle").getAttribute("aria-expanded")==="true")await p.keyboard.press("Escape")}
  }
  assert.deepEqual(errors,[]);await p.close();
 }
 assert.deepEqual(failures,[]);
}finally{await browser.close()}
