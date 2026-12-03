"""Approved Work24 API adapters. No scraping, unapproved redistribution or private data."""
import argparse, datetime as dt, json, os, pathlib, re, time
import urllib.parse, urllib.request, xml.etree.ElementTree as ET
from scripts.collect import KST, atomic_write
from scripts.database import safe_url
from scripts.public_jobs import apply, date, val

ROOT="https://www.work24.go.kr/cm/openApi/call/wk/"
GENERAL="work24_general"
OPEN="work24_open"
SPECS={
 GENERAL:("callOpenApiSvcInfo210L01.do","wantedRoot","wanted",
          ({"coTp":"01"},{"coTp":"05"},{"coTp":"09"},{"salTp":"Y","minPay":"5000","maxPay":"99999"})),
 OPEN:("callOpenApiSvcInfo210L21.do","dhsOpenEmpInfoList","dhsOpenEmpInfo",
       ({"coClcd":"10|40|50"},)),
}
PAGE_SIZE=100
MAX_PAGES=3
def parse_xml(payload,kind):
    if len(payload)>8_000_000 or re.search(br"<!\s*(DOCTYPE|ENTITY)",payload,re.I):
        raise ValueError("unsafe or oversized XML")
    root=ET.fromstring(payload)
    _,tag,rowtag,_=SPECS[kind]
    if root.tag!=tag:raise ValueError("unexpected API response")
    total=root.findtext("total")
    if total is None or not total.isdigit():raise ValueError("missing result count")
    rows=[{e.tag:(e.text or "").strip() for e in row} for row in root.findall(rowtag)]
    if int(total)>0 and not rows:raise ValueError("empty page with positive count")
    return rows,int(total)

def request(key,kind,params,page):
    endpoint=SPECS[kind][0]
    query=urllib.parse.urlencode({"authKey":key,"callTp":"L","returnType":"XML",
                                  "startPage":page,"display":PAGE_SIZE,**params})
    req=urllib.request.Request(ROOT+endpoint+"?"+query,headers={"Accept":"application/xml"})
    with urllib.request.urlopen(req,timeout=15) as response:raw=response.read(8_000_001)
    return parse_xml(raw,kind)

def date_or_unknown(s):
    if not s or s in ("채용시까지","상시채용","채용시","마감시까지","관계없음"):return ""
    return date(s)

def clean_link(s):
    if not s:return ""
    safe_url(s)
    return s

def pay_value(kind,s):
    # Only an explicitly single annual amount in ten-thousand won; no conversion of monthly/hourly pay.
    if kind!="연봉":return None
    m=re.fullmatch(r"(?:\(연봉\)\s*|연봉\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)\s*만원",s)
    if not m:return None
    x=float(m.group(1).replace(",",""))
    return x if 0<x<100000 else None

def normalize(r,kind,now):
    opened=kind==OPEN
    ident=val(r,"empSeqno" if opened else "wantedAuthNo")
    company=val(r,"empBusiNm" if opened else "company")
    title=val(r,"empWantedTitle" if opened else "title")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",ident) or not company or not title:raise ValueError("missing identity")
    url=clean_link(val(r,"empWantedHomepgDetail","empWantedMobileUrl") if opened else val(r,"wantedInfoUrl","wantedMobileInfoUrl"))
    if not url:raise ValueError("missing recruitment link")
    if not opened:
        host=urllib.parse.urlsplit(url).hostname.lower()
        if not (host=="work24.go.kr" or host.endswith(".work24.go.kr") or host=="work.go.kr" or host.endswith(".work.go.kr")):raise ValueError("unexpected general listing host")
    start=date_or_unknown(val(r,"empWantedStdt")) if opened else ""
    deadline=date_or_unknown(val(r,"empWantedEndt" if opened else "closeDt"))
    registered=date_or_unknown(val(r,"regDt")) if not opened else ""
    if start and deadline and start>deadline:raise ValueError("reversed dates")
    ctype=val(r,"coClcdNm")
    salary=val(r,"sal")
    stype=val(r,"salTpNm")
    employment=val(r,"empWantedTypeNm")
    if not opened:
        employment={"4":"파견근로","10":"기간의 정함이 없는 근로계약","11":"기간의 정함이 없는 근로계약(시간제)","20":"기간의 정함이 있는 근로계약","21":"기간의 정함이 있는 근로계약(시간제)"}.get(val(r,"empTpCd"),"")
    career=val(r,"career")
    education=" ~ ".join(dict.fromkeys(x for x in (val(r,"minEdubg"),val(r,"maxEdubg")) if x))
    return {"id":kind+":"+ident,"company":company,"title":title,"url":url,"source_id":kind,
            "source":"고용24 공채속보 API" if opened else "고용24 일반채용 API","collection_method":"api",
            "company_type":ctype,"public_sector":ctype in ("공기업","공공기관"),
            "private_sector":ctype in ("대기업","중견기업","외국계기업"),
            "region":val(r,"region"),"employment":" · ".join(x for x in (employment,career) if x),
            "salary":(" ".join(x for x in (stype,salary) if x) or "연봉 미확인"),
            "pay":pay_value(stype,salary),"start":start,"deadline":deadline,"registered_date":registered,
            "deadline_text":val(r,"empWantedEndt" if opened else "closeDt"),"education":education,
            "career_type":career,"industry":val(r,"indTpNm"),"description":val(r,"indTpNm"),
            "verified_at":now.date().isoformat(),"last_seen_at":now.isoformat()}

def collect_pages(key,kind,now,fetch=request):
    jobs={};reported=0
    for params in SPECS[kind][3]:
        for page in range(1,MAX_PAGES+1):
            rows,total=fetch(key,kind,params,page)
            if page==1:reported+=total
            for r in rows:
                j=normalize(r,kind,now);jobs[j["id"]]=j
            if len(rows)<PAGE_SIZE or page*PAGE_SIZE>=total:break
            if fetch is request:time.sleep(.25)
    return list(jobs.values()),reported

def run(d,now,env=None,fetch=request):
    env=os.environ if env is None else env
    for kind,prefix in ((GENERAL,"WORK24_JOBS"),(OPEN,"WORK24_OPEN")):
        key=env.get(prefix+"_API_KEY","").strip()
        allowed=env.get(prefix+"_REDISTRIBUTION_ALLOWED")=="true"
        apply(d,kind,now,lambda:collect_pages(key,kind,now,fetch),bool(key and allowed))
        info=d["collection"]["sources"][kind]
        if not key or not allowed:
            info["configuration"]="인증키 또는 공개 이용 허가 미설정"
            info["status"]="건너뜀: 인증키 또는 공개 이용 허가 미설정"
        print(kind,info["status"],"fetched",info.get("fetched_count"),"retained",info.get("job_count"),"error",info.get("error_type"))
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"))
    atomic_write(path,run(d,dt.datetime.now(KST)))
if __name__=="__main__":main()
