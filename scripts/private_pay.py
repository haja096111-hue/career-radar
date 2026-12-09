"""Bounded FSC official compensation evidence. No annualization or salary inference."""
import argparse, collections, datetime as dt, json, os, pathlib, re
from concurrent.futures import ThreadPoolExecutor
from scripts.collect import KST, atomic_write
from scripts.api_audit import read_https
from scripts.corporate_evidence import BASIC, BASIC_SOURCE, code13, retry, norm, TARGETS
LIMIT=24
def positive(v):
    s=str(v or "").strip().replace(",","")
    return s if re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,6})?",s) and any(c in "123456789" for c in s) else None
def date(v):
    s=str(v or "").strip()
    if not re.fullmatch(r"\d{8}|\d{4}[-/]\d{2}[-/]\d{2}(?: \d{2}:\d{2}:\d{2})?",s):return None
    try:return dt.date.fromisoformat(re.sub(r"^(\d{4})(\d{2})(\d{2})$",r"\1-\2-\3",s[:10].replace("/","-"))).isoformat()
    except ValueError:return None
def parse(raw,crno,key=""):
    d=json.loads(raw)["response"];h=d["header"];b=d["body"]
    if str(h.get("resultCode")) not in ("00","0","0000"):raise ValueError("FSC status")
    total=int(b["totalCount"]);items=b.get("items") or {}
    rows=items.get("item",[]) if isinstance(items,dict) else items
    if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list) or len(rows)!=total or total>100:raise ValueError("incomplete response")
    out=[]
    for row in rows:
        if code13(row.get("crno"))!=crno:raise ValueError("legal ID mismatch")
        name=str(row.get("corpNm") or "").strip()
        if not name or len(name)>250:raise ValueError("missing legal name")
        record={"crno":crno,"name":name,"amount_raw":positive(row.get("enpPn1AvgSlryAmt")),"staff_raw":positive(row.get("enpEmpeCnt")),"tenure_raw":str(row.get("empeAvgCnwkTermCtt") or "").strip()[:80] or None,"changed_date":date(row.get("fssCorpChgDtm")),"open_date":date(row.get("lastOpegDt")),"unit":None,"period":None,"kind":"reported_average_pay_raw","source":BASIC_SOURCE}
        if key and key in json.dumps(record,ensure_ascii=False):raise ValueError("credential in row")
        out.append(record)
    return list({json.dumps(r,sort_keys=True,ensure_ascii=False):r for r in out}.values())
def targets(d,inventory):
    rows=d["corporate_evidence"]["affiliates"]["records"]
    by=collections.defaultdict(list)
    for r in rows:
        if code13(r.get("crno")):by[r["crno"]].append(r)
    eligible={k:v[0] for k,v in by.items() if len(v)==1}
    tech={r["crno"] for r in inventory["rows"] if r.get("priority") in ("technical_industry","seed_candidate") and r.get("crno") in eligible}
    top=[k for name in TARGETS for k in sorted(tech) if norm(eligible[k]["name"])==norm(name)]
    rest=sorted(tech,key=lambda k:(eligible[k]["group"],eligible[k]["name"],k))
    return list(dict.fromkeys(top+rest)),eligible
def run(d,inventory,previous,key,now,limit=LIMIT,fetch=read_https):
    ids,eligible=targets(d,inventory);states=dict(previous.get("states",{}));records=dict(previous.get("companies",{}))
    def due(k):
        s=states.get(k,{})
        try:return now-dt.datetime.fromisoformat(s["attempted_at"])>=dt.timedelta(days=30 if s.get("status") in ("verified","empty") else 3)
        except (KeyError,ValueError):return True
    batch=[k for k in ids if due(k)][:max(0,min(limit,LIMIT))] if key else []
    def one(k):
        try:
            raw=retry(fetch,BASIC,{"ServiceKey":key,"pageNo":1,"numOfRows":100,"resultType":"json","crno":k})
            return k,parse(raw,k,key),None
        except Exception as e:return k,None,type(e).__name__
    count=collections.Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for k,rs,err in pool.map(one,batch):
            state={"attempted_at":now.isoformat()}
            if err:state.update(status="failed_retained",error_type=err);count["failed"]+=1
            else:
                state.update(status="verified" if rs else "empty",last_success_at=now.isoformat());count["verified"]+=1;count["positive"]+=int(any(r["amount_raw"] for r in rs))
                old=records.get(k,{}).get("observations",[])
                combined=list({json.dumps(r,sort_keys=True,ensure_ascii=False):r for r in old+rs}.values())
                records[k]={"crno":k,"affiliate_name":eligible[k]["name"],"group":eligible[k]["group"],"observations":combined}
            states[k]=state
    summary={"eligible":len(ids),"attempted":len(batch),"verified":count["verified"],"failed":count["failed"],"positive_this_run":count["positive"],"companies_with_observations":sum(bool(r["observations"]) for r in records.values()),"companies_with_positive_raw":sum(any(x["amount_raw"] for x in r["observations"]) for r in records.values()),"observations":sum(len(r["observations"]) for r in records.values()),"verified_annual_pay":0,"verified_entry_pay":0}
    return {"version":1,"generated_at":now.isoformat(),"source":BASIC_SOURCE,"policy":"공식 평균급여 원본 수치. 금액 단위·급여 산정기간 미확인. 신입초임이나 확정 연봉 아님. 연봉순위·5천만원 필터 제외.","summary":summary,"states":states,"companies":records}
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--inventory",default="data/private-source-inventory.json");p.add_argument("--out",default="data/private-pay.json");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.out);old=json.loads(path.read_bytes()) if path.exists() else {};d=json.loads(pathlib.Path(a.data).read_bytes());inventory=json.loads(pathlib.Path(a.inventory).read_bytes())
    out=run(d,inventory,old,os.getenv("FSC_CORP_API_KEY","").strip(),dt.datetime.now(KST))
    if a.require_success and (not out["summary"]["verified"] or not out["summary"]["companies_with_positive_raw"]):raise SystemExit("No verified positive pay evidence")
    assert set(old.get("companies",{}))<=set(out["companies"])
    path.parent.mkdir(parents=True,exist_ok=True);atomic_write(path,out)
    print("PRIVATE PAY",json.dumps(out["summary"],ensure_ascii=False))
if __name__=="__main__":main()
