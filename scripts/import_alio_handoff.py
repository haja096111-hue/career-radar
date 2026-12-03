"""Revalidate successful preflight raw ALIO evidence before importing into production."""
import argparse,datetime as dt,json,pathlib,re
from scripts.collect import KST,atomic_write
from scripts.alio_finance import finance_rows,finance_coverage
from scripts.growth import calculations,validate,unique,summarize
SOURCE="alio_financial_statements"
CATALOG_KEYS=("catalog_source","catalog_status","catalog_verified_at","catalog_total","catalog_codes")
def read_json(path,max_size=10_000_000):
    if path.stat().st_size>max_size:raise ValueError("handoff file too large")
    return json.loads(path.read_text(encoding="utf-8"))
def import_batch(d,manifest,table_path,run_id,now):
    g=d["growth"];state=g["sources"].get(SOURCE,{})
    prior=state.get("coverage",{})
    if str(state.get("handoff_run_id"))==str(run_id):return False
    if manifest.get("catalog_status")!="fresh":raise ValueError("handoff must originate from a fresh official catalog")
    verified=dt.datetime.fromisoformat(manifest["catalog_verified_at"])
    if verified.tzinfo is None or verified>now or now-verified>dt.timedelta(days=7):raise ValueError("catalog age")
    if len(manifest["catalog_codes"])!=len(d["monitoring"]["registry_rows"]):raise ValueError("registry count changed")
    if prior.get("catalog_verified_at") and dt.datetime.fromisoformat(prior["catalog_verified_at"])>verified:
        print("ALIO HANDOFF SKIPPED: newer production catalog");return False
    batch=set(manifest["batch_codes"]);tables=read_json(table_path)
    if not isinstance(tables,list) or not tables or any(t["code"] not in batch for t in tables):raise ValueError("invalid batch tables")
    # The source observation time remains the preflight collection time, not deployment time.
    observed=max(dt.datetime.fromisoformat(x["attempted_at"]) for reports in manifest["outcomes"].values() for x in reports.values())
    if observed<verified or observed>now:raise ValueError("invalid observation time")
    incoming=finance_rows(table_path,observed);validate(incoming)
    old=g["records"];raw={r["id"]:r for r in old if not r["derived_from"]}
    # Never overwrite newer or equal production observations with preflight observations.
    for r in incoming:
        if r["id"] not in raw or r["observed_at"]>raw[r["id"]]["observed_at"]:raw[r["id"]]=r
    rows=sorted(unique(list(raw.values())+calculations(list(raw.values()))),key=lambda r:r["id"]);validate(rows)
    if not {r["id"] for r in old}<={r["id"] for r in rows}:raise ValueError("handoff would lose existing records")
    coverage=finance_coverage(manifest,prior,rows)
    g["records"]=rows;g["summary"]=summarize(rows)
    g["sources"][SOURCE]=dict(state,coverage=coverage,handoff_run_id=str(run_id),handoff_imported_at=now.isoformat(),handoff_records=len(incoming),last_success_at=observed.isoformat(),status="success",fetched_count=len(incoming))
    print("ALIO HANDOFF IMPORTED",json.dumps(dict(run_id=run_id,records=len(incoming),before=len(old),after=len(rows),catalog=coverage["catalog_total"],institutions=coverage["any_report_count"])))
    return True
def archive_catalog(d,path):
    cov=d.get("growth",{}).get("sources",{}).get(SOURCE,{}).get("coverage",{})
    if not cov.get("catalog_verified_at"):return False
    catalog={k:cov[k] for k in CATALOG_KEYS}
    if not 100<=len(catalog["catalog_codes"])<=1000 or len(set(catalog["catalog_codes"]))!=catalog["catalog_total"] or len(catalog["catalog_codes"])!=catalog["catalog_total"] or any(not re.fullmatch(r"C\d{4}",c) for c in catalog["catalog_codes"]):raise ValueError("invalid archive catalog")
    if path.exists():
        old=read_json(path)
        if old["catalog_verified_at"]>catalog["catalog_verified_at"]:return False
        if old==catalog:return False
    atomic_write(path,catalog);print("ALIO CATALOG ARCHIVED",catalog["catalog_total"],catalog["catalog_verified_at"]);return True
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--handoff");p.add_argument("--run-id");p.add_argument("--archive",default="data/alio-finance-catalog.json");a=p.parse_args()
    path=pathlib.Path(a.data);d=read_json(path,100_000_000)
    if a.handoff:
        root=pathlib.Path(a.handoff)
        if not a.run_id or not a.run_id.isdecimal():raise ValueError("missing run ID")
        manifest=read_json(root/"alio-finance-coverage.json")
        if import_batch(d,manifest,root/"alio-finance.json",a.run_id,dt.datetime.now(KST)):atomic_write(path,d)
    archive_catalog(d,pathlib.Path(a.archive))
if __name__=="__main__":main()
