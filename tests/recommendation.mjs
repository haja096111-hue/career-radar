import assert from "node:assert/strict";
import test from "node:test";
import "../recommendation.js";
const R=globalThis.CareerRecommendation;
const P={roles:"PLC, 생산기술",skills:"CAD",regions:"부산",education:"bachelor",career:"new",pay:5000};
test("missing information is not a rejection and raw averages are ignored",()=>{const r=R.evaluate({title:"PLC",amount_raw:"100000000",description:"SCADA"},P,"출처 진행중");assert.equal(r.payState,"unknown");assert.equal(r.education.state,"unknown");assert.equal(r.conflict,false);assert.equal(r.needsReview,true);assert.deepEqual(r.skillHits,[]);});
test("explicit minimum and exact recruitment class",()=>{const r=R.evaluate({title:"생산기술 CAD",education:"학사 이상",career_type:"경력",pay:6000,region:"부산광역시"},P,"접수 중");assert.equal(r.education.state,"match");assert.equal(r.career.state,"conflict");assert.equal(r.conflict,true);assert.equal(r.payState,"match");assert.equal(r.regionState,"match");});
test("complex or ambiguous requirements are not treated as exclusion",()=>{assert.equal(R.education("대졸(4년) 또는 동등학력","high").state,"review");assert.equal(R.career("경력 3년 이상 또는 신입","new").state,"review");assert.equal(R.career("신입·경력","new").state,"match");assert.equal(R.education("석사 이상","bachelor").state,"conflict");});
test("no preference is neutral and source status is distinct",()=>{const r=R.evaluate({title:"기계",education:"학력무관",career_type:"무관"},{roles:"",skills:"",regions:"",pay:0},"출처 진행중");assert.equal(r.roleState,"not_set");assert.equal(r.payState,"not_set");assert.equal(r.phaseState,"source_open");assert.equal(r.needsReview,true);});

test("direct link identification is not equivalent to an HTTP or eligibility guarantee",()=>{
 const j={quality:{link_kind:"detail_id",flags:[],missing_fields:["pay"]},deadline_time:"18:00",verified_at:"2026-12-10"};
 const e=R.evidence(j);
 assert.equal(e.state,"direct");assert.equal(e.linkStatus,"not_checked");assert.equal(e.missing,1);assert.equal(e.deadlineTimeKnown,true);
 assert.equal(R.evidence({...j,source_id:"alio_csv"}).state,"review");
 assert.equal(R.evidence({...j,quality:undefined}).state,"unknown");
 assert.equal(R.evidence({...j,quality:{...j.quality,flags:["stale"]}}).state,"review");
 assert.equal(R.evidence(j,{status:"not_found"}).state,"conflict");
 assert.equal(R.evidence({...j,quality:{...j.quality,flags:["source_date_conflict"]}}).state,"conflict");
 assert.equal(R.evidence({...j,deadline_time:"99:00"}).deadlineTimeKnown,false);
});
test("evidence filter partitions candidates and priority leaves preference scoring independent",()=>{
 const rows=["direct","review","unknown","conflict"].map(state=>({state}));
 assert.equal(rows.filter(x=>R.evidenceFilter(x,"")).length,4);
 assert.equal(rows.filter(x=>R.evidenceFilter(x,"direct")).length,1);
 assert.equal(rows.filter(x=>R.evidenceFilter(x,"review")).length,3);
 assert.ok(R.evidenceRank(rows[0])<R.evidenceRank(rows[3]));
 const a=R.evaluate({title:"PLC",pay:5000},P,"접수 중");
 assert.equal(a.payState,"match");assert.equal(a.education.state,"unknown");
});
