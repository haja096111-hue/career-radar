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
 assert.match(await p.locator("header").innerText(),/V1\.7/);
 const r=await p.request.get(url+"data/jobs.json?release="+Date.now());assert.ok(r.ok());
 const actual=await r.json();assert.deepEqual(actual,expected);
 await p.locator('nav [data-tab="health"]').click();
 const counts=await p.locator("#healthmetrics .metric strong").allTextContents();
 assert.equal(Number(counts[0])+Number(counts[1]),expected.jobs.length);
 await p.locator('nav [data-tab="database"]').click();
 const dbcounts=await p.locator("#dbmetrics .metric strong").allTextContents();
 assert.deepEqual(dbcounts,["1.4",String(expected.jobs.length),String(expected.database.companies.length),String(expected.database.sources.length),String(expected.database.runs.length),String(expected.database.changes.length)]);
 const db=await p.request.get(url+"data/recruitment.sqlite?release="+Date.now());assert.ok(db.ok());assert.deepEqual(await db.body(),readFileSync("public/data/recruitment.sqlite"));
 await p.locator('nav [data-tab="publicjobs"]').click();
 assert.equal(await p.locator("#pubmetrics .metric strong").first().innerText(),String(expected.jobs.filter(j=>j.public_sector||j.source_id==="alio_jobs"||j.source_id==="alio_csv").length));
 await p.locator('nav [data-tab="privatejobs"]').click();
 assert.match(await p.locator("#prvstatus").innerText(),/고용24 일반:.*공채속보:/);
 await p.locator('nav [data-tab="monitor"]').click();
 assert.equal(await p.locator("#monmetrics .metric strong").first().innerText(),String(expected.monitoring.employers.length));
 assert.deepEqual(errors,[]);
 console.log("LIVE PASS: deployed V1.7, matching public snapshot, working UI and health dashboard");
}finally{await browser.close()}
