import {chromium} from "playwright";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{for(const [key,url] of [["balance","https://www.data.go.kr/data/3045608/fileData.do"],["income","https://www.data.go.kr/data/15050505/fileData.do"],["alio","https://alio.go.kr/statistics/financialInfo.do"]]){
const p=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
try{await p.goto(url,{waitUntil:"domcontentloaded",timeout:35000});console.log("FINANCE PAGE",key,p.url(),(await p.locator("body").innerText()).slice(0,9000));
console.log("FINANCE LINKS",key,JSON.stringify(await p.locator("a,button").evaluateAll(es=>es.map(e=>({text:e.innerText.trim().slice(0,160),href:e.getAttribute("href"),onclick:e.getAttribute("onclick")})).filter(e=>/다운로드|재무|손익|결산|엑셀/.test(e.text)).slice(0,60))));
if(key!=="alio"){const btn=p.getByText("다운로드",{exact:true}).filter({visible:true}).first();if(await btn.count()){const [d]=await Promise.all([p.waitForEvent("download",{timeout:18000}),btn.click({timeout:12000})]);await d.saveAs("/tmp/finance-"+key+".pdf");console.log("FINANCE FILE",key,d.suggestedFilename())}}
}catch(e){console.log("FINANCE PROBE ERROR",key,String(e).slice(0,500))}finally{await p.close()}
}}finally{await browser.close()}
