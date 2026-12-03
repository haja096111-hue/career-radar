import {chromium} from "playwright";
import {writeFileSync,unlinkSync,readFileSync} from "node:fs";
import {extractCodes,planBatch,checkCatalog,verifiedCachedCatalog} from "./alio_finance_plan.mjs";
const path="/tmp/alio-finance.json", coveragePath="/tmp/alio-finance-coverage.json";
for(const p of [path,coveragePath])try{unlinkSync(p)}catch(e){if(e.code!=="ENOENT")throw e}
const previous=JSON.parse(readFileSync("data/jobs.json","utf8"));
const prior=previous.growth?.sources?.alio_financial_statements?.coverage||{};
let archived={};
try{archived=JSON.parse(readFileSync("data/alio-finance-catalog.json","utf8"))}catch(e){if(e.code!=="ENOENT")console.log("ALIO CATALOG ARCHIVE READ FAILED",String(e).slice(0,120))}

const registryCount=previous.monitoring?.registry_rows?.length||0;
const directory="https://alio.go.kr/organ/organDisclosureList.do";
async function scan(page,url){
 const response=await page.goto(url,{waitUntil:"domcontentloaded",timeout:30000});
 if(!response?.ok())throw Error("directory HTTP "+response?.status());
 await page.locator("body").waitFor({state:"attached",timeout:10000});
 await page.waitForTimeout(1200);
 // Use independent browser primitives instead of a composite page.evaluate return value.
 const body=await page.locator("body").innerText({timeout:10000});
 const html=(await Promise.all(page.frames().map(frame=>frame.content().catch(()=>"")))).join("\n");
 if(typeof body!=="string"||typeof html!=="string"||!html.length)throw Error("empty directory document");
 const total=Number(body.match(/(?:Total|총)\s*([\d,]+)\s*(?:건|개)?/i)?.[1]?.replaceAll(",","")||0);
 const attrs=[...html.matchAll(/\b(?:href|onclick|value|data-[\w-]+|id|name)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi)].map(m=>m[1]??m[2]??m[3]);
 const codes=extractCodes(attrs);
 console.log("ALIO DIRECTORY SCAN",url,"total",total,"codes",codes.length,"title",await page.title());
 return {total,codes};
}
async function discover(){
 const p=await browser.newPage({locale:"ko-KR"});
 try{
  const sources=[
   "https://alio.go.kr/item/itemOrganList.do?apbaId=C0070",
   "https://alio.go.kr/item/itemOrganList.do?reportFormRootNo=B1010",
   "https://alio.go.kr/mobile/item/itemList.do",
   directory
  ];
  // Cross-check with the latest downloaded official registry count rather than inferring it from codes.
  if(!Number.isInteger(registryCount)||registryCount<100||registryCount>1000)throw Error("missing official registry count");
  const candidates=[];
  for(let attempt=1;attempt<=3;attempt++){
   if(attempt>1)await p.waitForTimeout(2000*attempt);
   for(const url of sources){
   try{
    let first=await scan(p,url);
    if(!first.codes.length&&url===sources[0]){
     await p.waitForTimeout(3500);
     first=await scan(p,url);
    }
    if(first.codes.length===registryCount)return {codes:checkCatalog(first.codes,registryCount),source:url,status:"fresh",verifiedAt:new Date().toISOString()};
    const codes=new Set(first.codes);
    if(url===directory&&first.total===registryCount&&codes.size<registryCount){
     let stalled=0;
     for(let pageNo=2;pageNo<=100&&codes.size<registryCount&&stalled<2;pageNo++){
      const next=await scan(p,directory+"?pageNo="+pageNo);
      const before=codes.size;for(const code of next.codes)codes.add(code);
      stalled=codes.size===before?stalled+1:0;
     }
    }
    if(codes.size===registryCount)return {codes:checkCatalog([...codes],registryCount),source:url,status:"fresh",verifiedAt:new Date().toISOString()};
    candidates.push([...codes]);
   }catch(e){console.log("ALIO DIRECTORY SOURCE FAILED",url,String(e).slice(0,200))}
  }
   }
  const cached=verifiedCachedCatalog(prior,registryCount)||verifiedCachedCatalog(archived,registryCount);
  if(cached){console.log("ALIO DIRECTORY CACHE RETAINED",cached.codes.length,cached.verifiedAt);return cached;}
  // Do not union different catalogs: extra historical IDs could hide missing active institutions.
  throw Error("official catalog incomplete: "+candidates.map(c=>c.length).join(",")+"/"+registryCount);
 }finally{await p.close()}
}
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const entries=[];
try{
 const {codes:catalog,source:catalogSource,status:catalogStatus,verifiedAt:catalogVerifiedAt}=await discover();
 const limit=Number(process.env.ALIO_FINANCE_BATCH_SIZE||"40");
 if(!Number.isInteger(limit)||limit<1||limit>80)throw Error("invalid bounded batch size");
 const codes=planBatch(catalog,prior.outcomes||{},limit);
 const outcomes={};
 console.log("ALIO FINANCE PLAN",catalog.length,codes.length,JSON.stringify(codes));
 console.log("ALIO VERIFIED CATALOG",JSON.stringify({catalog_source:catalogSource,catalog_status:catalogStatus,catalog_verified_at:catalogVerifiedAt,catalog_total:catalog.length,catalog_codes:catalog}));
 // Two workers, sequential reports per institution, no concurrent duplicate requests.
 await Promise.all([codes.filter((_,i)=>i%2===0),codes.filter((_,i)=>i%2===1)].map(async batch=>{for(const code of batch){
  outcomes[code]={};
  for(const kind of ["balance","income"]){
   const url="https://alio.go.kr/item/itemReportTerm.do?apbaId="+code+"&reportFormRootNo="+(kind==="balance"?"3120":"3130");
   const p=await browser.newPage({locale:"ko-KR"});
   try{
    const response=await p.goto(url,{waitUntil:"domcontentloaded",timeout:18000});
    if(!response?.ok())throw Error("HTTP "+response?.status());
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
     }).catch(e=>{console.log("FINANCE FRAME ERROR",code,kind,String(e).slice(0,120));return []});
     for(const t of tables)entries.push({...t,code,kind,url});
    }
    const count=entries.filter(x=>x.code===code&&x.kind===kind).length;
    outcomes[code][kind]={status:count?"table_found":"no_valid_table",tables:count,attempted_at:new Date().toISOString()};
    console.log("FINANCE REPORT",code,kind,count);
   }catch(e){outcomes[code][kind]={status:"request_error",tables:0,attempted_at:new Date().toISOString()};console.log("FINANCE REPORT FAILED",code,kind,String(e).slice(0,140))}finally{await p.close();await new Promise(r=>setTimeout(r,350))}
  }
 }}));
 entries.sort((a,b)=>a.code.localeCompare(b.code)||a.kind.localeCompare(b.kind));
 writeFileSync(path,JSON.stringify(entries));console.log("FINANCE TABLES",entries.length);
 writeFileSync(coveragePath,JSON.stringify({catalog_source:catalogSource,catalog_status:catalogStatus,catalog_verified_at:catalogVerifiedAt,catalog_codes:catalog,batch_codes:codes,outcomes}));
 console.log("ALIO FINANCE BATCH",JSON.stringify({catalog:catalog.length,attempted:codes.length,tables:entries.length}));
 if(!entries.length)process.exitCode=1;
}finally{await browser.close()}
