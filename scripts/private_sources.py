"""V2.3 full affiliate triage and permission-aware source inventory. No employer scraping."""
import argparse,datetime as dt,json,os,pathlib,re,xml.etree.ElementTree as ET
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from scripts.collect import KST,atomic_write
from scripts.api_audit import read_https
from scripts.corporate_evidence import retry,code13,norm
ENDPOINT="https://apis.data.go.kr/1130000/affiliationCompSttusList/affiliationCompSttusListApi"
SOURCE="https://www.data.go.kr/data/15091894/openapi.do"
ROOT=pathlib.Path(__file__).resolve().parents[1]
SIZE=100
TECH=re.compile("반도체|전자|전기|기계|자동차|조선|선박|항공|철강|금속|화학|배터리|이차전지|전지|로봇|자동화|전력|발전|에너지|플랜트|엔지니어링|제조|설비|정밀|공학|소재")
def txt(v):return str(v or "").strip()
def page(raw,p):
    if len(raw)>8000000 or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    if root.findtext("resultCode") not in ("00","0","0000"):raise ValueError("FTC status")
    total=int(root.findtext("totalCount") or "-1")
    if total<1 or int(root.findtext("pageNo") or "-1")!=p:raise ValueError("FTC page")
    rows=[]
    for e in root.findall(".//affiliationCompSttus"):
        f={c.tag:txt(c.text) for c in e}
        if not f.get("entrprsNm") or not f.get("unityGrupNm"):raise ValueError("FTC missing identity")
        rows.append({"name":f["entrprsNm"],"group":f["unityGrupNm"],"crno":code13(f.get("jurirno")),"industry":f.get("indutyNm",""),"industry_code":f.get("indutyCode","")})
    if len(rows)!=min(SIZE,total-(p-1)*SIZE):raise ValueError("FTC page incomplete")
    return rows,total
def industry_rows(key,month,fetch=read_https):
    def get(p):return page(retry(fetch,ENDPOINT,{"ServiceKey":key,"pageNo":p,"numOfRows":SIZE,"presentnYear":month}),p)
    rows,total=get(1);n=(total+SIZE-1)//SIZE
    if not 1<=n<=80:raise ValueError("page limit")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for rs,t in pool.map(get,range(2,n+1)):
            if t!=total:raise ValueError("total changed")
            rows.extend(rs)
    if len(rows)!=total or any(key in json.dumps(r,ensure_ascii=False) for r in rows):raise ValueError("invalid industry inventory")
    return rows,total
def build(d,seeds,policy,industry,now):
    aff=d.get("corporate_evidence",{}).get("affiliates",{})
    rows=aff.get("records",[])
    if not rows or len(rows)!=aff.get("reported_total"):raise ValueError("affiliate source incomplete")
    industry_index=defaultdict(set)
    for r in industry:
        if r["crno"]:
            industry_index[(r["crno"],r["group"])].add((r["industry"],r["industry_code"]))
    seed_index=defaultdict(list)
    for s in seeds:
        if s.get("category") in ("private_candidate","foreign_candidate"):
            seed_index[norm(s["name"])].append(s)
    name_counts=Counter(norm(r["name"]) for r in rows)
    portals={p["group"]:p for p in policy["portals"]}
    companies={(p["group"],norm(p["name"])):p for p in policy.get("companies",[])}
    out=[]
    for i,r in enumerate(rows):
        c=industry_index[(r["crno"],r["group"])] if r["crno"] else set()
        ind,code=next(iter(c)) if len(c)==1 else ("","")
        s=seed_index[norm(r["name"])]
        seed=s[0] if len(s)==1 and name_counts[norm(r["name"])]==1 else None
        # Explicitly record screening criteria, not a prediction of active jobs.
        digits=re.sub(r"[^0-9]","",code);div=int(digits[:2]) if len(digits)>=2 else -1
        technical=bool(TECH.search(ind)) or 10<=div<=34 or div in (35,41,42)
        priority="technical_industry" if technical else "seed_candidate" if seed else "other_or_unknown"
        portal=portals.get(r["group"])
        if portal and portal["scope"]=="single_company" and norm(r["name"])!=norm(r["group"]):portal=None
        direct=(companies.get((r["group"],norm(r["name"]))) or companies.get((None,norm(r["name"])))) if name_counts[norm(r["name"])]==1 else None
        if direct:portal=direct
        url=portal["url"] if portal else (seed.get("career_url") if seed else None)
        source_state="official_group_or_company_link" if portal else "existing_link_unreviewed" if url else "unresearched"
        out.append({"row":i,"name":r["name"],"group":r["group"],"crno":r["crno"],"industry":ind,"industry_code":code,"priority":priority,"seed_name_candidate":bool(seed),"url":url,"source_state":source_state,"scope":portal["scope"] if portal else (seed.get("link_kind") if seed else None),"evidence":portal["evidence"] if portal else None,"collection_mode":"link_only" if url else "unresearched","permission":"unconfirmed","industry_source":SOURCE if ind or code else None})
    summary={"affiliates":len(out),"groups":len({r["group"] for r in out}),"industry_matched":sum(bool(r["industry"] or r["industry_code"]) for r in out),"priorities":dict(Counter(r["priority"] for r in out)),"source_states":dict(Counter(r["source_state"] for r in out)),"automated_company_sources":0}
    priority_rows=[r for r in out if r["priority"]!="other_or_unknown"]
    summary["priority_source_states"]=dict(Counter(r["source_state"] for r in priority_rows))
    summary["official_link_scopes"]=dict(Counter(r["scope"] for r in out if r["source_state"]=="official_group_or_company_link"))
    summary["priority_official_link_scopes"]=dict(Counter(r["scope"] for r in priority_rows if r["source_state"]=="official_group_or_company_link"))
    return {"month":aff["month"],"generated_at":now.isoformat(),"summary":summary,"rows":out,"portals":policy["portals"],"companies":policy.get("companies",[]),"api_policy":policy["api_policy"]}
def incheon_probe(key,fetch=read_https):
    if not key:return {"status":"missing_key"}
    try:
        d=json.loads(fetch("https://www.incheon.go.kr/jobs/api/data/rcrut.do",{"key":key,"page":1}))
        if d.get("status")!="OK":return {"status":"rejected","code":str(d.get("code")) if str(d.get("code")).isdigit() else None}
        rows=d["data"]["list"]
        if not isinstance(rows,list) or any(not isinstance(x,dict) for x in rows):raise ValueError("response shape")
        fields=("rcrut_info_sn","corp_nm","rcrut_ttl","url","powk_addr","pbanc_bgng_dt","pbanc_end_dt","wage_amt","acbg_cnd_nm","work_type_nm")
        return {"status":"response_verified","page_rows":len(rows),"reported_count":d["data"].get("count") if str(d["data"].get("count")).isdigit() else None,"field_counts":{f:sum(bool(txt(x.get(f))) for x in rows) for f in fields},"published":0}
    except Exception as e:return {"status":"failed","error_type":type(e).__name__}
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--out",default="data/private-source-inventory.json");p.add_argument("--force",action="store_true");p.add_argument("--require-industry",action="store_true");p.add_argument("--probe-incheon",action="store_true");a=p.parse_args()
    now=dt.datetime.now(KST);path=pathlib.Path(a.out);d=json.loads(pathlib.Path(a.data).read_bytes())
    seeds=json.loads((ROOT/"data/employer-seeds.json").read_bytes())["rows"];policy=json.loads((ROOT/"config/private-source-policy.json").read_bytes())
    prev=json.loads(path.read_bytes()) if path.exists() else {};month=d["corporate_evidence"]["affiliates"]["month"]
    industry=[];state={"status":"not_collected"}
    if not a.force and prev.get("month")==month and prev.get("industry_state",{}).get("status")=="success":
        try:
            if now-dt.datetime.fromisoformat(prev["industry_state"]["last_success_at"])<dt.timedelta(days=30):
                industry=[{"crno":r["crno"],"group":r["group"],"industry":r["industry"],"industry_code":r["industry_code"]} for r in prev["rows"] if r["industry"] or r["industry_code"]];state=prev["industry_state"]
        except ValueError:pass
    if state["status"]!="success":
        key=os.getenv("FTC_COMPANY_API_KEY","").strip()
        try:
            if not key:raise ValueError("missing key")
            industry,total=industry_rows(key,month);state={"status":"success","reported_total":total,"records":len(industry),"last_success_at":now.isoformat()}
        except Exception as e:
            if a.require_industry:raise SystemExit("FTC industry collection failed: "+type(e).__name__)
            if prev.get("month")==month and prev.get("industry_state",{}).get("last_success_at"):
                industry=[{"crno":r["crno"],"group":r["group"],"industry":r["industry"],"industry_code":r["industry_code"]} for r in prev["rows"] if r["industry"] or r["industry_code"]]
                state={**prev["industry_state"],"status":"failed_retained","error_type":type(e).__name__}
            else:state={"status":"failed","error_type":type(e).__name__}
    out=build(d,seeds,policy,industry,now);out["industry_state"]=state
    if a.require_industry and out["summary"]["industry_matched"]!=out["summary"]["affiliates"]:raise SystemExit("industry coverage incomplete")
    path.parent.mkdir(parents=True,exist_ok=True);atomic_write(path,out)
    print("PRIVATE SOURCE INVENTORY",json.dumps({"industry_state":state,**out["summary"]},ensure_ascii=False))
    if a.probe_incheon:print("INCHEON PROBE",json.dumps(incheon_probe(os.getenv("INCHEON_JOBS_API_KEY","").strip()),ensure_ascii=False))
if __name__=="__main__":main()
