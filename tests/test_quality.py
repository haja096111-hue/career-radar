import datetime as dt, pathlib, tempfile, unittest
from scripts.quality import audit, status, detail_identity, allowed_url, verify, KST
from scripts.database import migrate
from scripts.public_jobs import csv_jobs
NOW=dt.datetime(2026,12,3,12,tzinfo=KST)
def j(i,**kw):
    a={"id":i,"company":"테스트 기업","title":"기계직","url":"https://job.alio.go.kr/recruitview.do?idx=123","source":"테스트","source_id":"alio_jobs","collection_method":"manual","start":"2026-12-01","deadline":"2026-12-10","verified_at":"2026-12-03","pay":None}
    a.update(kw);return a
def base(*rows):
    d={"jobs":list(rows),"collection":{"sources":{}}};return migrate(d,d,NOW)
def run(d):return audit(d,NOW,check_links=False)
class QualityTests(unittest.TestCase):
    def test_confirmed_duplicate(self):
        d=run(base(j("a"),j("b",collection_method="api")))
        self.assertEqual(d["quality"]["summary"]["display_jobs"],1)
        self.assertEqual(len(d["jobs"]),2)
        self.assertEqual(d["quality"]["duplicates"][0]["representative"],"b")
        self.assertTrue(verify(d))
    def test_generic_link_not_duplicate(self):
        d=run(base(j("a",url="https://job.alio.go.kr/recruit.do",source_id="alio_csv"),j("b",url="https://job.alio.go.kr/recruit.do",source_id="alio_csv")))
        self.assertEqual(d["quality"]["summary"]["display_jobs"],2)
        self.assertEqual(d["quality"]["candidates"][0]["kind"],"duplicate_candidate")
    def test_conflicting_conditions(self):
        d=run(base(j("a",region="부산"),j("b",region="서울")))
        self.assertEqual(d["quality"]["summary"]["suppressed_rows"],0)
    def test_repost(self):
        d=run(base(j("a"),j("b",title="(재공고) 기계직",deadline="2026-12-12")))
        self.assertEqual(d["quality"]["candidates"][0]["kind"],"repost_candidate")
    def test_time_and_stale(self):
        self.assertEqual(status(j("a",deadline="2026-12-03",deadline_time="10:00"),NOW)[0],"closed_by_time")
        self.assertEqual(status(j("a",deadline="2026-12-03"),NOW)[0],"due_time_unknown")
        self.assertEqual(status(j("a",last_seen_at="2026-11-30T12:00:00+09:00"),NOW)[0],"stale_open_unknown")
        self.assertEqual(status(j("a",start="",source_status="진행중"),NOW)[0],"source_open_start_unknown")
        self.assertIn("registration_after_deadline",status(j("a",start="",deadline="2026-11-17",registered_date="2026-11-18"),NOW)[1])
    def test_conflict_and_missing(self):
        d=run(base(j("a",start="2026-12-05",source_status="진행중")))
        self.assertEqual(d["jobs"][0]["quality"]["phase"],"conflict")
        self.assertIn("pay",d["jobs"][0]["quality"]["missing_fields"])
    def test_detail_link_identity(self):
        self.assertIsNone(detail_identity("https://job.alio.go.kr/recruit.do"))
        self.assertEqual(detail_identity("https://m.saramin.co.kr/job-search/view?rec_idx=123"),"saramin:123")
        self.assertFalse(allowed_url("https://saramin.co.kr.evil.example/"))
        self.assertFalse(allowed_url("http://job.alio.go.kr/recruit.do"))
    def test_link_checks_cached(self):
        d=base(j("a"),j("b"))
        calls=[]
        def check(url):calls.append(url);return {"status":"not_found","http":404}
        audit(d,NOW,checker=check)
        self.assertEqual(len(calls),1)
        self.assertIn("link_not_found",d["jobs"][0]["quality"]["flags"])
        audit(d,NOW,d,check_links=False)
        self.assertEqual(d["quality"]["links"][d["jobs"][0]["url"]]["http"],404)
    def test_history_deadline(self):
        old=base(j("a"))
        d=migrate({"jobs":[j("a",deadline="2026-12-11")],"collection":{"sources":{}}},old,NOW)
        run(d)
        self.assertEqual(d["quality"]["summary"]["deadline_change_records"],1)
    def test_csv_collision_keeps_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"a.csv"
            p.write_text("기관명,제목,등록일,마감일,상태\n기관,기계,2026-12-01,2026-12-10,진행중\n기관,기계,2026-12-01,2026-12-10,진행중\n기관,기계,2026-12-01,2026-12-11,진행중\n",encoding="utf-8")
            rows,total=csv_jobs(p,NOW)
            self.assertEqual((len(rows),total),(2,3))
            self.assertTrue(all(r["source_collision"] for r in rows))
if __name__=="__main__":unittest.main()
