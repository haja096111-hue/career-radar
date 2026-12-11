"""Official FTC affiliate directory and bounded FSC legal-ID evidence. No personal/contact fields."""
import argparse, datetime as dt, hashlib, json, os, pathlib, re, time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from scripts.api_audit import read_https
from scripts.collect import KST, atomic_write

AFF="https://apis.data.go.kr/1130000/appnGroupAffiList/appnGroupAffiListApi"
BASIC="https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2"
FIN="https://apis.data.go.kr/1160100/service/GetFinaStatInfoService_V2/getSummFinaStat_V2"
AFF_SOURCE="https://www.data.go.kr/data/15091891/openapi.do"
BASIC_SOURCE="https://www.data.go.kr/data/15043184/openapi.do"
FIN_SOURCE="https://www.data.go.kr/data/15043459/openapi.do"
SIZE=100
MAX_PAGES=80
FSC_LIMIT=8
TARGETS=("삼성전자","SK하이닉스","현대자동차","기아","현대모비스","한화에어로스페이스","두산에너빌리티","LG전자","HD현대중공업","삼성중공업","현대로템","한국항공우주산업","LS ELECTRIC","HD현대일렉트릭","삼성E&A","한화시스템","두산로보틱스","현대위아","현대엘리베이터","효성중공업")
def norm(s):return re.sub(r"\s+|주식회사|\(주\)|㈜","",str(s or "")).casefold()
def text(v):return str(v if v is not None else "").strip()
def code13(v):
    s=text(v).replace("-","")
    return s if re.fullmatch(r"[0-9]{13}",s) and s!="0000000000000" else ""
def unique_rows(rows):
    return list({json.dumps(r,ensure_ascii=False,sort_keys=True):r for r in rows}.values())
def retry(fetch,url,params):
    for i in range(2):
        try:return fetch(url,params)
        except Exception:
            if i:raise
            if fetch is read_https:time.sleep(1)
def aff_page(raw,page,size,groups):
    if re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    if root.tag!="appnGroupAffiList" or root.findtext("resultCode") not in ("00","0","0000"):raise ValueError("affiliate status")
    total=int(root.findtext("totalCount") or "-1")
    if int(root.findtext("pageNo") or "-1")!=page or total<=0:raise ValueError("affiliate page")
    rows=[]
    for e in root.findall(".//appnGroupAffi"):
        g=text(e.findtext("unityGrupNm"));n=text(e.findtext("entrprsNm"));cr=code13(e.findtext("jurirno"))
        if not g or not n or len(n)>250:raise ValueError("affiliate identity")
        rows.append({"group":g,"group_code":groups.get(g,""),"name":n,"crno":cr,"established":text(e.findtext("fondDe")),"joined":text(e.findtext("grinil"))})
    if len(rows)!=min(size,total-(page-1)*size):raise ValueError("incomplete affiliate page")
    return rows,total
def affiliates(key,month,group_rows,fetch=read_https):
    groups={}
    for g in group_rows:
        if g["name"] in groups:raise ValueError("ambiguous group name")
        groups[g["name"]]=g["code"]
    def get(p):
        return aff_page(retry(fetch,AFF,{"ServiceKey":key,"pageNo":p,"numOfRows":SIZE,"presentnYear":month}),p,SIZE,groups)
    first,total=get(1)
    pages=(total+SIZE-1)//SIZE
    if not 1<=pages<=MAX_PAGES:raise ValueError("affiliate page limit")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for rs,t in pool.map(get,range(2,pages+1)):
            if t!=total:raise ValueError("affiliate total changed")
            first.extend(rs)
    if len(first)!=total:raise ValueError("affiliate total mismatch")
    if any(key and key in json.dumps(r,ensure_ascii=False) for r in first):raise ValueError("credential in row")
    # Preserve the source row count. Duplicate/unknown identities are not used for legal-ID joins.
    duplicate_rows=len(first)-len(unique_rows(first))
    return {"month":month,"records":first,"reported_total":total,"groups_matched":len({r["group_code"] for r in first if r["group_code"]}),"unmapped_rows":sum(not r["group_code"] for r in first),"duplicate_rows":duplicate_rows,"legal_ids":len({r["crno"] for r in first if r["crno"]}),"source":AFF_SOURCE}
def fsc_rows(raw,crno,year=None):
    d=json.loads(raw)["response"];h=d["header"];b=d["body"]
    if str(h.get("resultCode")) not in ("00","0","0000"):raise ValueError("FSC status")
    total=int(b.get("totalCount",0));items=b.get("items") or {}
    rows=items.get("item",[]) if isinstance(items,dict) else items
    if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list) or len(rows)!=total or total>100:raise ValueError("FSC page incomplete")
    result=[]
    for row in rows:
        if code13(row.get("crno"))!=crno:raise ValueError("FSC legal ID mismatch")
        if year is None:
            if not text(row.get("corpNm")):raise ValueError("missing company name")
            result.append({"crno":crno,"name":text(row.get("corpNm")),"industry":text(row.get("sicNm")),"business":text(row.get("enpMainBizNm"))[:500],"established":text(row.get("enpEstbDt")),"market":text(row.get("corpRegMrktDcdNm")),"updated":text(row.get("fssCorpChgDtm")),"source":BASIC_SOURCE})
        else:
            if text(row.get("bizYear"))!=str(year):raise ValueError("FSC year mismatch")
            scope=text(row.get("fnclDcdNm"));currency=text(row.get("curCd"))
            if not text(row.get("fnclDcd")) or not scope or not currency:raise ValueError("FSC scope missing")
            amounts={k:text(row.get(v)) for k,v in {"revenue":"enpSaleAmt","operating_profit":"enpBzopPft","net_income":"enpCrtmNpf","assets":"enpTastAmt","liabilities":"enpTdbtAmt","equity":"enpTcptAmt","capital":"enpCptlAmt"}.items()}
            if any(v and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?",v) for v in amounts.values()):raise ValueError("FSC invalid numeric amount")
            if not any(amounts.values()):raise ValueError("empty financial row")
            result.append({"crno":crno,"year":year,"scope_code":text(row.get("fnclDcd")),"scope":scope,"currency":currency,"base_date":text(row.get("basDt")),"amounts":amounts,"source":FIN_SOURCE})
    return unique_rows(result)
def choose(rows):
    out=[]
    for target in TARGETS:
        ids={r["crno"] for r in rows if norm(r["name"])==norm(target) and r["crno"]}
        if len(ids)==1:
            cr=next(iter(ids))
            if cr not in out:out.append(cr)
        if len(out)>=FSC_LIMIT:break
    return out
def run(d,env,now,force=False,fetch=read_https):
    prev=d.get("corporate_evidence",{});out=dict(prev)
    directory=d.get("ftc_directory",{});month=directory.get("month")
    old=prev.get("affiliates",{});state=dict(old)
    recent=lambda obj: bool(obj.get("last_success_at") and now-dt.datetime.fromisoformat(obj["last_success_at"])<dt.timedelta(days=30))
    akey=env.get("FTC_AFFILIATE_API_KEY","").strip()
    if force or old.get("month")!=month or not recent(old):
        try:
            if not akey or not month or not directory.get("records"):raise ValueError("directory or key unavailable")
            state=affiliates(akey,month,directory["records"],fetch)
            state.update(status="수집 성공",last_success_at=now.isoformat())
        except Exception as e:state.update(status="수집 실패 · 기존 목록 유지",error_type=type(e).__name__)
        state["attempted_at"]=now.isoformat()
    out["affiliates"]=state
    ids=choose(state.get("records",[]))
    for kind,url,secret,year in [("basic",BASIC,"FSC_CORP_API_KEY",None),("finance",FIN,"FSC_FINANCE_API_KEY",now.year-1)]:
        previous=prev.get(kind,{});st=dict(previous);key=env.get(secret,"").strip()
        if not force and recent(previous) and previous.get("target_ids")==ids:continue
        rows=list(previous.get("records",[]));verified=0;empty=0;failed=0;new=[]
        for cr in ids:
            try:
                if not key:raise ValueError("missing key")
                param={"pageNo":1,"numOfRows":100,"resultType":"json","crno":cr}
                if year is not None:param["bizYear"]=str(year)
                result=fsc_rows(retry(fetch,url,{**param,("ServiceKey" if year is None else "serviceKey"):key}),cr,year)
                if any(key in json.dumps(row,ensure_ascii=False) for row in result):raise ValueError("credential in row")
                new.extend(result)
                if result:verified+=1
                else:empty+=1
            except Exception:failed+=1
        st.update(records=unique_rows(rows+new),target_ids=ids,verified_companies=verified,empty_companies=empty,failed_companies=failed,attempted_at=now.isoformat(),status="수집 성공" if verified and not failed else "부분 수집 성공" if verified else "수집 실패 · 기존 자료 유지")
        if verified:st["last_success_at"]=now.isoformat()
        if year is not None:st["requested_year"]=year
        out[kind]=st
    d["corporate_evidence"]=out
    print("CORPORATE EVIDENCE",json.dumps({"affiliate_status":state.get("status"),"affiliate_rows":len(state.get("records",[])),"affiliate_total":state.get("reported_total"),"groups_matched":state.get("groups_matched"),"unmapped_rows":state.get("unmapped_rows"),"duplicate_rows":state.get("duplicate_rows"),"legal_ids":state.get("legal_ids"),"fsc":{k:{x:out.get(k,{}).get(x) for x in ("status","verified_companies","empty_companies","failed_companies","requested_year")} | {"records":len(out.get(k,{}).get("records",[]))} for k in ("basic","finance")}},ensure_ascii=False))
    return d
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--force",action="store_true");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_bytes());run(d,os.environ,dt.datetime.now(KST),a.force)
    e=d["corporate_evidence"];aff=e["affiliates"]
    if a.require_success and (aff.get("status")!="수집 성공" or len(aff.get("records",[]))!=aff.get("reported_total") or not all(e.get(k,{}).get("verified_companies",0)>0 for k in ("basic","finance"))):raise SystemExit("corporate evidence preflight incomplete")
    atomic_write(path,d)
if __name__=="__main__":main()
