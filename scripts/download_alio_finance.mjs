import {chromium} from "playwright";
import {writeFileSync,unlinkSync} from "node:fs";
const path="/tmp/alio-finance.json";try{unlinkSync(path)}catch(e){if(e.code!=="ENOENT")throw e}
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const entries=[];
try{
 // Seed official report IDs observed in the public disclosure index. Names extracted from report, never guessed.
 const codes=["C0388","C0396","C0257","C0127","C0240","C0399","C0102","C0130","C0415","C1060"];
 // Two workers only, bounded request rate.
 await Promise.all([codes.slice(0,5),codes.slice(5)].map(async batch=>{for(const code of batch){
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
