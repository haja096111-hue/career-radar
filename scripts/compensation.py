"""Public compensation records. No job pay inference from company averages."""
import argparse, datetime as dt, io, json, math, os, pathlib, re, sqlite3, urllib.parse, urllib.request, zipfile, xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from scripts.collect import KST, atomic_write
from scripts.database import digest, norm, safe_url
from scripts.monitor import legalkey

ALIO="https://alio.go.kr/statistics/employeeAvg.do"
LOCAL="https://www.data.go.kr/data/15169932/fileData.do"
DART="https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS002&apiId=2019011"
SOURCES={"alio":"ALIO 공공기관 보수","local":"행정안전부 지방출자출연기관","dart":"OpenDART 사업보고서","job":"채용공고 명시 급여"}
KINDS={"entry":"신입사원 초임","average":"직원 평균보수","local_average":"지방출자출연기관 평균임금","dart_segment":"공시 사업부문·성별 평균급여","job_annual":"채용공고 명시 연봉"}
def number(v):
    if v is None or isinstance(v,bool):return None
    s=str(v).strip().replace(",","")
    if not re.fullmatch(r"\d+(?:\.\d+)?",s):return None
    n=float(s)
    return n if math.isfinite(n) else None
def amount(v,unit):
    n=number(v)
    if n is None or n<=0:return None
    return round(n*{"원":1,"천원":1000,"만원":10000}[unit])
def record(source,name,year,kind,value,now,*,scope="",region="",url=None,basis="actual",components=None,source_unit="원",raw_value=None,staff=None,source_ref="",corp_code=None):
    if value is None:return None
    name=norm(name);scope=norm(scope);region=norm(region)
    identity=digest("pay-employer",source+"|"+(corp_code or name+"|"+region))
    rid=digest("pay",identity+"|"+str(year)+"|"+kind+"|"+scope+"|"+basis+"|"+source_ref)
    return {"id":rid,"employer_key":identity,"company":name,"year":int(year),"kind":kind,"amount_krw":value,
            "scope":scope,"region":region,"basis":basis,"source_id":source,"source_url":url or {"alio":ALIO,"local":LOCAL,"dart":DART}.get(source),
            "source_unit":source_unit,"raw_value":raw_value,"staff":staff,"components":components or {},
            "source_ref":source_ref,"corp_code":corp_code,"observed_at":now.isoformat(),"confidence":"official_disclosure" if source!="job" else "reported_listing","monitor_id":None}
def local_rows(path,now):
    import openpyxl
    w=openpyxl.load_workbook(path,read_only=True,data_only=True)
    out=[]
    try:
        for s in w:
            if not re.fullmatch(r"20\d\d",s.title):continue
            rows=s.values;header=next(rows);idx={str(v).strip():i for i,v in enumerate(header)}
            required={"기관명","설립지자체","기관유형","1인당 평균임금","직원수","기본급","급여성복리후생비","제수당","성과급"}
            if not required<=idx.keys():raise ValueError("unexpected local workbook headers")
            for row in rows:
                get=lambda k:row[idx[k]] if idx[k]<len(row) else None
                name=get("기관명");region=get("설립지자체")
                if not name or not region:continue
                raw=get("1인당 평균임금");v=amount(raw,"원")
                if v is None:continue
                parts={k:round(n) for k in ("기본급","급여성복리후생비","제수당","성과급") if (n:=number(get(k))) is not None}
                # These are total organizational amounts, not per-person compensation.
                r=record("local",str(name),int(s.title),"local_average",v,now,scope=str(get("기관유형") or ""),region=str(region),components={"organization_total_krw":parts},staff=number(get("직원수")),raw_value=raw)
                out.append(r)
    finally:w.close()
    if len(out)<100:raise ValueError("incomplete local data")
    return out


def alio_rows(path,now):
    import openpyxl
    w=openpyxl.load_workbook(path,read_only=True,data_only=True)
    out=[]
    try:
        for sheet in w:
            title=re.sub(r"\s+","",sheet.title)
            kind="entry" if "신입사원초임" in title else "average" if "직원평균보수" in title else None
            if not kind:continue
            # The official file incorrectly declares dimension A1:A1.
            if sheet.max_column==1:sheet.reset_dimensions()
            rows=sheet.iter_rows(max_col=18,values_only=True)
            unit_line=next(rows)
            if not any("천원" in str(x) for x in unit_line):raise ValueError("missing ALIO unit")
            headers=next(rows);idx={str(v).strip():i for i,v in enumerate(headers) if v is not None}
            if not {"기관명","기관유형","주무부처","항목"}<=idx.keys():raise ValueError("unexpected ALIO headers")
            years={int(k[:4]):i for k,i in idx.items() if re.fullmatch(r"20\d\d년",k)}
            if not years:raise ValueError("missing ALIO years")
            values=defaultdict(dict)
            for row in rows:
                name=row[idx["기관명"]];item=row[idx["항목"]]
                if not name or not item:continue
                scope=str(row[idx["구분"]] or "") if "구분" in idx else "일반정규직 신입 기준"
                if kind=="average" and re.sub(r"\s+","",scope)!="정규직(일반정규직)":continue
                parent=str(row[idx["상위기관"]] or "") if "상위기관" in idx else ""
                group=(str(name),scope,parent)
                item=str(item).strip()
                for y,i in years.items():
                    n=number(row[i])
                    if n is None:continue
                    key=group+(y,)
                    if item in values[key] and values[key][item]!=n:raise ValueError("conflicting ALIO item")
                    values[key][item]=n
            totals={"1인당평균보수액","평균보수액","1인당평균보수","평균보수","합계","신입사원초임","신입사원평균초임","신입사원초임합계","신입사원초임액","1인당평균임금"}
            part_names={"기본급","고정수당","실적수당","급여성복리후생비","성과상여금","(경영평가성과급)","기타","성과급"}
            for (name,scope,parent,y),items in values.items():
                total=[n for k,n in items.items() if re.sub(r"\s+","",k) in totals]
                if not total:continue
                if len(set(total))>1:raise ValueError("ambiguous ALIO total")
                n=total[0]
                v=amount(n,"천원")
                if v is None:continue
                parts={k:round(n*1000) for k,n in items.items() if re.sub(r"\s+","",k) in part_names}
                staff=next((n for k,n in items.items() if re.sub(r"\s+","",k) in ("상시종업원수","직원수","신입사원수")),None)
                # The public statistics page reports completed-year results; the current-year column
                # is not explicitly marked as budget in the workbook, so do not infer its basis.
                basis="actual" if y<now.year else "unspecified"
                r=record("alio",name,y,kind,v,now,scope=scope,basis=basis,components={"per_person_krw":parts},source_unit="천원",raw_value=n,staff=staff,source_ref=parent)
                out.append(r)
    finally:w.close()
    if sum(r["kind"]=="entry" for r in out)<100 or sum(r["kind"]=="average" for r in out)<100:raise ValueError("incomplete ALIO salary data")
    return out

def fetch_dart(endpoint,key,**params):
    q=urllib.parse.urlencode({"crtfc_key":key,**params})
    with urllib.request.urlopen("https://opendart.fss.or.kr/api/"+endpoint+"?"+q,timeout=12) as f:
        b=f.read(35_000_001)
    if len(b)>35_000_000:raise ValueError("response too large")
    return b

def dart_companies(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files=[x for x in z.infolist() if x.filename.lower().endswith(".xml")]
        if len(files)!=1 or files[0].file_size>100_000_000:raise ValueError("bad corp code zip")
        data=z.read(files[0])
    if re.search(br"<!\s*(DOCTYPE|ENTITY)",data,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(data)
    index=defaultdict(list)
    for r in root.findall("list"):
        n=r.findtext("corp_name") or "";code=r.findtext("corp_code") or "";stock=(r.findtext("stock_code") or "").strip()
        if n and re.fullmatch(r"\d{8}",code) and re.fullmatch(r"\d{6}",stock):index[legalkey(n)].append((n,code))
    return index
def dart_records(payload,code,year,now):
    if payload.get("status")=="013":return []
    if payload.get("status")!="000" or not isinstance(payload.get("list"),list):raise ValueError("DART response error")
    out=[]
    for x in payload["list"]:
        if x.get("corp_code")!=code:raise ValueError("DART company mismatch")
        # Annual business report only; no extrapolation or cross-segment aggregation.
        if not re.fullmatch(str(year)+r"-\d{2}-\d{2}",str(x.get("stlm_dt") or "")):continue
        name=x.get("corp_name");receipt=x.get("rcept_no");v=amount(x.get("jan_salary_am"),"원")
        if not name or not re.fullmatch(r"\d{14}",str(receipt)) or v is None:continue
        scope=" / ".join(str(x.get(k) or "미확인") for k in ("fo_bbm","sexdstn"))
        r=record("dart",name,year,"dart_segment",v,now,scope=scope,url="https://dart.fss.or.kr/dsaf001/main.do?rcpNo="+receipt,staff=number(x.get("sm")),raw_value=x.get("jan_salary_am"),corp_code=code,source_ref=receipt)
        out.append(r)
    return out
def dart_rows(d,now,key,state,fetch=fetch_dart):
    index=dart_companies(fetch("corpCode.xml",key))
    targets={}
    for r in d.get("monitoring",{}).get("employers",[]):
        if r["category"] not in ("private_candidate","foreign_candidate","private_observed"):continue
        possible=index.get(legalkey(r["name"]),[])
        if len(possible)==1:targets[possible[0][1]]=r["id"]
    codes=sorted(targets);cursor=int(state.get("cursor",0))%max(1,len(codes))
    year=now.year-1;out=[];batch=(codes+codes)[cursor:cursor+min(15,len(codes))]
    for code in batch:
        rows=dart_records(json.loads(fetch("empSttus.json",key,corp_code=code,bsns_year=year,reprt_code="11011")),code,year,now)
        for r in rows:r["monitor_id"]=targets[code]
        out.extend(rows)
    state.update(cursor=(cursor+len(batch))%max(1,len(codes)),eligible_companies=len(codes),requested_companies=len(batch),year=year)
    return out

def job_rows(d,now):
    out=[]
    for j in d["jobs"]:
        n=number(j.get("pay"))
        if not n or n<=0:continue
        y=(j.get("verified_at") or j.get("last_confirmed_date") or "")[:4]
        if not re.fullmatch(r"20\d\d",y):continue
        r=record("job",j["company"],int(y),"job_annual",round(n*10000),now,scope=j["title"],url=j["url"],basis="listing",raw_value=j["pay"],source_unit="만원",source_ref=j["id"])
        out.append(r)
    return out

def dedupe(rows):
    result={}
    for r in rows:
        if r["id"] in result and result[r["id"]]["amount_krw"]!=r["amount_krw"]:raise ValueError("conflicting compensation record")
        result[r["id"]]=r
    return list(result.values())

def refresh_source(records,states,source,now,loader,enabled=True,replace=True):
    s=states.setdefault(source,{})
    s["attempted_at"]=now.isoformat()
    if not enabled:
        s.update(status="skipped",reason="인증키 또는 공개 이용 조건 미설정")
        return records
    try:
        rows=dedupe(loader())
        if any(r["source_id"]!=source for r in rows):raise ValueError("source mismatch")
        validate_records(rows)
    except Exception as exc:
        s.update(status="failed_retained",error_type=type(exc).__name__)
        return records
    old={r["id"]:r for r in records if not replace or r["source_id"]!=source}
    old.update({r["id"]:r for r in rows})
    s.update(status="success",last_success_at=now.isoformat(),fetched_count=len(rows));s.pop("error_type",None);s.pop("reason",None)
    return list(old.values())

def link_records(records,d):
    idx=defaultdict(set)
    for e in d.get("monitoring",{}).get("employers",[]):
        idx[legalkey(e["name"])].add(e["id"])
        for a in e.get("aliases",[]):idx[legalkey(a)].add(e["id"])
    regions=defaultdict(set)
    for r in records:
        if r["source_id"]=="local":regions[legalkey(r["company"])].add(r["region"])
    for r in records:
        candidates=idx[legalkey(r["company"])]
        if r["source_id"]=="local" and len(regions[legalkey(r["company"])])>1:candidates=set()
        r["monitor_id"]=next(iter(candidates)) if len(candidates)==1 else None
        r["match_status"]="unique_name_only" if r["monitor_id"] else "unmatched_or_ambiguous"

def validate_records(rows):
    ids=set()
    for r in rows:
        if r["id"] in ids:raise ValueError("duplicate compensation ID")
        ids.add(r["id"])
        if r["source_id"] not in SOURCES or r["kind"] not in KINDS or r["basis"] not in ("actual","budget","listing","unspecified") or not isinstance(r["year"],int) or not 2000<=r["year"]<=2100:raise ValueError("invalid compensation dimensions")
        if not isinstance(r["amount_krw"],int) or isinstance(r["amount_krw"],bool) or r["amount_krw"]<=0:raise ValueError("invalid amount")
        safe_url(r["source_url"])
    return True

def summary(rows):
    return {"records":len(rows),"employers":len({r["employer_key"] for r in rows}),"matched_monitoring":len({r["monitor_id"] for r in rows if r["monitor_id"]}),"kinds":dict(Counter(r["kind"] for r in rows)),"sources":dict(Counter(r["source_id"] for r in rows)),"years":sorted({r["year"] for r in rows})}

def build_sqlite(c,path):
    validate_records(c["records"])
    path=pathlib.Path(path);tmp=path.with_suffix(".tmp");tmp.unlink(missing_ok=True)
    conn=sqlite3.connect(tmp)
    try:
        conn.executescript("CREATE TABLE compensation(id TEXT PRIMARY KEY,employer_key TEXT NOT NULL,company TEXT NOT NULL,year INTEGER NOT NULL,kind TEXT NOT NULL,amount_krw INTEGER NOT NULL CHECK(amount_krw>0),source_id TEXT NOT NULL,basis TEXT NOT NULL,scope TEXT,monitor_id TEXT,record_json TEXT NOT NULL);CREATE INDEX pay_lookup ON compensation(kind,year,amount_krw);CREATE INDEX pay_employer ON compensation(employer_key);CREATE TABLE source_state(source_id TEXT PRIMARY KEY,record_json TEXT);")
        dump=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True)
        conn.executemany("INSERT INTO compensation VALUES(?,?,?,?,?,?,?,?,?,?,?)",[(r["id"],r["employer_key"],r["company"],r["year"],r["kind"],r["amount_krw"],r["source_id"],r["basis"],r["scope"],r["monitor_id"],dump(r)) for r in c["records"]])
        conn.executemany("INSERT INTO source_state VALUES(?,?)",[(k,dump(v)) for k,v in sorted(c["sources"].items())])
        if conn.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise ValueError("SQLite integrity")
        conn.commit()
    finally:conn.close()
    tmp.replace(path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",default="data/jobs.json");p.add_argument("--previous");p.add_argument("--local",default="/tmp/local-pay.xlsx");p.add_argument("--alio",default="/tmp/alio-pay.xlsx");p.add_argument("--sqlite");p.add_argument("--validate-only",action="store_true");p.add_argument("--cached-disclosures",action="store_true")
    a=p.parse_args();path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"))
    if a.validate_only:
        c=d["compensation"];validate_records(c["records"])
        if summary(c["records"])!=c["summary"]:raise ValueError("summary mismatch")
    else:
        now=dt.datetime.now(KST);old=json.loads(pathlib.Path(a.previous).read_text(encoding="utf-8")) if a.previous else d
        c=old.get("compensation",{});records=c.get("records",[]);states=c.get("sources",{})
        if not a.cached_disclosures:
            records=refresh_source(records,states,"local",now,lambda:local_rows(a.local,now))
            records=refresh_source(records,states,"alio",now,lambda:alio_rows(a.alio,now))
            key=os.getenv("DART_API_KEY","").strip();allowed=os.getenv("DART_REDISTRIBUTION_ALLOWED")=="true"
            records=refresh_source(records,states,"dart",now,lambda:dart_rows(d,now,key,states["dart"]),bool(key and allowed),replace=False)
        records=refresh_source(records,states,"job",now,lambda:job_rows(d,now))
        link_records(records,d);records=sorted(records,key=lambda r:r["id"]);validate_records(records)
        c={"version":"1.0","generated_at":now.isoformat(),"records":records,"sources":states,"summary":summary(records)}
        d["compensation"]=c;atomic_write(path,d)
    if a.sqlite:build_sqlite(c,a.sqlite)
    print("COMPENSATION PASS:",json.dumps(c["summary"],ensure_ascii=False))
    print("COMPENSATION SOURCES:",json.dumps(c["sources"],ensure_ascii=False))
if __name__=="__main__":main()
