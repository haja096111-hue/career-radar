import {chromium} from "playwright";
import {readFileSync} from "node:fs";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
const choices=[["staff",/^임직원\s*수$/],["welfare",/^복리후생비$/],["policy",/^그\s*밖의\s*복리후생제도\s*등의\s*운영\s*현황$/],["balance",/^일가정\s*양립\s*지원제도\s*운영\s*현황$/],["income",/^수입\s*지출\s*현황$/]];
try{await Promise.all(choices.map(async([key,pattern])=>{
 const page=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 try{
  await page.goto("https://alio.go.kr/statistics/employeeAvg.do",{waitUntil:"domcontentloaded",timeout:35000});
  const pp=page.waitForEvent("popup",{timeout:8000}).catch(()=>null);
  await page.getByText("통계 다운로드",{exact:true}).filter({visible:true}).first().click({timeout:15000});
  const popup=await pp,view=popup||page;
  await view.waitForLoadState("domcontentloaded").catch(()=>{});
  const item=view.getByText(pattern).filter({visible:true}).last();await item.waitFor({state:"visible",timeout:15000});console.log("ALIO VIEW",key,(await view.locator("body").innerText()).slice(0,1500));let btn=null;
  for(let i=1;i<=4;i++){const hits=item.locator("xpath="+"../".repeat(i).replace(/\/$/,"")).getByText("엑셀 다운로드",{exact:true});if(await hits.count()===1){btn=hits;break}}
  if(!btn)throw Error("missing download button");
  const [d]=await Promise.all([view.waitForEvent("download",{timeout:35000}),btn.click({timeout:12000})]);const path="/tmp/alio-growth-"+key+".xlsx";await d.saveAs(path);
  const n=readFileSync(path).length;if(n<100||n>30000000)throw Error("invalid size");
  console.log("ALIO PROBE",key,d.suggestedFilename(),n);
  if(popup)await popup.close();
 }catch(e){console.log("ALIO PROBE FAILED",key,String(e).slice(0,300));process.exitCode=1}finally{await page.close()}
}))}finally{await browser.close()}
