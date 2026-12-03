import {chromium} from "playwright";
import {readFileSync} from "node:fs";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
async function download(kind,url,path){
 const page=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 try{
 await page.goto(url,{waitUntil:"domcontentloaded",timeout:35000});
 if(kind==="alio"){
  await page.getByText("통계 다운로드",{exact:true}).filter({visible:true}).first().click({timeout:15000});
  console.log("ALIO visible dialog controls:",(await page.locator("button:visible,a:visible,input:visible,label:visible,select:visible").evaluateAll(es=>es.map(e=>({tag:e.tagName,t:(e.innerText||e.getAttribute("title")||e.getAttribute("value")||"").trim().slice(0,100),type:e.getAttribute("type")})).filter(x=>/보수|초임|다운로드|엑셀|선택/.test(x.t)))).slice(-40));
  const item=page.getByText("직원평균보수",{exact:true}).filter({visible:true}).last();
  await item.click({timeout:12000});
  const dl=page.waitForEvent("download",{timeout:15000});
  const result=await Promise.race([dl.then(d=>({d})).catch(()=>({})),new Promise(r=>setTimeout(()=>r({}),3000))]);
  if(result.d){await result.d.saveAs(path);}
  else{const btn=page.getByRole("button",{name:/^(다운로드|엑셀 다운로드|확인)$/}).filter({visible:true}).last();await btn.click({timeout:10000});await (await dl).saveAs(path)}
 }else{
  const btn=page.getByText("다운로드",{exact:true}).filter({visible:true}).first();
  const [d]=await Promise.all([page.waitForEvent("download",{timeout:40000}),btn.click({timeout:15000})]);await d.saveAs(path)
 }
 const b=readFileSync(path);if(!b.length||b.length>30000000)throw Error("invalid size");console.log(kind+" downloaded "+b.length+" bytes");
 }catch(e){console.log(kind+" download failed: "+String(e).slice(0,700));console.log((await page.locator("body").innerText().catch(()=>"")).slice(-3500));process.exitCode=1}finally{await page.close()}
}
try{await Promise.all([download("alio","https://alio.go.kr/statistics/employeeAvg.do","/tmp/alio-pay.xlsx"),download("local","https://www.data.go.kr/data/15169932/fileData.do","/tmp/local-pay.xlsx")])}finally{await browser.close()}
