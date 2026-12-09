"""Public lifecycle metadata only. Never expose secrets or claim an API is active from its tier."""
import argparse, json, pathlib
from scripts.api_audit import CATALOG
SOURCE_IDS={"ALIO_API_KEY":"alio_jobs","WORK24_JOBS_API_KEY":"work24_general","WORK24_OPEN_API_KEY":"work24_open","CLEANEYE_API_KEY":"cleaneye"}
def build(catalog, data):
    collection=data.get("collection",{}).get("sources",{})
    rows=[]
    for src in catalog["sources"]:
        state=collection.get(SOURCE_IDS.get(src["secret"],""),{})
        if src["secret"]=="FTC_GROUP_API_KEY":
            ftc=data.get("ftc_directory",{})
            state={"status":ftc.get("status","별도 수집 연동 미확인"),"last_success_at":ftc.get("last_success_at"),"fetched_count":len(ftc["records"]) if isinstance(ftc.get("records"),list) else None}
        rows.append({"name":src["name"],"tier":src["tier"],"proposed_cadence":src["cadence"],"expires_on":src.get("expires_on"),"reference":src["reference"],"collection_status":state.get("status","별도 수집 연동 미확인"),"last_success_at":state.get("last_success_at"),"fetched_count":state.get("fetched_count")})
    return {"sources":rows,"deferred":catalog["deferred"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="public/data/jobs.json");a=p.parse_args()
    path=pathlib.Path(a.data)
    report=build(json.loads(CATALOG.read_text(encoding="utf-8")),json.loads(path.read_text(encoding="utf-8")))
    (path.parent/"api-lifecycle.json").write_text(json.dumps(report,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("API LIFECYCLE PASS",len(report["sources"]))
if __name__=="__main__":main()
