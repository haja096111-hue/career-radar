"""Build a provenance-aware employer directory from public registry, candidates and observed jobs."""
import argparse, csv, datetime as dt, io, json, pathlib, re
from collections import defaultdict
from scripts.collect import KST, atomic_write
from scripts.database import norm, digest, safe_url

REGISTRY="https://www.data.go.kr/data/15088742/fileData.do"
ALIO="https://job.alio.go.kr/recruit.do"
REGIONAL={"부산","울산","경남","경상남도"}
REGIONAL_CANDIDATES=set("르노코리아,성우하이텍,리노공업,DN솔루션즈,현대자동차,HD현대중공업,HD현대삼호,한화오션,삼성중공업,두산에너빌리티,현대로템,한국항공우주산업,S-OIL,SK에너지,롯데정밀화학,고려아연,LS MnM,풍산,한국철강,대한제강,동국제강,태광,성광벤드,하이록코리아,비엠티,디케이락,한국카본,동성화인텍,STX엔진,HD현대마린엔진,케이조선,HJ중공업,대양전기공업,강림중공업,파나시아,선보공업,동화엔텍,한라IMS,테크로스,SK오션플랜트".split(","))
def namekey(s):
    return norm(s)
def legalkey(s):
    return re.sub(r"\s+","",re.sub(r"^(?:주식회사|\(주\))\s*|\s*(?:주식회사|\(주\))$","",namekey(s))).casefold()
def read_registry(path):
    raw=pathlib.Path(path).read_bytes()
    if not raw or len(raw)>5_000_000:raise ValueError("invalid registry size")
    for enc in ("utf-8-sig","cp949"):
        try:s=raw.decode(enc);break
        except UnicodeDecodeError:continue
    else:raise ValueError("registry encoding")
    reader=csv.DictReader(io.StringIO(s))
    if not reader.fieldnames or not {"기관명","기관유형","주무부처","소재지"}.issubset(set(reader.fieldnames)):raise ValueError("unexpected registry columns")
    rows=[]
    for r in reader:
        if not (r.get("기관명") or "").strip():raise ValueError("missing registry name")
        rows.append({"name":norm(r["기관명"]),"institution_type":(r.get("기관유형") or "").strip(),"ministry":(r.get("주무부처") or "").strip(),"parent":(r.get("상위기관") or "").strip(),"address":(r.get("소재지") or "").strip()})
    if len(rows)<100:raise ValueError("incomplete registry")
    return rows
def build(data,seeds,registry,now,registry_state):
    records={};alias_map=defaultdict(set);legal_map=defaultdict(set)
    def add(name):
        k=namekey(name)
        if k not in records:
            records[k]={"id":digest("monitor",k),"name":k,"aliases":[],"category":"unclassified","group":"","industry":"","classification_status":"unverified","career_url":None,"link_kind":None,"link_reference_date":None,"source":None,"registry":None,"regional_candidate":False,"job_ids":[]}
        return records[k]
    for s in seeds:
        r=add(s["name"])
        for k in ("category","group","industry","classification_status","career_url","link_kind","link_reference_date","source"):r[k]=s.get(k)
        if r["career_url"]:safe_url(r["career_url"])
        r["aliases"]=sorted(set(s.get("aliases",[])))
        r["regional_candidate"]=r["name"] in REGIONAL_CANDIDATES or (r["category"]=="local_public" and r["name"].startswith(("부산","울산","경남","창원","김해","양산")))
    # Registry is authoritative for public designation; do not collapse different official names.
    for s in registry:
        r=add(s["name"])
        r.update(category="public_registry",classification_status="official_registry",registry=s,source=REGISTRY)
        if not r["career_url"]:r.update(career_url=ALIO,link_kind="public_search")
    for k,r in records.items():
        legal_map[legalkey(k)].add(k)
        for alias in r["aliases"]:alias_map[namekey(alias)].add(k)
    # Exact names first, then explicit or unique legal-form normalization only.
    for j in data["jobs"]:
        k=namekey(j["company"])
        candidates=alias_map[k] if len(alias_map[k])==1 else legal_map[legalkey(k)]
        target=k if k in records else next(iter(candidates)) if len(candidates)==1 else k
        r=add(target)
        if k!=target and k not in r["aliases"]:r["aliases"].append(k)
        if j.get("public_sector") or j.get("source_id") in ("alio_jobs","alio_csv"):
            if r["category"]!="public_registry":
                r.update(category="public_observed",classification_status="observed_public_source",source=ALIO)
                if not r["career_url"]:r.update(career_url=ALIO,link_kind="public_search")
        elif r["category"]=="unclassified" and j.get("private_sector"):
            r.update(category="private_observed",classification_status="observed_source")
        r["job_ids"].append(j["id"])
    jobs={j["id"]:j for j in data["jobs"]}
    for r in records.values():
        rows=[jobs[k] for k in r["job_ids"]]
        auto=[j for j in rows if j.get("collection_method") in ("api","feed")]
        r["job_count"]=len(rows);r["auto_count"]=len(auto)
        r["sources"]=sorted({j["source_id"] for j in rows})
        r["last_seen_at"]=max((j.get("last_seen_at") for j in auto if j.get("last_seen_at")),default=None)
        r["last_confirmed_date"]=max((j.get("last_confirmed_date") or j.get("verified_at") for j in rows if j.get("last_confirmed_date") or j.get("verified_at")),default=None)
        r["monitor_status"]="observed_auto" if auto else "observed_manual" if rows else "not_observed"
        r["aliases"]=sorted(set(r["aliases"]))
        addr=(r["registry"] or {}).get("address","")
        r["regional_verified"]=bool(addr and addr.split()[0] in ("부산","부산광역시","울산","울산광역시","경남","경상남도"))
    out={"schema_version":"1.0","generated_at":now.isoformat(),"registry_state":registry_state,"registry_rows":registry,"employers":sorted(records.values(),key=lambda r:r["name"])}
    validate(out,data)
    return out
def validate(m,d):
    rows=m["employers"];ids=[r["id"] for r in rows];names=[r["name"] for r in rows]
    if len(ids)!=len(set(ids)) or len(names)!=len(set(names)):raise ValueError("duplicate employer")
    assigned=[k for r in rows for k in r["job_ids"]]
    if sorted(assigned)!=sorted(j["id"] for j in d["jobs"]):raise ValueError("job assignment mismatch")
    for r in rows:
        if r["career_url"]:safe_url(r["career_url"])
        if r["job_count"]!=len(r["job_ids"]) or r["auto_count"]>r["job_count"]:raise ValueError("invalid counts")
        if r["monitor_status"]=="observed_auto" and not r["auto_count"]:raise ValueError("false auto status")
    return True
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--seeds",default="data/employer-seeds.json");p.add_argument("--csv",default="/tmp/public-employers.csv");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"));now=dt.datetime.now(KST)
    previous=d.get("monitoring",{});registry=previous.get("registry_rows",[]);state=dict(previous.get("registry_state",{}))
    state["attempted_at"]=now.isoformat()
    try:
        registry=read_registry(a.csv);state.update(status="success",last_success_at=now.isoformat(),count=len(registry),source=REGISTRY);state.pop("error_type",None)
    except Exception as exc:
        state.update(status="failed_retained" if registry else "unavailable",error_type=type(exc).__name__,count=len(registry),source=REGISTRY)
    seeds=json.loads(pathlib.Path(a.seeds).read_text(encoding="utf-8"))["rows"]
    d["monitoring"]=build(d,seeds,registry,now,state);atomic_write(path,d)
    rows=d["monitoring"]["employers"]
    print("MONITOR PASS: employers=%d registry=%d auto_observed=%d linked=%d registry_status=%s"%(len(rows),len(registry),sum(r["auto_count"]>0 for r in rows),sum(bool(r["career_url"]) for r in rows),state["status"]))
if __name__=="__main__":main()
