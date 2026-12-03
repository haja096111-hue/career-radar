import {chromium} from "playwright";
import {readFileSync,unlinkSync} from "node:fs";
const path="/tmp/seoul-finance.csv";try{unlinkSync(path)}catch(e){if(e.code!=="ENOENT")throw e}
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
try{
 const p=await browser.newPage({acceptDownloads:true,locale:"ko-KR"});
 await p.goto("https://www.data.go.kr/data/15143306/fileData.do",{waitUntil:"domcontentloaded",timeout:35000});
 const btn=p.getByText("다운로드",{exact:true}).filter({visible:true}).first();
 const [d]=await Promise.all([p.waitForEvent("download",{timeout:40000}),btn.click({timeout:15000})]);await d.saveAs(path);
 const b=readFileSync(path);if(!b.length||b.length>2000000)throw Error("invalid CSV size");console.log("Official Seoul finance file: "+d.suggestedFilename()+" / "+b.length+" bytes");
}finally{await browser.close()}
