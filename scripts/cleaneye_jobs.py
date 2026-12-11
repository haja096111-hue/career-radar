"""Cleaneye official public recruitment, all 17 regions or retain previous data."""
import argparse, datetime as dt, json, os, pathlib, re, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from scripts.api_audit import read_https
from scripts.collect import KST, atomic_write
from scripts.database import safe_url, validate_job
from scripts.public_jobs import apply, date, val
from scripts.transport_retry import transient

REGIONS="https://apis.data.go.kr/B551982/openApiSidoCd3/openXmlSidoCd2"
JOBS="https://apis.data.go.kr/B551982/openApiEmployInfo/openXmlEmployInfo"
SOURCE="https://www.data.go.kr/data/15159757/openapi.do"
SEARCH="https://job.cleaneye.go.kr/user/ypRecruitment.do"

class AmbiguousEmptyResponse(ValueError):
    """Code 03 without explicit no-data evidence: retain prior records."""

def rows(raw, unpaged=False):
    if len(raw)>8_000_000 or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
        raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    code=(root.findtext(".//resultCode") or "").strip()
    items=root.findall(".//item")
    message=(root.findtext(".//resultMsg") or "").strip()
    no_data=bool(re.search(r"NO[_ ]?DATA|NODATA|데이터.{0,8}없|조회.{0,8}없|결과.{0,8}없",message,re.I))
    if root.tag=="response" and unpaged and code in ("3","03") and not items and no_data:
        print("CLEANEYE CONFIRMED EMPTY RESPONSE")
        return []
    if root.tag=="response" and unpaged and code in ("3","03") and not items:
        raise AmbiguousEmptyResponse("unconfirmed empty response")
    if root.tag!="response" or code not in ("0","00","0000"):
        print("CLEANEYE STATUS",code if re.fullmatch(r"[0-9]{1,4}",code) else "unknown","items",len(items))
        raise ValueError("unexpected API status")
    total=root.findtext(".//totalCount")
    if total is None or not total.strip().isdigit() or (int(total)!=len(items) and not (unpaged and int(total)==0 and items)):
        print("CLEANEYE SHAPE",json.dumps({"items":len(items),"total":int(total) if total and total.strip().isdigit() else None}))
        raise ValueError("incomplete result")
    if unpaged and int(total)==0 and items:print("CLEANEYE UNPAGED COUNT DISCREPANCY",len(items))
    return [{child.tag:(child.text or "").strip() for child in item} for item in items]

def region_codes(key,year,fetch=read_https):
    result=rows(fetch(REGIONS,{"serviceKey":key,"pageNo":1,"numOfRows":300,"type":"xml","ac_year":year}))
    codes={r.get("SIDO_CD",""):r.get("SIDO_NAME","") for r in result}
    if len(result)!=17 or len(codes)!=17 or not all(re.fullmatch(r"[0-9]{6}",c) and n for c,n in codes.items()):
        raise ValueError("incomplete regional catalog")
    return codes

def safe_date(s):
    try:return date(s)
    except (ValueError,TypeError):return ""

def normalize(r,code,now,keys=()):
    ident=val(r,"NO")
    company=val(r,"ENT_NAME")
    title=val(r,"ENT_TITLE")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",ident) or not company or not title:
        raise ValueError("missing posting identity")
    # SIDO_CD in the response has a different representation from the request catalog.
    # The request code is provenance, not a claim about actual work location.
    # NO is the documented unique posting number; deduplicate across query regions.
    url=val(r,"URL")
    try:
        p=safe_url(url)
        if p.scheme!="https" and p.scheme!="http":raise ValueError("bad link")
        if re.search(r"(?:^|[&;])key=",p.query,re.I) or any(k and k in url for k in keys):raise ValueError("credential link")
    except (ValueError,TypeError):
        url=""
    # Do not infer actual work location from the institution's regional code.
    rawtypes=[val(r,"EMPLOY_GB"),val(r,"JOB_TYPE"),val(r,"ENT_RECRUIT")]
    hire=" · ".join(dict.fromkeys(x for x in rawtypes if re.search("정규직|계약직|인턴|상용직|기간제|일용직|시간제|파견",x)))
    career=" · ".join(dict.fromkeys(x for x in rawtypes if re.search("신입|경력",x)))
    posted=safe_date(val(r,"PUB_DATE"))
    deadline=safe_date(val(r,"PUB_END_DATE"))
    j={"id":"cleaneye:"+ident,"company":company,"title":title,"url":url or SEARCH,
       "application_url":url,"evidence":SOURCE,"source":"클린아이 지방공공기관 채용 API","source_id":"cleaneye",
       "collection_method":"api","public_sector":True,"institution_type":" · ".join(x for x in (val(r,"ENT_GB"),val(r,"ENT_KIND")) if x),
       "region":val(r,"WORK_PLACE"),"employment":hire,"career_type":career,
       "recruit_count":val(r,"EMPLOY_NUM"),"description":val(r,"DUTY_DETAIL")[:4000],
       "qualifications":" · ".join(dict.fromkeys(x for x in (val(r,"ENT_LICENSE1"),val(r,"ENT_LICENSE2"),val(r,"ENT_LICENSE3"),val(r,"ENT_LICENSE4")) if x))[:2000],
       "preferred":val(r,"SPECIAL_ITEM")[:2000],"selection_steps":val(r,"JUDGE_METHOD")[:2000],
       "start":"","registered_date":posted,"deadline":deadline,
       "source_status":val(r,"STATUS"),"salary":val(r,"YEARINCOME") or "연봉 미확인","pay":None,
       "verified_at":now.date().isoformat(),"last_seen_at":now.isoformat()}
    if any(k and k in json.dumps(j,ensure_ascii=False) for k in keys):raise ValueError("credential in row")
    validate_job(j)
    return j

def collect(key,sido_key,now,fetch=read_https):
    try:codes=region_codes(sido_key,now.year,fetch)
    except Exception as exc:
        print("CLEANEYE REGION CATALOG ERROR",type(exc).__name__,str(exc) if type(exc) is ValueError and str(exc) in ("incomplete result","incomplete regional catalog","unexpected API status","unsafe XML") else "unclassified")
        raise
    def one(code):
        try:raw=rows(fetch(JOBS,{"serviceKey":key,"sidoCd":code,"type":"xml"}),unpaged=True)
        except Exception as exc:
            print("CLEANEYE REGION RESPONSE ERROR",code,type(exc).__name__,str(exc) if type(exc) is ValueError and str(exc) in ("incomplete result","unexpected API status","unsafe XML") else "unclassified")
            raise
        result={}
        mismatch=0
        for row in raw:
            raw_code=val(row,"SIDO_CD")
            if raw_code and raw_code!=code:
                mismatch+=1
            try:j=normalize(row,code,now,(key,sido_key))
            except ValueError as exc:
                print("CLEANEYE ROW ERROR",code,str(exc) if str(exc) in ("missing posting identity","region mismatch","credential in row","invalid URL","credential parameter prohibited","reversed dates","invalid date") else "unclassified",{"id_present":bool(row.get("NO")),"company_present":bool(row.get("ENT_NAME")),"title_present":bool(row.get("ENT_TITLE"))})
                raise
            if j["id"] in result and j!=result[j["id"]]:raise ValueError("conflicting posting ID")
            result[j["id"]]=j
        print("CLEANEYE REGION OK",code,len(raw),len(result),"region representation differences",mismatch)
        return code,len(raw),list(result.values())
    def attempt(code):
        for i in range(2):
            try:
                c,n,items=one(code)
                return c,{"status":"response_validated","fetched":n,"unique":len(items)},items
            except Exception as exc:
                failure=type(exc).__name__
                if not transient(exc):break
                if i==0 and fetch is read_https:time.sleep(1)
        return code,{"status":"failed","error_type":failure},[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(attempt,sorted(codes)))
    jobs={}
    conflicts=set()
    for _,_,items in results:
        for j in items:
            ident=j["id"]
            if ident in jobs and j!=jobs[ident]:conflicts.add(ident)
            jobs[ident]=j
    for ident in conflicts:jobs.pop(ident,None)
    print("CLEANEYE CROSS-REGION CONFLICTS",len(conflicts))
    if not jobs:raise ValueError("all regions empty")
    return list(jobs.values()),{code:info for code,info,_ in results}

def run(d,now,key,sido_key,fetch=read_https):
    coverage={}
    def loader():
        jobs,regions=collect(key,sido_key,now,fetch)
        coverage.update(regions)
        return jobs,sum(v.get("fetched",0) for v in regions.values())
    apply(d,"cleaneye",now,loader,bool(key and sido_key))
    info=d["collection"]["sources"]["cleaneye"]
    if coverage:
        info["regional_coverage"]=coverage
        info["regions_verified"]=sum(v["status"]=="response_validated" for v in coverage.values())
        info["regions_attempted"]=len(coverage)
        info["coverage_note"]="지역별 비페이지 응답 검증; 전체 건수는 원본 totalCount 불일치로 확정하지 않음"
        if info["regions_verified"]!=17:info["status"]="부분 수집 성공 · 실패 지역 이전 데이터 유지"
    print("CLEANEYE",json.dumps({k:info.get(k) for k in ("status","fetched_count","job_count","regions_verified","error_type")},ensure_ascii=False))
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"))
    run(d,dt.datetime.now(KST),os.getenv("CLEANEYE_API_KEY","").strip(),os.getenv("CLEANEYE_SIDO_API_KEY","").strip())
    info=d["collection"]["sources"]["cleaneye"]
    if a.require_success and (not info["status"].startswith(("수집 성공","부분 수집 성공")) or info.get("regions_attempted")!=17 or not info.get("regions_verified") or not info.get("fetched_count")):
        raise SystemExit("Cleaneye preflight incomplete; retained original data")
    atomic_write(path,d)
if __name__=="__main__":main()
