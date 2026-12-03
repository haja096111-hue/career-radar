import test from "node:test";
import assert from "node:assert/strict";
import {extractCodes,checkCatalog,planBatch,verifiedCachedCatalog} from "../scripts/alio_finance_plan.mjs";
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

test("cached catalog must be previously verified, complete, recent and unchanged in size",()=>{
 const c=Array.from({length:100},(_,i)=>"C"+String(i+1).padStart(4,"0")),now=Date.parse("2026-12-04T00:00:00Z");
 const p={catalog_source:"https://alio.go.kr/item/itemOrganList.do?apbaId=C0070",catalog_total:100,catalog_codes:c,catalog_verified_at:"2026-12-03T00:00:00Z"};
 assert.equal(verifiedCachedCatalog(p,100,now).status,"cached");
 assert.equal(verifiedCachedCatalog(p,101,now),null);
 assert.equal(verifiedCachedCatalog({...p,catalog_codes:c.slice(1)},100,now),null);
 assert.equal(verifiedCachedCatalog({...p,catalog_verified_at:"2026-11-20T00:00:00Z"},100,now),null);
 assert.equal(verifiedCachedCatalog({...p,catalog_source:"https://example.com"},100,now),null);
});

test("official alternative item directory is an allowed cached source",()=>{
 const codes=Array.from({length:100},(_,i)=>"C"+String(i+1).padStart(4,"0"));
 const p={catalog_source:"https://alio.go.kr/item/itemOrganList.do?reportFormRootNo=B1010",catalog_total:100,catalog_codes:codes,catalog_verified_at:"2026-12-03T00:00:00Z"};
 assert.equal(verifiedCachedCatalog(p,100,Date.parse("2026-12-04T00:00:00Z")).source,p.catalog_source);
});
