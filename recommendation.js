"use strict";
// Explainable preference matching, not legal eligibility or hiring probability.
(function(){
const words=v=>String(v||"").normalize("NFKC").split(/[,;\n]/).map(x=>x.trim().toLowerCase()).filter(Boolean).filter((x,i,a)=>a.indexOf(x)===i).slice(0,50);
const known=v=>!!String(v||"").trim()&&!/^(미확인|정보 없음|원문 확인|해당 없음|-|null)$/i.test(String(v||"").trim());
const escapeRegex=s=>s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
function contains(text,word){
 if(/^[a-z0-9+#.]+$/i.test(word))return new RegExp("(^|[^a-z0-9])"+escapeRegex(word)+"($|[^a-z0-9])","i").test(text);
 return text.includes(word);
}
const levels={high:1,associate:2,bachelor:3,master:4,doctor:5};
function education(value,choice){
 const s=String(value||"").replace(/\s/g,"");
 if(!known(value))return {state:"unknown",reason:"공고 학력 미확인"};
 if(/^(학력무관|학력제한없음|무학력제한|무관)$/.test(s))return {state:"match",reason:"공고 학력 제한 없음"};
 if(!levels[choice])return {state:"review",reason:"본인 학력 선택 필요"};
 const m=s.match(/^(고졸|고등학교졸업|전문대졸|대졸\(2[~～-]3년\)|대졸\(4년\)|학사|석사|박사)이상$/);
 if(!m)return {state:"review",reason:"학력 조건 원문 확인"};
 const required=/고졸|고등학교/.test(m[1])?1:/전문대|2[~～-]3/.test(m[1])?2:/4년|학사/.test(m[1])?3:m[1]==="석사"?4:5;
 return levels[choice]>=required?{state:"match",reason:"명시된 최소 학력 일치"}:{state:"conflict",reason:"명시된 최소 학력 미달 가능"};
}
function career(value,choice){
 const s=String(value||"").trim().replace(/\s/g,"");
 if(!known(value))return {state:"unknown",reason:"채용 경력 구분 미확인"};
 if(/^(무관|경력무관|신입[·,/+및또는]*경력|경력[·,/+및또는]*신입)$/.test(s))return {state:"match",reason:"신입·경력 모두 또는 무관"};
 if(!["new","experienced"].includes(choice))return {state:"review",reason:"본인 지원 구분 선택 필요"};
 if(/^(신입|경력)$/.test(s)){
  return (choice==="new"&&s==="신입")||(choice==="experienced"&&s==="경력")?{state:"match",reason:"채용 구분 일치 (세부 경력 요건 별도 확인)"}:{state:"conflict",reason:"선택한 지원 구분과 공고 구분 다름"};
 }
 return {state:"review",reason:"경력 연수·조건 원문 확인"};
}
function evaluate(j,p,phase){
 const text=[j.title,j.role,j.description,j.ncs].map(v=>String(v||"")).join(" ").normalize("NFKC").toLowerCase();
 const role=words(p.roles),skills=words(p.skills),regions=words(p.regions);
 const roleHits=role.filter(w=>contains(text,w)),skillHits=skills.filter(w=>contains(text,w));
 const roleState=!role.length?"not_set":roleHits.length?"match":"review";
 const regionState=!regions.length?"not_set":!known(j.region)?"unknown":regions.some(w=>contains(String(j.region).toLowerCase(),w))?"match":"review";
 const e=education(j.education,p.education),c=career(j.career_type,p.career);
 // Only canonical posting pay in 만원, never FSC raw amounts or employee average.
 const pay=Number(j.pay),target=Number(p.pay);
 const payState=!Number.isFinite(target)||target<=0?"not_set":!Number.isFinite(pay)||pay<=0?"unknown":pay>=target?"match":"review";
 const phaseState=phase==="접수 중"?"dated_open":phase==="출처 진행중"?"source_open":"other";
 const conflict=e.state==="conflict"||c.state==="conflict";
 const needsReview=[e.state,c.state,roleState,regionState,payState].some(x=>x==="unknown"||x==="review")||phaseState!=="dated_open";
 return {roleHits,skillHits,roleState,regionState,education:e,career:c,payState,phaseState,conflict,needsReview,matched:[roleState,regionState,payState,e.state,c.state].filter(x=>x==="match").length};
}
// Evidence labels are descriptive, not guarantees of eligibility or live availability.
const severeFlags=new Set(["source_date_conflict","registration_after_deadline","source_collision","link_not_found","future_observation"]);
function evidence(j,check){
 const q=j.quality, flags=Array.isArray(q?.flags)?q.flags:[];
 const direct=q?.link_kind==="detail_id"&&j.source_id!=="alio_csv";
 const conflict=!!j.source_collision||flags.some(f=>severeFlags.has(f))||check?.status==="not_found";
 const stale=flags.includes("stale");
 const state=conflict?"conflict":!q?"unknown":direct&&!stale?"direct":"review";
 const missing=Array.isArray(q?.missing_fields)?q.missing_fields.length:null;
 return {state,direct,conflict,stale,missing,linkStatus:check?.status||"not_checked",
   checkedAt:check?.checked_at||"",observedDate:j.last_confirmed_date||j.verified_at||"",
   deadlineTimeKnown:/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(j.deadline_time||""),
   linkKind:j.source_id==="alio_csv"?"search":q?.link_kind||"unverified_scope"};
}
function evidenceFilter(r,mode){
 return mode==="direct"?r.state==="direct":mode==="review"?r.state!=="direct":true;
}
function evidenceRank(r){return {direct:0,review:1,unknown:2,conflict:3}[r.state]??2;}
globalThis.CareerRecommendation=Object.freeze({evaluate,education,career,words,evidence,evidenceFilter,evidenceRank});
})();
