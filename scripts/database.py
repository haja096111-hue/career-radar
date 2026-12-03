"""Versioned public recruitment database; JSON is canonical, SQLite is derived.

No fuzzy employer merging, no fabricated verification dates, no private data.
"""
import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import pathlib
import re
import sqlite3
import unicodedata
from urllib.parse import urlsplit
from scripts.collect import KST, atomic_write

SCHEMA_VERSION = "1.4"
FIELDS = ("company", "title", "region", "start", "deadline", "deadline_time", "employment", "salary", "pay", "description", "url", "evidence", "institution_type", "ncs", "education", "career_type", "recruit_count", "qualifications", "preferred", "selection_steps", "registered_date", "application_url", "source_status", "company_type", "industry", "deadline_text", "source_collision")
SOURCES = {
    "saramin": "사람인", "alio_jobs": "잡알리오 API", "alio_csv": "잡알리오 공개 CSV", "cleaneye": "클린아이 잡플러스", "work24": "고용24", "work24_general":"고용24 일반채용 API", "work24_open":"고용24 공채속보 API",
    "jobkorea": "잡코리아", "incruit": "인크루트", "jasoseol": "자소설닷컴",
    "wanted": "원티드", "dart": "DART", "alio": "ALIO", "manual": "수동 등록",
}
HOSTS = {"saramin.co.kr":"saramin","job.alio.go.kr":"alio_jobs","work24.go.kr":"work24",
         "jobkorea.co.kr":"jobkorea","incruit.com":"incruit","jasoseol.com":"jasoseol",
         "wanted.co.kr":"wanted","dart.fss.or.kr":"dart","alio.go.kr":"alio"}
def digest(prefix, value):
    return prefix+":"+hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]

def norm(name):
    return " ".join(unicodedata.normalize("NFKC",name).split())

def safe_url(url):
    if not isinstance(url,str) or not url or any(ord(c)<32 for c in url):
        raise ValueError("invalid URL")
    p=urlsplit(url)
    if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:
        raise ValueError("invalid URL")
    # Do not publish common credential-bearing URLs.
    if re.search(r"(?:^|[&;])(?:access[-_]?key|service[-_]?key|api[-_]?key|auth[-_]?key|token|authorization|password|secret)=",p.query,re.I):
        raise ValueError("credential parameter prohibited")
    return p

def origin(url):
    host=safe_url(url).hostname.lower().rstrip(".")
    for suffix,src in HOSTS.items():
        if host==suffix or host.endswith("."+suffix):
            return src
    return "web:"+host

def date_value(v):
    if v in (None,""): return None
    if not isinstance(v,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):
        raise ValueError("invalid date")
    return dt.date.fromisoformat(v)

def stamp_value(v):
    if v in (None,""):return None
    if not isinstance(v,str):raise ValueError("invalid timestamp")
    t=dt.datetime.fromisoformat(v)
    if t.tzinfo is None:raise ValueError("timestamp must include timezone")
    return t

def validate_job(j):
    for k in ("id","company","title","source"):
        if not isinstance(j.get(k),str) or not j[k].strip():
            raise ValueError("missing job field: "+k)
    safe_url(j.get("url"))
    if j.get("evidence"):safe_url(j["evidence"])
    start,end=date_value(j.get("start")),date_value(j.get("deadline"))
    date_value(j.get("verified_at"))
    registered=date_value(j.get("registered_date"))
    if registered and end and registered>end:raise ValueError("registration after deadline")
    if start and end and start>end:raise ValueError("reversed dates")
    if j.get("deadline_time"):
        if not end or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",j["deadline_time"]):
            raise ValueError("invalid deadline time")
    pay=j.get("pay")
    if pay is not None and (isinstance(pay,bool) or not isinstance(pay,(int,float)) or not math.isfinite(pay) or pay<=0):
        raise ValueError("invalid verified pay")
    for k in ("first_seen_at","last_seen_at"):
        stamp_value(j.get(k))
    if j.get("collection_method") not in ("manual","api","feed"):
        raise ValueError("invalid collection method")
    if j["collection_method"]!="manual" and not j.get("source_id"):
        raise ValueError("missing automated source ID")

def fingerprint(j):
    return {k:j.get(k) for k in FIELDS}

def migrate(current, previous, now):
    """Merge snapshots without deleting absent records; preserve historical source IDs."""
    current,previous=copy.deepcopy(current),copy.deepcopy(previous)
    if not isinstance(current.get("jobs"),list) or not isinstance(previous.get("jobs"),list):
        raise ValueError("jobs must be an array")
    old={j["id"]:j for j in previous["jobs"]}
    incoming={}
    for j in current["jobs"]:
        if j["id"] in incoming:raise ValueError("duplicate job ID")
        incoming[j["id"]]=j
    if len(old)!=len(previous["jobs"]):raise ValueError("duplicate historical job ID")
    db=copy.deepcopy(previous.get("database") or {})
    companies={j["id"]:j for j in db.get("companies",[])}
    sources={j["id"]:j for j in db.get("sources",[])}
    changes=db.get("changes",[])
    runs=db.get("runs",[])
    change_ids={x["id"] for x in changes}
    run_ids={x["id"] for x in runs}
    for sid,name in SOURCES.items():
        sources.setdefault(sid,{"id":sid,"name":name,"kind":"manual" if sid=="manual" else "service"})
    result=[]
    for jid,j in {**old,**incoming}.items():
        j=copy.deepcopy(j)
        before=old.get(jid,{})
        j.setdefault("collection_method","api" if j.get("source")=="사람인" else "manual")
        validate_job(j)
        # Keep legacy IDs to preserve browser bookmarks; new IDs are source scoped.
        cname=norm(j["company"])
        cid=digest("company",cname)
        existing=companies.get(cid)
        if existing and existing["identity_key"]!=cname:raise ValueError("company ID collision")
        companies[cid]={"id":cid,"name":cname,"identity_key":cname,"identity_status":"name_only",
                        "aliases":sorted(set((existing or {}).get("aliases",[])+[j["company"]]))}
        j["company_id"]=cid
        j["source_id"]=j.get("source_id") or origin(j["url"])
        refs=[]
        for relation,url in (("listing",j["url"]),("evidence",j.get("evidence"))):
            if not url:continue
            sid=origin(url)
            sources.setdefault(sid,{"id":sid,"name":SOURCES.get(sid,urlsplit(url).hostname),"kind":"web"})
            refs.append({"source_id":sid,"url":url,"relation":relation})
        sid=j["source_id"]
        sources.setdefault(sid,{"id":sid,"name":SOURCES.get(sid,sid),"kind":"service"})
        j["source_refs"]=refs
        # Historical manual date has day precision; migration is not re-verification.
        j["first_seen_at"]=before.get("first_seen_at") or j.get("first_seen_at") or j.get("last_seen_at")
        j["first_seen_date"]=before.get("first_seen_date") or j.get("first_seen_date") or (j["first_seen_at"][:10] if j["first_seen_at"] else j.get("verified_at"))
        j["last_confirmed_date"]=j.get("verified_at") or before.get("last_confirmed_date")
        j["last_seen_at"]=j.get("last_seen_at") or before.get("last_seen_at")
        if not j["first_seen_date"] and j["last_seen_at"]:j["first_seen_date"]=j["last_seen_at"][:10]
        j["recorded_at"]=before.get("recorded_at") or now.isoformat()
        if before and before.get("company_id"):
            a,b=fingerprint(before),fingerprint(j)
            delta={k:{"before":a[k],"after":b[k]} for k in FIELDS if a[k]!=b[k]}
            if delta:
                observed=j.get("last_seen_at") or now.isoformat()
                event={"job_id":jid,"kind":"updated","observed_at":observed,"fields":delta}
                event["id"]=digest("change",json.dumps(event,ensure_ascii=False,sort_keys=True))
                if event["id"] not in change_ids:changes.append(event);change_ids.add(event["id"])
        else:
            event={"job_id":jid,"kind":"imported" if before else "created","observed_at":j.get("last_seen_at") or now.isoformat(),"fields":{}}
            event["id"]=digest("change",json.dumps(event,ensure_ascii=False,sort_keys=True))
            if event["id"] not in change_ids:changes.append(event);change_ids.add(event["id"])
        result.append(j)
    # The collection status is an observation, not evidence that a listing is still open.
    for sid,info in (current.get("collection",{}).get("sources") or {}).items():
        attempt=info.get("last_attempt_at")
        if not attempt:continue
        stamp_value(attempt)
        status=str(info.get("status",""))
        outcome="success" if status.startswith("수집 성공") else "skipped" if status.startswith("건너뜀") else "failure" if "실패" in status else "unknown"
        run={"id":digest("run",sid+"|"+attempt),"source_id":sid,"attempted_at":attempt,
             "outcome":outcome,"status":status,"fetched_count":info.get("fetched_count") if outcome=="success" else None,
             "retained_count":info.get("job_count"),"error_type":info.get("error_type") if outcome=="failure" else None}
        sources.setdefault(sid,{"id":sid,"name":SOURCES.get(sid,sid),"kind":"service"})
        if run["id"] not in run_ids:runs.append(run);run_ids.add(run["id"])
    current["jobs"]=sorted(result,key=lambda j:j["id"])
    current["schema_version"]=SCHEMA_VERSION
    current["database"]={"companies":sorted(companies.values(),key=lambda j:j["id"]),
        "sources":sorted(sources.values(),key=lambda j:j["id"]),"changes":changes,"runs":runs,
        "identity_policy":"Exact normalized display name only; legal entity identity not verified.",
        "history_policy":"Preserve all observed records; absent from search is not closed."}
    validate(current)
    return current

def validate(d):
    if d.get("schema_version")!=SCHEMA_VERSION:raise ValueError("wrong schema version")
    db=d["database"]
    def ids(rows):
        values=[x["id"] for x in rows]
        if len(values)!=len(set(values)):raise ValueError("duplicate primary key")
        return set(values)
    company_ids,source_ids,job_ids=ids(db["companies"]),ids(db["sources"]),ids(d["jobs"])
    ids(db["changes"]);ids(db["runs"])
    for j in d["jobs"]:
        validate_job(j)
        if j["company_id"] not in company_ids or j["source_id"] not in source_ids:raise ValueError("broken job reference")
        date_value(j.get("first_seen_date"));date_value(j.get("last_confirmed_date"))
        stamp_value(j.get("recorded_at"))
        for r in j["source_refs"]:
            if r["source_id"] not in source_ids or r["relation"] not in ("listing","evidence"):raise ValueError("broken source reference")
            safe_url(r["url"])
    for c in db["changes"]:
        if c["job_id"] not in job_ids:raise ValueError("orphan change")
        stamp_value(c["observed_at"])
    for r in db["runs"]:
        if r["source_id"] not in source_ids:raise ValueError("orphan run")
        stamp_value(r["attempted_at"])
    return True

def build_sqlite(d,path):
    validate(d)
    path=pathlib.Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    conn=sqlite3.connect(temp)
    try:
        conn.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE companies(id TEXT PRIMARY KEY,name TEXT NOT NULL,identity_status TEXT NOT NULL,record_json TEXT NOT NULL);
        CREATE TABLE sources(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL);
        CREATE TABLE jobs(id TEXT PRIMARY KEY,company_id TEXT NOT NULL REFERENCES companies(id),source_id TEXT NOT NULL REFERENCES sources(id),title TEXT NOT NULL,start TEXT,deadline TEXT,region TEXT,pay REAL,method TEXT NOT NULL,record_json TEXT NOT NULL);
        CREATE TABLE job_sources(job_id TEXT REFERENCES jobs(id),source_id TEXT REFERENCES sources(id),relation TEXT,url TEXT,PRIMARY KEY(job_id,relation,url));
        CREATE TABLE collection_runs(id TEXT PRIMARY KEY,source_id TEXT REFERENCES sources(id),attempted_at TEXT,outcome TEXT,record_json TEXT);
        CREATE TABLE changes(id TEXT PRIMARY KEY,job_id TEXT REFERENCES jobs(id),observed_at TEXT,kind TEXT,record_json TEXT);
        CREATE INDEX jobs_deadline ON jobs(deadline);
        CREATE INDEX jobs_company ON jobs(company_id);
        CREATE INDEX jobs_source ON jobs(source_id);
        CREATE INDEX runs_time ON collection_runs(attempted_at);
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
        """)
        dump=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
        db=d["database"]
        conn.executemany("INSERT INTO companies VALUES(?,?,?,?)",[(x["id"],x["name"],x["identity_status"],dump(x)) for x in db["companies"]])
        conn.executemany("INSERT INTO sources VALUES(?,?,?)",[(x["id"],x["name"],x["kind"]) for x in db["sources"]])
        conn.executemany("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)",[(x["id"],x["company_id"],x["source_id"],x["title"],x.get("start") or None,x.get("deadline") or None,x.get("region"),x.get("pay"),x["collection_method"],dump(x)) for x in d["jobs"]])
        conn.executemany("INSERT INTO job_sources VALUES(?,?,?,?)",[(j["id"],x["source_id"],x["relation"],x["url"]) for j in d["jobs"] for x in j["source_refs"]])
        conn.executemany("INSERT INTO collection_runs VALUES(?,?,?,?,?)",[(x["id"],x["source_id"],x["attempted_at"],x["outcome"],dump(x)) for x in db["runs"]])
        conn.executemany("INSERT INTO changes VALUES(?,?,?,?,?)",[(x["id"],x["job_id"],x["observed_at"],x["kind"],dump(x)) for x in db["changes"]])
        conn.execute("INSERT INTO metadata VALUES(?,?)",("schema_version",SCHEMA_VERSION))
        if conn.execute("PRAGMA foreign_key_check").fetchall():raise ValueError("SQLite FK failure")
        if conn.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise ValueError("SQLite integrity failure")
        conn.commit()
    finally:conn.close()
    temp.replace(path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",default="data/jobs.json")
    p.add_argument("--previous")
    p.add_argument("--sqlite")
    p.add_argument("--validate-only",action="store_true")
    a=p.parse_args()
    path=pathlib.Path(a.data)
    current=json.loads(path.read_text(encoding="utf-8"))
    if a.validate_only:
        validate(current);out=current
    else:
        previous=json.loads(pathlib.Path(a.previous).read_text(encoding="utf-8")) if a.previous else current
        out=migrate(current,previous,dt.datetime.now(KST))
        atomic_write(path,out)
    if a.sqlite:build_sqlite(out,a.sqlite)
    print("DB PASS: jobs=%d companies=%d sources=%d runs=%d changes=%d"%(len(out["jobs"]),len(out["database"]["companies"]),len(out["database"]["sources"]),len(out["database"]["runs"]),len(out["database"]["changes"])))

if __name__=="__main__":main()
