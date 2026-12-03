import {chromium} from "playwright";
import {readFileSync} from "node:fs";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
async function download(kind,url,path){
 const page=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 try{
 await page.goto(url,{waitUntil:"domcontentloaded",timeout:35000});
 if(kind==="alio"){
  // The official statistics dialog may open a new tab rather than a DOM modal.
  const popupPromise=page.waitForEvent("popup",{timeout:8000}).catch(()=>null);
  await page.getByText("통계 다운로드",{exact:true}).filter({visible:true}).first().click({timeout:15000});
  const popup=await popupPromise;
  const view=popup||page;
  await view.waitForLoadState("domcontentloaded").catch(()=>{});
  console.log("ALIO download view:",(await view.locator("body").innerText()).slice(-3000));
  const item=view.getByText(/^직원\s*평균\s*보수$/).filter({visible:true}).last();
  let button=null;
  for(let i=1;i<=4;i++){
   const parent=item.locator("xpath="+"../".repeat(i).replace(/\/$/,""));
   const hits=parent.getByText("엑셀 다운로드",{exact:true});
   if(await hits.count()===1){button=hits;break}
  }
  if(!button)throw Error("cannot uniquely locate salary download button");
  const [d]=await Promise.all([view.waitForEvent("download",{timeout:35000}),button.click({timeout:12000})]);await d.saveAs(path);
  console.log("ALIO filename: "+d.suggestedFilename());
  if(popup)await popup.close();
 }else{
  const btn=page.getByText("다운로드",{exact:true}).filter({visible:true}).first();
  const [d]=await Promise.all([page.waitForEvent("download",{timeout:40000}),btn.click({timeout:15000})]);await d.saveAs(path)
 }
 const b=readFileSync(path);if(!b.length||b.length>30000000)throw Error("invalid size");console.log(kind+" downloaded "+b.length+" bytes");
 }catch(e){console.log(kind+" download failed: "+String(e).slice(0,700));console.log((await page.locator("body").innerText().catch(()=>"")).slice(-3500));process.exitCode=1}finally{await page.close()}
}
try{await Promise.all([download("alio","https://alio.go.kr/statistics/employeeAvg.do","/tmp/alio-pay.xlsx"),download("local","https://www.data.go.kr/data/15169932/fileData.do","/tmp/local-pay.xlsx")])}finally{await browser.close()}
