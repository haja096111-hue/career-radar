import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium} from "playwright";
const url="https://haja096111-hue.github.io/career-radar/";
const expected=JSON.parse(readFileSync("public/data/jobs.json","utf8"));
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{
 const p=await browser.newPage(),errors=[];p.on("pageerror",e=>errors.push(String(e)));
 await p.goto(url+"?release="+Date.now(),{waitUntil:"domcontentloaded"});
 await p.waitForFunction(()=>document.querySelector("#healthmetrics")?.children.length===4);
 assert.match(await p.locator("header").innerText(),/V1\.3/);
 const r=await p.request.get(url+"data/jobs.json?release="+Date.now());assert.ok(r.ok());
 const actual=await r.json();assert.deepEqual(actual,expected);
 await p.locator('nav [data-tab="health"]').click();
 const counts=await p.locator("#healthmetrics .metric strong").allTextContents();
 assert.equal(Number(counts[0])+Number(counts[1]),expected.jobs.length);
 assert.deepEqual(errors,[]);
 console.log("LIVE PASS: deployed V1.3, matching public snapshot, working UI and health dashboard");
}finally{await browser.close()}
