import datetime as dt,json,unittest
from scripts.alio_details import enrich,run,candidates,restore
from scripts.collect import KST
NOW=dt.datetime(2026,12,9,tzinfo=KST)
def job():
    return {"id":"alio:123","company":"기관","title":"기계 채용","source":"ALIO","source_id":"alio_jobs","collection_method":"api","url":"https://job.alio.go.kr/recruitview.do?idx=123","start":"2026-12-01","deadline":"2026-12-31","region":"","pay":None,"public_sector":True}
def raw(**kw):
    item={"recrutPblntSn":123,"instNm":"기관","recrutPbancTtl":"기계 채용","pbancBgngYmd":"20261201","pbancEndYmd":"20261231","workRgnNmLst":["부산"],"aplyQlfcCn":"기사","files":[{"atchFileNm":"공고.pdf","url":"https://job.alio.go.kr/file/download.do?fileNo=1"}],**kw}
    return json.dumps({"resultCode":200,"result":item}).encode()
class AlioDetailsTest(unittest.TestCase):
    def test_enrich_fill_only(self):
        j=job();j["qualifications"]="원본"
        out,fields=enrich(j,raw(),NOW,"sensitive-key")
        self.assertEqual(out["region"],"부산");self.assertEqual(out["qualifications"],"원본");self.assertIn("region",fields)
        self.assertEqual(out["alio_detail"]["attachments"][0]["name"],"공고.pdf")
    def test_identity_and_date(self):
        for x in (raw(recrutPblntSn=124),raw(instNm="다른기관"),raw(pbancEndYmd="20261230")):
            with self.assertRaises(ValueError):enrich(job(),x,NOW)
    def test_unsafe_attachments(self):
        out,_=enrich(job(),raw(files=[{"atchFileNm":"x","url":"https://evil.example/x"},{"atchFileNm":"y","url":"https://job.alio.go.kr/file?serviceKey=secret"}]),NOW)
        self.assertTrue(all(not x["url"] for x in out["alio_detail"]["attachments"]))
    def test_candidate_not_canonical(self):
        a,_=enrich(job(),raw(),NOW);b={**job(),"id":"alio-csv:x","source_id":"alio_csv","url":"https://job.alio.go.kr/recruit.do"}
        self.assertEqual(candidates([a,b]),(1,0));self.assertEqual(b["region"],"");self.assertEqual(b["alio_candidate"]["job_id"],a["id"])
    def test_failure_retains(self):
        old=job();d={"jobs":[dict(old)]}
        def fail(*args):raise TimeoutError("secret")
        run(d,{"jobs":[old]},"key-test",NOW,fetch=fail);self.assertEqual(d["jobs"][0],old)
        self.assertEqual(d["alio_detail_summary"]["errors"],{"TimeoutError":1})
    def test_restore_cached(self):
        enriched,_=enrich(job(),raw(),NOW);d={"jobs":[job()]};restore(d,{"jobs":[enriched]});self.assertEqual(d["jobs"][0]["region"],"부산")
