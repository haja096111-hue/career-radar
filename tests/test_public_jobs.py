import datetime as dt, pathlib, tempfile, unittest, copy
from scripts.public_jobs import normalize, unpack, api_jobs, csv_jobs, apply, API_SOURCE, CSV_SOURCE, KST

NOW=dt.datetime(2026,12,3,12,tzinfo=KST)
RAW={"instNm":"테스트 기관","recrutPbancTtl":"기계직 채용","recrutPblntSn":123,"pbancBgngYmd":"20261201","pbancEndYmd":"20261210","hireTypeNmLst":"정규직","recrutSeNm":"신입","ncsCdNmLst":"기계","workRgnNmLst":"부산","recrutNope":3,"acbgCondNmLst":"대졸(4년)","aplyQlfcCn":"원문 확인","prefCondCn":"기사","srcUrl":"https://example.org/jobs/123"}
class PublicJobsTests(unittest.TestCase):
    def test_mapping(self):
        j=normalize(RAW,NOW,API_SOURCE)
        self.assertEqual(j["id"],"alio:123")
        self.assertEqual(j["start"],"2026-12-01")
        self.assertEqual(j["deadline"],"2026-12-10")
        self.assertEqual(j["education"],"대졸(4년)")
        self.assertEqual(j["recruit_count"],"3")
        self.assertEqual(j["ncs"],"기계")
        self.assertIsNone(j["pay"])
        self.assertTrue(j["public_sector"])
    def test_csv_registration_not_start(self):
        r={"기관명":"테스트","채용제목":"기계","등록일":"2026.12.03","마감일":"26.12.15","고용형태":"정규직","상태":"진행중"}
        j=normalize(r,NOW,CSV_SOURCE)
        self.assertEqual(j["start"],"")
        self.assertEqual(j["registered_date"],"2026-12-03")
        self.assertEqual(j["source_status"],"진행중")
        self.assertEqual(j["deadline"],"2026-12-15")
        self.assertEqual(j["url"],"https://job.alio.go.kr/recruit.do")
        self.assertEqual(j["id"],normalize(r,NOW+dt.timedelta(days=1),CSV_SOURCE)["id"])
    def test_envelopes(self):
        self.assertEqual(unpack({"result":[RAW],"totalCount":1}),([RAW],1))
        self.assertEqual(unpack({"response":{"header":{"resultCode":"00"},"body":{"items":{"item":RAW},"totalCount":1}}}),([RAW],1))
        for d in ({"OpenAPI_ServiceResponse":{}},{"error":"invalid"},{"response":{"header":{"resultCode":"30"},"body":{"items":[]}}}):
            with self.assertRaises(ValueError):unpack(d)
    def test_pages(self):
        calls=[]
        def fetch(k,p):
            calls.append(p)
            return ([{**RAW,"recrutPblntSn":100*p+i} for i in range(100 if p==1 else 1)],101)
        jobs,total=api_jobs("test",NOW,fetch)
        self.assertEqual((len(jobs),total,calls),(101,101,[1,2]))
    def test_csv_encodings(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"a.csv"
            for enc in ("utf-8-sig","cp949"):
                p.write_bytes("기관명,채용제목,등록일,마감일\n기관,채용,2026.12.03,26.12.15\n".encode(enc))
                j,n=csv_jobs(p,NOW)
                self.assertEqual(n,1);self.assertEqual(j[0]["company"],"기관")
    def test_disabled_and_failure_preserve(self):
        d={"jobs":[{"id":"old","source_id":CSV_SOURCE}],"updated_at":None}
        before=copy.deepcopy(d["jobs"])
        apply(d,API_SOURCE,NOW,lambda:self.fail("called disabled"),False)
        def failure():raise TimeoutError("secret")
        apply(d,CSV_SOURCE,NOW,failure)
        self.assertEqual(d["jobs"],before)
        self.assertIsNone(d["updated_at"])
        self.assertEqual(d["collection"]["sources"][CSV_SOURCE]["error_type"],"TimeoutError")
    def test_success_and_dedup(self):
        d={"jobs":[{"id":"old"}]}
        j=normalize(RAW,NOW,API_SOURCE)
        for _ in range(2):apply(d,API_SOURCE,NOW,lambda:([j],1))
        self.assertEqual(len(d["jobs"]),2)
        self.assertEqual(d["collection"]["sources"][API_SOURCE]["fetched_count"],1)
    def test_invalid_dates(self):
        with self.assertRaises(ValueError):normalize({**RAW,"pbancEndYmd":"20261101"},NOW,API_SOURCE)
if __name__=="__main__":unittest.main()
