"""Multi-year official financial evidence, bounded and append-preserving."""
import argparse, collections, datetime as dt, json, os, pathlib
from concurrent.futures import ThreadPoolExecutor
from scripts.collect import KST, atomic_write
from scripts.api_audit import read_https
from scripts.corporate_evidence import FIN, FIN_SOURCE, fsc_rows, retry
from scripts.private_pay import targets
LIMIT=36

def run(d,inventory,previous,key,now,limit=LIMIT,fetch=read_https):
    ids,eligible=targets(d,inventory)
    years=list(range(now.year-1,now.year-4,-1))
    states=dict(previous.get("states",{}))
    companies=dict(previous.get("companies",{}))
    def due(cr,year):
        s=states.get(cr+":"+str(year),{})
        try:return now-dt.datetime.fromisoformat(s["attempted_at"])>=dt.timedelta(days=90 if s.get("status") in ("verified","empty") else 7)
        except (KeyError,ValueError):return True
    # Finish all three years for each company before moving to the next.
    ordered=[(cr,y) for cr in ids for y in years if due(cr,y)]
    ordered.sort(key=lambda task: (0 if task[0]+":"+str(task[1]) not in states else 1))
    batch=ordered[:max(0,min(LIMIT,limit))] if key else []
    def one(task):
        cr,y=task
        try:
            raw=retry(fetch,FIN,{"serviceKey":key,"pageNo":1,"numOfRows":100,"resultType":"json","crno":cr,"bizYear":str(y)})
            rows=fsc_rows(raw,cr,y)
            if any(key in json.dumps(r,ensure_ascii=False) for r in rows):raise ValueError("credential in response")
            return task,rows,None
        except Exception as e:return task,None,type(e).__name__
    counts=collections.Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for (cr,y),rows,error in pool.map(one,batch):
            state={"attempted_at":now.isoformat()}
            if error:
                state.update(status="failed_retained",error_type=error);counts["failed"]+=1
            else:
                state.update(status="verified" if rows else "empty",last_success_at=now.isoformat());counts["verified"]+=1
                counts["nonempty"]+=int(bool(rows))
                old=companies.get(cr,{}).get("records",[])
                merged=list({json.dumps(x,sort_keys=True,ensure_ascii=False):x for x in old+rows}.values())
                companies[cr]={"crno":cr,"name":eligible[cr]["name"],"group":eligible[cr]["group"],"records":merged}
            states[cr+":"+str(y)]=state
    def coverage(c):
        return {r["year"] for r in c["records"]}
    # No numeric growth inference until common monetary unit and comparable period are confirmed.
    # Distinct original observations are retained, including restatements.
    summary={"eligible":len(ids),"years":years,"attempted":len(batch),"verified":counts["verified"],"nonempty":counts["nonempty"],"failed":counts["failed"],"companies_with_records":sum(bool(c["records"]) for c in companies.values()),"companies_all_three_years":sum(set(years)<=coverage(c) for c in companies.values()),"records":sum(len(c["records"]) for c in companies.values()),"verified_growth_rates":0}
    return {"version":1,"generated_at":now.isoformat(),"source":FIN_SOURCE,"summary":summary,"states":states,"companies":companies,"policy":"사업연도·통화·재무제표 구분·기준일별 원본 자료. 동일 단위 및 비교 가능한 결산 기간 확인 전 성장률·수익률·추천 점수 미산출."}
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--inventory",default="data/private-source-inventory.json");p.add_argument("--out",default="data/private-finance-history.json");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.out);old=json.loads(path.read_bytes()) if path.exists() else {}
    out=run(json.loads(pathlib.Path(a.data).read_bytes()),json.loads(pathlib.Path(a.inventory).read_bytes()),old,os.getenv("FSC_FINANCE_API_KEY","").strip(),dt.datetime.now(KST))
    if a.require_success and not out["summary"]["nonempty"]:raise SystemExit("No verified financial history")
    for cr,c in old.get("companies",{}).items():
        assert cr in out["companies"]
        assert {json.dumps(x,sort_keys=True) for x in c["records"]}<={json.dumps(x,sort_keys=True) for x in out["companies"][cr]["records"]}
    path.parent.mkdir(parents=True,exist_ok=True);atomic_write(path,out)
    print("PRIVATE FINANCE HISTORY",json.dumps(out["summary"],ensure_ascii=False))
if __name__=="__main__":main()
