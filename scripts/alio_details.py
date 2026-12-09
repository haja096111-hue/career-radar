"""V2.4 bounded official ALIO detail enrichment; source IDs remain immutable."""
import argparse, collections, datetime as dt, json, os, pathlib, re, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from scripts.collect import KST, atomic_write
from scripts.api_audit import read_https
from scripts.public_jobs import normalize, API_SOURCE, val
from scripts.database import norm, safe_url, validate_job
from scripts.quality import known, detail_identity

ENDPOINT="https://apis.data.go.kr/1051000/recruitment/detail"
CATALOG="https://www.data.go.kr/data/15125273/openapi.do"
FIELDS=("region","start","deadline","education","employment","career_type","recruit_count","qualifications","preferred","selection_steps","ncs","description","institution_type","application_url")
EXTRA=("disqualification","preference_detail","attachments","stages")
MAX_REQUESTS=60

def clean(v,limit=4000):
    return str(v or "").strip()[:limit]

def detail(raw,sn):
    d=json.loads(raw)
    if not isinstance(d,dict) or "OpenAPI_ServiceResponse" in d:raise ValueError("API error")
    box=d.get("response",d)
    if not isinstance(box,dict):raise ValueError("bad envelope")
    header=box.get("header") or {}
    body=box.get("body",box)
    if not isinstance(body,dict):raise ValueError("bad body")
    code=header.get("resultCode",box.get("resultCode",body.get("resultCode")))
    if code is None or str(code) not in ("0","00","0000","200"):raise ValueError("API status")
    item=body.get("result")
    if isinstance(item,list) and len(item)==1:item=item[0]
    if not isinstance(item,dict) or str(item.get("recrutPblntSn"))!=sn:raise ValueError("detail ID mismatch")
    return item

def safe_attachment(url,key):
    if not isinstance(url,str) or not url:return ""
    if url.startswith("/"):url=urllib.parse.urljoin("https://job.alio.go.kr",url)
    try:
        p=safe_url(url)
        if p.scheme!="https" or p.port not in (None,443) or not any(p.hostname==h or p.hostname.endswith("."+h) for h in ("alio.go.kr","data.go.kr")):return ""
        if key and key in url:return ""
        return url
    except ValueError:return ""

def enrich(j,raw,now,key=""):
    sn=j["id"].split(":",1)[1]
    item=detail(raw,sn)
    official=normalize(item,now,API_SOURCE)
    if official["id"]!=j["id"] or norm(official["company"])!=norm(j["company"]) or norm(official["title"])!=norm(j["title"]):raise ValueError("detail identity mismatch")
    if any(j.get(k) and official.get(k) and j[k]!=official[k] for k in ("start","deadline")):raise ValueError("detail date conflict")
    out=dict(j);filled=[]
    for k in FIELDS:
        if not known(out.get(k)) and known(official.get(k)):
            v=official[k]
            if isinstance(v,str) and len(v)>10000:continue
            out[k]=v;filled.append(k)
    meta={"verified_at":now.isoformat(),"sn":sn,"source":CATALOG,"filled_fields":sorted(set(j.get("alio_detail",{}).get("filled_fields",[])+filled))}
    for f,k in (("disqualification","disqlfcRsn"),("preference_detail","prefCn")):
        value=clean(item.get(k))
        if value:meta[f]=value
    files=[]
    if isinstance(item.get("files"),list):
        for f in item["files"][:30]:
            if not isinstance(f,dict):continue
            name=clean(f.get("atchFileNm"),250)
            url=safe_attachment(f.get("url"),key)
            if name:files.append({"name":name,"url":url,"type":clean(f.get("atchFileType"),30)})
    if files:meta["attachments"]=files
    stages=[]
    if isinstance(item.get("steps"),list):
        for step in item["steps"][:30]:
            if not isinstance(step,dict):continue
            # Stage titles and public dates only; do not publish applicant records.
            title=clean(step.get("recrutPbancTtl"),250)
            when=clean(step.get("rsnOcrnYmd"),30)
            if title or when:stages.append({"title":title,"date":when})
    if stages:meta["stages"]=stages
    out["alio_detail"]=meta
    if key and key in json.dumps(out,ensure_ascii=False):raise ValueError("credential in response")
    validate_job(out)
    return out,filled

def same_identity(a,b):
    return all(a.get(k)==b.get(k) for k in ("id","company","title")) and all(not a.get(k) or not b.get(k) or a[k]==b[k] for k in ("start","deadline"))

def restore(d,previous):
    old={j["id"]:j for j in previous["jobs"]}
    for j in d["jobs"]:
        if j.get("source_id")!=API_SOURCE:continue
        p=old.get(j["id"],{})
        meta=p.get("alio_detail")
        if not meta or not same_identity(j,p):continue
        for k in meta.get("filled_fields",[]):
            if k in FIELDS and not known(j.get(k)) and known(p.get(k)):j[k]=p[k]
        j.setdefault("alio_detail",meta)

def candidate_key(j):
    return (norm(j["company"]),norm(j["title"]),j.get("deadline")) if j.get("deadline") else None
def candidates(jobs):
    index=collections.defaultdict(list);csv_counts=collections.Counter()
    for j in jobs:
        k=candidate_key(j)
        if k is None:continue
        if j.get("source_id")==API_SOURCE:index[k].append(j)
        elif j.get("source_id")=="alio_csv":csv_counts[k]+=1
    total=0;exact=0
    for j in jobs:
        if j.get("source_id")!="alio_csv":continue
        j.pop("alio_candidate",None)
        k=candidate_key(j)
        matches=index.get(k,[])
        if len(matches)!=1 or csv_counts[k]!=1 or j.get("source_collision"):continue
        m=matches[0]
        if m.get("source_collision") or any(j.get(f) and m.get(f) and j[f]!=m[f] for f in ("start","registered_date")):continue
        missing=[f for f in FIELDS if not known(j.get(f)) and known(m.get(f))]
        if not missing:continue
        shared=False
        for u in (j.get("url"),j.get("application_url"),j.get("evidence")):
            if u and detail_identity(u)==m["id"]:shared=True
        # Candidate suggestions never replace canonical fields or hide source rows.
        j["alio_candidate"]={"job_id":m["id"],"url":m["url"],"basis":"same_official_listing_id" if shared else "unique_exact_company_title_deadline","available_fields":missing}
        total+=1;exact+=int(shared)
    return total,exact

def coverage(jobs):
    return {k:sum(known(j.get(k)) for j in jobs) for k in FIELDS}

def run(d,previous,key,now,limit=MAX_REQUESTS,fetch=read_https):
    ids={j["id"] for j in d["jobs"]};restore(d,previous)
    before=coverage(d["jobs"])
    today=now.date().isoformat()
    rows=[j for j in d["jobs"] if j.get("source_id")==API_SOURCE and re.fullmatch(r"alio:[0-9]+",j["id"])]
    # Unverified, still-open records first; then older records. Refresh verified rows after 7 days.
    def due(j):
        stamp=j.get("alio_detail",{}).get("verified_at")
        if not stamp:return True
        try:return now-dt.datetime.fromisoformat(stamp)>=dt.timedelta(days=7)
        except ValueError:return True
    rows=sorted((j for j in rows if due(j)),key=lambda j:(0 if j.get("deadline","")>=today else 1,0 if not j.get("alio_detail") else 1,-sum(not known(j.get(k)) for k in FIELDS),j["id"]))
    targets=rows[:max(0,min(limit,MAX_REQUESTS))] if key else []
    def one(j):
        try:
            raw=fetch(ENDPOINT,{"serviceKey":key,"resultType":"json","sn":j["id"].split(":")[1]})
            new,filled=enrich(j,raw,now,key)
            return j["id"],new,filled,None
        except Exception as e:return j["id"],None,[],type(e).__name__
    results={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for jid,new,filled,error in pool.map(one,targets):results[jid]=(new,filled,error)
    count=collections.Counter();errors=collections.Counter()
    for i,j in enumerate(d["jobs"]):
        if j["id"] not in results:continue
        new,filled,error=results[j["id"]]
        if error:errors[error]+=1
        else:d["jobs"][i]=new;count.update(filled)
    candidate_count,exact=candidates(d["jobs"])
    after=coverage(d["jobs"])
    assert {j["id"] for j in d["jobs"]}==ids
    assert all(after[k]>=before[k] for k in FIELDS)
    summary={"attempted":len(targets),"verified":len(targets)-sum(errors.values()),"errors":dict(errors),"filled_fields":dict(count),"before":before,"after":after,"total_jobs":len(d["jobs"]),"detail_records":sum(bool(j.get("alio_detail")) for j in d["jobs"]),"attachment_records":sum(bool(j.get("alio_detail",{}).get("attachments")) for j in d["jobs"]),"stage_records":sum(bool(j.get("alio_detail",{}).get("stages")) for j in d["jobs"]),"csv_candidates":candidate_count,"csv_shared_id_candidates":exact,"checked_at":now.isoformat(),"source":CATALOG}
    d["alio_detail_summary"]=summary
    print("ALIO DETAIL",json.dumps(summary,ensure_ascii=False))
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--previous");p.add_argument("--limit",type=int,default=MAX_REQUESTS);p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_bytes());previous=json.loads(pathlib.Path(a.previous).read_bytes()) if a.previous else d
    run(d,previous,os.getenv("ALIO_API_KEY","").strip(),dt.datetime.now(KST),a.limit)
    if a.require_success and not d["alio_detail_summary"]["verified"]:raise SystemExit("ALIO detail verification failed")
    atomic_write(path,d)
if __name__=="__main__":main()
