"""Official FTC group directory; complete page coverage or retain previous directory."""
import argparse, datetime as dt, json, os, pathlib, re, time
import xml.etree.ElementTree as ET
from scripts.api_audit import read_https
from scripts.collect import KST, atomic_write

ENDPOINT="https://apis.data.go.kr/1130000/appnGroupSttusList/appnGroupSttusListApi"
SOURCE="https://www.data.go.kr/data/15091886/openapi.do"
PAGE_SIZE=10
MAX_PAGES=30

def parse(raw):
    if len(raw)>8_000_000 or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    local=lambda tag:tag.rsplit("}",1)[-1]
    vals=lambda name:[(e.text or "").strip() for e in root.iter() if local(e.tag)==name]
    codes=vals("resultCode")
    if not codes or any(c not in ("00","0","0000") for c in codes):raise ValueError("FTC API status")
    totals=vals("totalCount")
    if not totals or len(set(totals))!=1 or not totals[0].isdigit():raise ValueError("missing total")
    total=int(totals[0])
    records=[]
    for parent in root.iter():
        f={local(e.tag):(e.text or "").strip() for e in parent}
        if not f.get("unityGrupCode") and not f.get("unityGrupNm"):continue
        code,name=f.get("unityGrupCode",""),f.get("unityGrupNm","")
        if not re.fullmatch(r"[A-Za-z0-9]{1,20}",code) or not name or len(name)>200:raise ValueError("invalid group row")
        count=f.get("sumCmpnyCo","")
        records.append({"code":code,"name":name,"representative_company":f.get("repreCmpny",""),"affiliate_count":int(count) if count.isdigit() else None,"classification":f.get("invstmntLmtt",""),"public_classification":f.get("entrprsCl",""),"source":SOURCE})
    if not records or len(records)>total:raise ValueError("missing groups")
    return records,total

def collect(key,month,fetch=read_https):
    if not re.fullmatch(r"20[0-9]{2}(0[1-9]|1[0-2])",month):raise ValueError("invalid month")
    allrows={}
    expected=None
    for page in range(1,MAX_PAGES+1):
        rows,total=parse(fetch(ENDPOINT,{"ServiceKey":key,"pageNo":page,"numOfRows":PAGE_SIZE,"presentnYear":month}))
        if expected is None:expected=total
        if total!=expected or total>MAX_PAGES*PAGE_SIZE:raise ValueError("inconsistent total")
        if len(rows)!=min(PAGE_SIZE,total-(page-1)*PAGE_SIZE):raise ValueError("incomplete page")
        for row in rows:
            if row["code"] in allrows:raise ValueError("duplicate group")
            if key and key in json.dumps(row,ensure_ascii=False):raise ValueError("credential in row")
            allrows[row["code"]]=row
        if len(allrows)==total:return sorted(allrows.values(),key=lambda x:x["code"]),total
        if fetch is read_https:time.sleep(.2)
    raise ValueError("incomplete directory")

def run(d,key,now,month,force=False,fetch=read_https):
    previous=d.get("ftc_directory",{})
    if not force and previous.get("month")==month and previous.get("last_success_at"):
        try:
            if now-dt.datetime.fromisoformat(previous["last_success_at"])<dt.timedelta(days=30):return d
        except ValueError:pass
    state={**previous,"last_attempt_at":now.isoformat()}
    if not key:
        state["status"]="인증키 미설정 · 기존 목록 유지"
    else:
        try:
            records,total=collect(key,month,fetch)
            state.update(month=month,records=records,reported_total=total,status="수집 성공",last_success_at=now.isoformat(),source=SOURCE)
            state.pop("error_type",None)
        except Exception as exc:
            state.update(status="수집 실패 · 기존 목록 유지",error_type=type(exc).__name__)
    d["ftc_directory"]=state
    print("FTC DIRECTORY",json.dumps({"status":state["status"],"month":state.get("month"),"records":len(state.get("records",[])),"reported_total":state.get("reported_total"),"error_type":state.get("error_type")},ensure_ascii=False))
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--force",action="store_true");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"))
    now=dt.datetime.now(KST)
    # May designation month; not a claim that later publication months are unavailable.
    month=str(now.year if now.month>=5 else now.year-1)+"05"
    run(d,os.getenv("FTC_GROUP_API_KEY","").strip(),now,month,a.force)
    state=d.get("ftc_directory",{})
    if a.require_success and (state.get("status")!="수집 성공" or not state.get("records") or len(state["records"])!=state.get("reported_total")):raise SystemExit("FTC directory incomplete")
    atomic_write(path,d)
if __name__=="__main__":main()
