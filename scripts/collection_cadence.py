"""Bounded refresh policy for the expensive ALIO workbook/financial batch.
Do not modify the data or pretend a skipped refresh succeeded.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from scripts.collect import KST

def fresh(state,now,days=7):
    try:
        age=now-dt.datetime.fromisoformat(state["last_success_at"])
        return dt.timedelta(0)<=age<dt.timedelta(days=days)
    except (TypeError,ValueError,KeyError):return False

def plan(data,now,force=False):
    growth=data.get("growth",{}).get("sources",{})
    comp=data.get("compensation",{}).get("sources",{})
    finance=growth.get("alio_financial_statements",{})
    coverage=finance.get("coverage",{})
    total=coverage.get("catalog_total")
    attempted=coverage.get("attempted_count")
    incomplete=type(total) is int and total>0 and type(attempted) is int and attempted<total
    essential=[comp.get("alio",{}),comp.get("local",{}),*(growth.get(k,{}) for k in ("alio_staff","alio_income","alio_welfare","alio_balance","alio_policy","seoul_finance","alio_financial_statements"))]
    # A manual collection can explicitly refresh all sources. Incomplete initial
    # coverage keeps rotating; a fully attempted catalogue is refreshed weekly.
    due=force or incomplete or not all(fresh(x,now) for x in essential)
    reason="manual" if force else "coverage_incomplete" if incomplete else "refresh_due" if due else "fresh_cached"
    return {"heavy_due":due,"reason":reason,"interval_days":7}

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--force",action="store_true");a=p.parse_args()
    result=plan(json.loads(Path(a.data).read_bytes()),dt.datetime.now(KST),a.force)
    print("COLLECTION PLAN",json.dumps(result))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:f.write("heavy_due="+str(result["heavy_due"]).lower()+"\n")
if __name__=="__main__":main()
