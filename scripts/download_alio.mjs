import {chromium} from "playwright";
import {readFileSync} from "node:fs";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{
 const page=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 await page.goto("https://job.alio.go.kr/recruit.do",{waitUntil:"domcontentloaded",timeout:35000});
 const button=page.getByText("CSV 다운로드",{exact:true}).first();
 await button.waitFor({state:"visible",timeout:18000});
 const [download]=await Promise.all([page.waitForEvent("download",{timeout:45000}),button.click()]);
 await download.saveAs("/tmp/alio.csv");
 const bytes=readFileSync("/tmp/alio.csv");
 if(!bytes.length||bytes.length>25000000)throw Error("unexpected CSV size");
 console.log("Official public CSV downloaded; bytes="+bytes.length);
 // Only log column names, not arbitrary content or credentials.
 for(const encoding of ["utf-8","euc-kr"]){try{const line=new TextDecoder(encoding,{fatal:true}).decode(bytes).split(/\r?\n/)[0];console.log("CSV header: "+line.slice(0,500));break}catch{}}
}finally{await browser.close()}
