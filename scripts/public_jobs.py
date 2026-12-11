"""Official JOB-ALIO API and public CSV export; never use third-party keys."""
import argparse, csv, datetime as dt, hashlib, io, json, os, pathlib, re, time
import urllib.parse, urllib.request
from scripts.collect import KST, atomic_write
from scripts.database import safe_url
from scripts.transport_retry import once

API="https://apis.data.go.kr/1051000/recruitment/list"
LIST="https://job.alio.go.kr/recruit.do"
CATALOG="https://www.data.go.kr/data/15125273/openapi.do"
CSV_CATALOG="https://www.data.go.kr/data/15050508/fileData.do"
API_SOURCE="alio_jobs"
CSV_SOURCE="alio_csv"
PAGE_SIZE=100
MAX_PAGES=25
def val(r,*keys):
    for k in keys:
        v=r.get(k)
        if isinstance(v,list):v=", ".join(str(x) for x in v)
        if v is not None and str(v).strip() not in ("",".","-","None"):return str(v).strip()
    return ""
def date(s):
    if not s:return ""
    x=re.sub(r"[^0-9]","",s)
    if len(x)==6:x="20"+x
    if len(x)!=8:raise ValueError("bad date")
    return dt.date(int(x[:4]),int(x[4:6]),int(x[6:])).isoformat()
def url_or_blank(s):
    if not s:return ""
    try:safe_url(s);return s
    except ValueError:return ""
def normalize(r,now,kind):
    api=kind==API_SOURCE
    name=val(r,"instNm","기관명","기관","공공기관명")
    title=val(r,"recrutPbancTtl","채용제목","채용공고명","채용공고 제목","공고명","제목")
    if not name or not title:raise ValueError("missing identity")
    start=date(val(r,"pbancBgngYmd","접수시작일","공고시작일","채용시작일","공고 시작일","접수 시작일"))
    end=date(val(r,"pbancEndYmd","마감일","접수마감일","채용마감일","공고종료일","접수 종료일","공고 종료일"))
    registered=date(val(r,"등록일","공고일","등록일자"))
    if start and end and start>end:raise ValueError("reversed dates")
    sn=val(r,"recrutPblntSn","채용공시일련번호","채용공고일련번호")
    if api and not sn:raise ValueError("missing API id")
    if sn and not re.fullmatch(r"[0-9]+",sn):raise ValueError("bad source id")
    raw_url=url_or_blank(val(r,"srcUrl","공고URL","공고 URL","원문URL","채용공고URL","채용공고 URL","홈페이지","원문 링크"))
    if api:
        official="https://job.alio.go.kr/recruitview.do?idx="+sn
        ident="alio:"+sn
    else:
        # CSV row numbers are not persistent IDs. No fake detail URL.
        official=LIST
        ident="alio-csv:"+hashlib.sha256((name+"|"+title+"|"+(registered or start or end)).encode()).hexdigest()[:32]
    ncs=val(r,"ncsCdNmLst","표준직무(NCS)","NCS","직무분야","표준직무","채용분야")
    hire=val(r,"hireTypeNmLst","고용형태")
    career=val(r,"recrutSeNm","채용구분")
    typ=val(r,"instTypeNm","instTypeNmLst","기관유형","기관구분")
    edu=val(r,"acbgCondNmLst","acbgNmLst","학력정보","학력조건","학력")
    count=val(r,"recrutNope","채용인원","모집인원")
    qual=val(r,"aplyQlfcCn","응시자격","지원자격","자격조건")
    pref=val(r,"prefCondCn","우대조건","우대사항")
    steps=val(r,"scrnprcdrMthdExpln","전형절차","전형단계")
    return {"id":ident,"company":name,"title":title,"url":official,"evidence":raw_url or (CATALOG if api else CSV_CATALOG),
            "source":"잡알리오 공식 API" if api else "잡알리오 공개 CSV","source_id":kind,"collection_method":"api" if api else "feed",
            "public_sector":True,"institution_type":typ,"ncs":ncs,"education":edu,"career_type":career,
            "recruit_count":count,"qualifications":qual,"preferred":pref,"selection_steps":steps,
            "application_url":raw_url,"region":val(r,"workRgnNmLst","근무지","근무지역"),
            "employment":" · ".join(x for x in (hire,career) if x),"start":start,"deadline":end,
            "registered_date":registered,"source_status":val(r,"상태","공고상태","ongoingYn"),"pay":None,"salary":"연봉 미확인",
            "description":ncs,"verified_at":now.date().isoformat(),"last_seen_at":now.isoformat()}

def unpack(d):
    if not isinstance(d,dict) or "OpenAPI_ServiceResponse" in d:raise ValueError("API error envelope")
    box=d.get("response",d)
    head=box.get("header",{})
    if head and str(head.get("resultCode","00")) not in ("0","00","0000"):raise ValueError("API error code")
    body=box.get("body",box)
    if "result" in body:rows=body["result"]
    elif "items" in body:
        rows=body["items"]
        if isinstance(rows,dict):rows=rows.get("item",[])
    else:raise ValueError("unknown API structure")
    if rows in (None,""):rows=[]
    if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list) or any(not isinstance(x,dict) for x in rows):raise ValueError("bad API rows")
    total=body.get("totalCount")
    return rows,int(total) if total is not None else None

def request(key,page):
    q=urllib.parse.urlencode({"serviceKey":key,"resultType":"json","pageNo":page,"numOfRows":PAGE_SIZE,"ongoingYn":"Y"})
    req=urllib.request.Request(API+"?"+q,headers={"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as f:
        raw=f.read(12_000_001)
    if len(raw)>12_000_000:raise ValueError("response too large")
    return unpack(json.loads(raw))

def api_jobs(key,now,fetch=request):
    jobs={};total=None
    for page in range(1,MAX_PAGES+1):
        rows,total=once(lambda:fetch(key,page)) if fetch is request and page==1 else fetch(key,page)
        for row in rows:
            j=normalize(row,now,API_SOURCE)
            jobs[j["id"]]=j
        if not rows or len(rows)<PAGE_SIZE or (total is not None and page*PAGE_SIZE>=total):break
        if fetch is request:time.sleep(.25)
    return list(jobs.values()),total

def csv_jobs(path,now):
    raw=pathlib.Path(path).read_bytes()
    if not raw or len(raw)>25_000_000:raise ValueError("invalid CSV size")
    for enc in ("utf-8-sig","cp949"):
        try:s=raw.decode(enc);break
        except UnicodeDecodeError:continue
    else:raise ValueError("CSV encoding")
    rows=list(csv.DictReader(io.StringIO(s)))
    if not rows:raise ValueError("empty CSV")
    jobs={}
    for row in rows:
        row={str(k).strip():v for k,v in row.items() if k is not None}
        j=normalize(row,now,CSV_SOURCE)
        jid=j["id"]
        if jid not in jobs:
            jobs[jid]=j
            continue
        # The export has no source listing ID. Keep conflicting variants instead of last-row-wins.
        fields=("deadline","start","source_status","region","employment","education","recruit_count")
        signature=lambda row:tuple(str(row.get(k) or "") for k in fields)
        if signature(j)==signature(jobs[jid]):continue
        variant=jid+":variant:"+hashlib.sha256(json.dumps(signature(j),ensure_ascii=False).encode()).hexdigest()[:16]
        jobs[jid]["source_collision"]=True
        j["id"]=variant;j["source_collision"]=True
        jobs[variant]=j
    return list(jobs.values()),len(rows)

def apply(d,sid,now,loader,enabled=True):
    st=d.setdefault("collection",{});info=st.setdefault("sources",{}).setdefault(sid,{})
    info["configuration"]="설정 확인" if enabled else "인증키 미설정"
    info["configuration_checked_at"]=now.isoformat()
    info["last_attempt_at"]=st["attempted_at"]=now.isoformat()
    info["job_count"]=sum(j.get("source_id")==sid and j.get("collection_method") in ("api","feed") for j in d["jobs"])
    if not enabled:
        info.update(status="건너뜀: 인증키 미설정",fetched_count=None)
        info.pop("error_type",None)
        return
    try:
        jobs,total=loader()
        if not jobs and total not in (0,None):raise ValueError("missing rows")
    except Exception as exc:
        info.update(status="수집 실패 · 이전 데이터 유지",error_type=type(exc).__name__,fetched_count=None)
        return
    merged={j["id"]:j for j in d["jobs"]}
    merged.update({j["id"]:j for j in jobs})
    d["jobs"]=list(merged.values())
    d["updated_at"]=now.isoformat()
    info.update(status="수집 성공 (공개 자료)",last_success_at=now.isoformat(),fetched_count=len(jobs),
                source_reported_total=total,job_count=sum(j.get("source_id")==sid and j.get("collection_method") in ("api","feed") for j in d["jobs"]))
    info.pop("error_type",None)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",default="data/jobs.json")
    p.add_argument("--csv",default="/tmp/alio.csv")
    p.add_argument("--check-only",action="store_true")
    a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"));now=dt.datetime.now(KST)
    key=os.getenv("ALIO_API_KEY","").strip()
    if a.check_only:
        for sid,enabled in ((API_SOURCE,bool(key)),(CSV_SOURCE,True)):
            info=d.setdefault("collection",{}).setdefault("sources",{}).setdefault(sid,{})
            info["configuration"]="설정 확인" if enabled else "인증키 미설정"
            info["configuration_checked_at"]=now.isoformat()
            info.setdefault("status","수집 실행 이력 없음" if enabled else "미연동")
    else:
        apply(d,API_SOURCE,now,lambda:api_jobs(key,now),bool(key))
        apply(d,CSV_SOURCE,now,lambda:csv_jobs(a.csv,now))
        infos=d["collection"]["sources"]
        d["status"]="잡알리오 API: "+infos[API_SOURCE]["status"]+" / CSV: "+infos[CSV_SOURCE]["status"]
    atomic_write(path,d)
    for sid in (API_SOURCE,CSV_SOURCE):
        i=d["collection"]["sources"][sid]
        print(sid, i["status"], "fetched", i.get("fetched_count"), "retained",i.get("job_count"), "error",i.get("error_type"))
if __name__=="__main__":main()
