import test from "node:test";
import assert from "node:assert/strict";
import {extractCodes,checkCatalog,planBatch} from "../scripts/alio_finance_plan.mjs";
test("official code extraction and incomplete catalog rejection",()=>{
 assert.deepEqual(extractCodes(["detail('C0001')","?apbaId=C0102","C0001","XC1234","C12345","unknown"]),["C0001","C0102"]);
 const c=Array.from({length:100},(_,i)=>"C"+String(i+1).padStart(4,"0"));
 assert.equal(checkCatalog([...c,c[0]],100).length,100);
 assert.throws(()=>checkCatalog(c.slice(1),100),/incomplete/);
});
test("all institutions rotate before revisiting and incomplete attempts retry",()=>{
 const c=Array.from({length:355},(_,i)=>"C"+String(i+1).padStart(4,"0")),history={};
 let n=0;while(n<c.length){const batch=planBatch(c,history,40);const unseen=batch.filter(code=>!history[code]);assert.equal(unseen.length,Math.min(40,c.length-n));
 for(const code of batch)history[code]={balance:{attempted_at:String(n).padStart(4,"0")},income:{attempted_at:String(n).padStart(4,"0")}};n+=unseen.length}
 assert.equal(Object.keys(history).length,355);
 delete history.C0355.income;
 assert.equal(planBatch(c,history,1)[0],"C0355");
});
