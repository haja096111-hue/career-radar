import {chromium} from "playwright";
import {writeFileSync,unlinkSync,readFileSync} from "node:fs";
const path="/tmp/alio-finance.json";try{unlinkSync(path)}catch(e){if(e.code!=="ENOENT")throw e}
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const entries=[];
const snapshot=JSON.parse(readFileSync("data/jobs.json","utf8"));
const seed=["C0388","C0396","C0257","C0127","C0240","C0399","C0102","C0130","C0415","C1060","C0407","C0010","C0441","C1033","C0857","C0454","C0112"];
const listUrl="https://alio.go.kr/item/itemList.do";
const found=new Set();let discovery="failed";
const discover=await browser.newPage({locale:"ko-KR"});
try{
 for(const url of [listUrl,"https://alio.go.kr/mobile/item/itemList.do","https://alio.go.kr/organ/organDisclosureDtl.do?apbaId=C0388"]){
  try{
   await discover.goto(url,{waitUntil:"domcontentloaded",timeout:25000});
   await discover.waitForTimeout(700);
   const vals=await discover.evaluate(()=>[...document.querySelectorAll("option,a,button,input,[onclick]")].flatMap(e=>{
    const raw=[e.value,e.getAttribute("href"),e.getAttribute("onclick")].filter(Boolean).join(" ");
    return [...raw.matchAll(/(?:^|[^A-Z0-9])(C\d{4})(?!\d)/g)].map(x=>x[1]);
   }));
   vals.forEach(x=>found.add(x));
   console.log("FINANCE DIRECTORY",url,vals.length,found.size);
   if(found.size>=250)break;
  }catch(e){console.log("FINANCE DIRECTORY FAILED",String(e).slice(0,160))}
 }
 if(found.size>=250)discovery="official_directory";
 else if(found.size>0)discovery="partial_directory";
}finally{await discover.close()}
const previous=snapshot.growth?.finance_coverage||{};
const candidates=[...new Set([...found,...(previous.codes||[]),...seed])].sort();
const done=new Set((snapshot.growth?.records||[]).filter(x=>x.source_id==="alio_financial_statements").flatMap(x=>x.source_url.match(/apbaId=(C\d{4})/)?.slice(1)||[]));
const cursor=Number(previous.cursor)||0;
const rotation=[...candidates.slice(cursor%candidates.length),...candidates.slice(0,cursor%candidates.length)];
const batch=[...rotation.filter(x=>!done.has(x)),...rotation.filter(x=>done.has(x))].slice(0,24);
const coverage={directory_url:listUrl,discovery,codes:candidates,attempted_codes:batch,cursor:(cursor+batch.length)%candidates.length,registry_count:snapshot.monitoring?.registry_rows?.length||0};
writeFileSync("/tmp/alio-finance-coverage.json",JSON.stringify(coverage));
console.log("FINANCE COVERAGE PLAN",JSON.stringify({...coverage,codes:undefined}));

try{
 // Seed official report IDs observed in the public disclosure index. Names extracted from report, never guessed.
 const codes=batch;
 // Two workers only, bounded request rate.
 await Promise.all([codes.filter((_,i)=>i%2===0),codes.filter((_,i)=>i%2===1)].map(async batch=>{for(const code of batch){
  for(const kind of ["balance","income"]){
   const url="https://alio.go.kr/item/itemReportTerm.do?apbaId="+code+"&reportFormRootNo="+(kind==="balance"?"3120":"3130");
   const p=await browser.newPage({locale:"ko-KR"});
   try{
    await p.goto(url,{waitUntil:"domcontentloaded",timeout:18000});
    await p.waitForTimeout(900);
    for(const frame of p.frames()){
     const tables=await frame.evaluate(()=>{
      const text=e=>(e?.innerText||"").trim();
      const body=text(document.body);const lines=body.split("\n").map(s=>s.trim()).filter(Boolean);
      // The report repeats the institution name immediately after the reporting quarter.
      const i=lines.findIndex(s=>/^\(20\d\d년\s*[1-4]\/4분기\)$/.test(s));
      const company=i>=0?lines[i+1]:"";
      if(!company||company.length>100||/고유사업|재무상태표|손익계산서|단위/.test(company))return [];
      const result=[];
      for(const t of document.querySelectorAll("table")){
       const rows=[...t.rows].map(tr=>[...tr.cells].map(c=>text(c)));
       if(!rows.some(r=>r.some(c=>/20\d\d년\s*결산/.test(c))))continue;
       // Walk backwards in DOM order, capturing only the nearest statement title and business heading.
       const range=document.createRange();range.setStart(document.body,0);range.setEndBefore(t);
       const prev=range.toString().replace(/\s+/g," ");
       const title=[...prev.matchAll(/요약\s*(?:연결|별도)?\s*(?:재무상태표|포괄손익계산서|손익계산서)\s*\(\s*(?:K-IFRS|K-GAAP)\s*\)/g)].at(-1);
       const business=[...prev.matchAll(/(?:\d\.\s*)?(고유사업|기금계정)/g)].at(-1);
       if(!title||!business||business[1]!=="고유사업")continue;
       const nearby=prev.slice(title.index, title.index+180)+" "+text(t.querySelector("caption"))+" "+text(t).slice(0,120);
       if(!/단위\s*:\s*백만원/.test(nearby))continue;
       result.push({company,context:"고유사업 "+title[0]+" (단위: 백만원)",rows});
      }return result;
     }).catch(()=>[]);
     for(const t of tables)entries.push({...t,code,kind,url});
    }
    console.log("FINANCE REPORT",code,kind,entries.filter(x=>x.code===code&&x.kind===kind).length);
   }catch(e){console.log("FINANCE REPORT FAILED",code,kind,String(e).slice(0,140))}finally{await p.close()}
  }
 }}));
 entries.sort((a,b)=>a.code.localeCompare(b.code)||a.kind.localeCompare(b.kind));
 writeFileSync(path,JSON.stringify(entries));console.log("FINANCE TABLES",entries.length);
 if(!entries.length)process.exitCode=1;
}finally{await browser.close()}
