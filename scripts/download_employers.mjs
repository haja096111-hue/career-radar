import {chromium} from "playwright";
import {readFileSync} from "node:fs";
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{
 const page=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 await page.goto("https://www.data.go.kr/data/15088742/fileData.do",{waitUntil:"domcontentloaded",timeout:35000});
 const button=page.getByText("다운로드",{exact:true}).filter({visible:true}).first();
 await button.waitFor({state:"visible",timeout:15000});
 const [download]=await Promise.all([page.waitForEvent("download",{timeout:35000}),button.click()]);
 await download.saveAs("/tmp/public-employers.csv");
 const b=readFileSync("/tmp/public-employers.csv");if(!b.length||b.length>5000000)throw Error("invalid download");
 console.log("Official employer registry downloaded: "+b.length+" bytes");
}finally{await browser.close()}
