import datetime as dt, unittest, copy
from scripts.private_jobs import GENERAL, OPEN, parse_xml, normalize, pay_value, collect_pages, run, KST
NOW=dt.datetime(2026,12,3,12,tzinfo=KST)
G={"wantedAuthNo":"W123","company":"테스트 기업","title":"기계 설비","salTpNm":"연봉","sal":"(연봉) 5,500만원","regDt":"2026-12-01","closeDt":"2026-12-15","region":"부산","career":"신입","minEdubg":"대졸","wantedInfoUrl":"https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?wantedAuthNo=W123","empTpCd":"10"}
O={"empSeqno":"123","empBusiNm":"테스트 대기업","empWantedTitle":"생산기술","empWantedStdt":"20261201","empWantedEndt":"20261215","coClcdNm":"대기업","empWantedTypeNm":"정규직","empWantedHomepgDetail":"https://www.work24.go.kr/example"}
class PrivateJobsTests(unittest.TestCase):
    def test_general(self):
        j=normalize(G,GENERAL,NOW)
        self.assertEqual((j["id"],j["pay"],j["start"],j["registered_date"],j["deadline"]),("work24_general:W123",5500,"","2026-12-01","2026-12-15"))
        self.assertEqual(j["career_type"],"신입")
        self.assertIsNotNone(j["education"])
    def test_open(self):
        j=normalize(O,OPEN,NOW)
        self.assertEqual((j["id"],j["company_type"],j["start"],j["deadline"]),("work24_open:123","대기업","2026-12-01","2026-12-15"))
        self.assertTrue(j["private_sector"])
        self.assertIsNone(j["pay"])
    def test_pay_no_guess(self):
        for k,s in (("월급","300만원"),("연봉","3000~5000만원"),("연봉","회사내규"),("연봉","5000만원 이상")):
            self.assertIsNone(pay_value(k,s))
    def test_unverified_dates(self):
        self.assertEqual(normalize({**G,"closeDt":"채용시까지"},GENERAL,NOW)["deadline"],"")
        with self.assertRaises(ValueError):normalize({**O,"empWantedEndt":"20261101"},OPEN,NOW)
    def test_xml(self):
        r,t=parse_xml(b"<wantedRoot><total>1</total><wanted><wantedAuthNo>W123</wantedAuthNo></wanted></wantedRoot>",GENERAL)
        self.assertEqual((r,t),([{"wantedAuthNo":"W123"}],1))
        r,t=parse_xml(b"<dhsOpenEmpInfoList><total>0</total></dhsOpenEmpInfoList>",OPEN)
        self.assertEqual((r,t),([],0))
        for raw in (b"<error/>",b"<!DOCTYPE x><wantedRoot/>",b"<wantedRoot><total>1</total></wantedRoot>"):
            with self.assertRaises(ValueError):parse_xml(raw,GENERAL)
    def test_dedup_and_bounds(self):
        calls=[]
        def fetch(k,kind,params,page):
            calls.append(page)
            return ([{**O,"empSeqno":str(i)} for i in range(100)],1000)
        rows,total=collect_pages("mock",OPEN,NOW,fetch)
        self.assertEqual(calls,[1,2,3])
        self.assertEqual(len(rows),100)
        self.assertEqual(total,1000)
    def test_disabled(self):
        d={"jobs":[{"id":"legacy"}],"updated_at":None}
        run(d,NOW,{"WORK24_JOBS_API_KEY":"secret"},lambda *_:self.fail("unapproved request"))
        self.assertEqual(d["jobs"],[{"id":"legacy"}]);self.assertIsNone(d["updated_at"])
        self.assertTrue(all(v["status"].startswith("건너뜀") for v in d["collection"]["sources"].values()))
    def test_failure_preserves(self):
        d={"jobs":[{"id":"legacy"}],"updated_at":None}
        def fail(*args):raise TimeoutError("secret")
        run(d,NOW,{"WORK24_OPEN_API_KEY":"secret","WORK24_OPEN_REDISTRIBUTION_ALLOWED":"true"},fail)
        self.assertEqual(d["jobs"],[{"id":"legacy"}]);self.assertEqual(d["collection"]["sources"][OPEN]["error_type"],"TimeoutError")
    def test_approved_mock(self):
        d={"jobs":[{"id":"legacy"}],"updated_at":None}
        run(d,NOW,{"WORK24_OPEN_API_KEY":"mock","WORK24_OPEN_REDISTRIBUTION_ALLOWED":"true"},lambda *_:([O],1))
        self.assertEqual(len(d["jobs"]),2)
        self.assertEqual(d["collection"]["sources"][OPEN]["fetched_count"],1)
    def test_credentials_in_link(self):
        with self.assertRaises(ValueError):normalize({**G,"wantedInfoUrl":"https://www.work24.go.kr/?authKey=secret"},GENERAL,NOW)
if __name__=="__main__":unittest.main()
