import datetime as dt
import unittest
from scripts.cleaneye_jobs import rows, normalize, collect, run, REGIONS, JOBS
from scripts.collect import KST
NOW=dt.datetime(2026,12,9,tzinfo=KST)
def xml(items):
    return ("<response><header><resultCode>00</resultCode></header><body><items>"+ "".join("<item>"+ "".join(f"<{k}>{v}</{k}>" for k,v in r.items())+"</item>" for r in items)+f"</items><totalCount>{len(items)}</totalCount></body></response>").encode()
def fixture(code):
    return {"NO":"123","SIDO_CD":code,"ENT_NAME":"테스트 기관","ENT_TITLE":"기계 설비","PUB_DATE":"20261201","PUB_END_DATE":"20261231","WORK_PLACE":"부산","YEARINCOME":"협의","EMPLOY_GB":"정규직","DUTY_DETAIL":"설비"}
def fetch(url,params):
    if url==REGIONS:return xml([{"SIDO_CD":f"007{i:03}","SIDO_NAME":str(i)} for i in range(1,18)])
    return xml([{**fixture(params["sidoCd"]),"NO":params["sidoCd"]}])
class CleaneyeTests(unittest.TestCase):
    def test_actual_schema_and_unknown(self):
        j=normalize(fixture("007001"),"007001",NOW)
        self.assertEqual(j["id"],"cleaneye:123")
        self.assertEqual(j["registered_date"],"2026-12-01")
        self.assertEqual(j["start"],"")
        self.assertEqual(j["region"],"부산")
        self.assertIsNone(j["pay"])
        self.assertEqual(j["employment"],"정규직")
    def test_full_coverage(self):
        jobs,coverage=collect("a-long-test-key","b-long-test-key",NOW,fetch)
        self.assertEqual(len(jobs),17);self.assertEqual(len(coverage),17)
    def test_retention(self):
        d={"jobs":[{"id":"old"}]}
        def failure(url,params):
            raise TimeoutError("sensitive-test-key")
        run(d,NOW,"a-long-test-key","b-long-test-key",failure)
        self.assertEqual(d["jobs"],[{"id":"old"}])
        self.assertEqual(d["collection"]["sources"]["cleaneye"]["error_type"],"TimeoutError")
    def test_incomplete(self):
        with self.assertRaises(ValueError):rows(b"<response><header><resultCode>00</resultCode></header><body><totalCount>1</totalCount></body></response>")

    def test_unpaged_count_discrepancy(self):
        raw=xml([fixture("007001")]).replace(b"<totalCount>1",b"<totalCount>0")
        self.assertEqual(len(rows(raw,unpaged=True)),1)
        with self.assertRaises(ValueError):rows(raw)
    def test_failed_region_retained(self):
        def mixed(url,params):
            if url==JOBS and params["sidoCd"]=="007001":raise TimeoutError()
            return fetch(url,params)
        d={"jobs":[{"id":"old"}]}
        run(d,NOW,"a-long-test-key","b-long-test-key",mixed)
        self.assertEqual(len(d["jobs"]),17)
        self.assertEqual(d["collection"]["sources"]["cleaneye"]["regions_verified"],16)
        self.assertTrue(d["collection"]["sources"]["cleaneye"]["status"].startswith("부분"))

    def test_region_format_not_work_location(self):
        j=normalize({**fixture("007001"),"SIDO_CD":"7001"},"007001",NOW)
        self.assertEqual(j["region"],"부산")
        self.assertEqual(j["id"],"cleaneye:123")
    def test_confirmed_no_data(self):
        self.assertEqual(rows(b"<response><resultCode>03</resultCode><resultMsg>NO_DATA</resultMsg></response>",unpaged=True),[])
        with self.assertRaises(ValueError):rows(b"<response><resultCode>03</resultCode><resultMsg>ERROR</resultMsg></response>",unpaged=True)
