import copy
import datetime as dt
import json
import pathlib
import sqlite3
import tempfile
import unittest
from scripts.database import migrate, validate, build_sqlite, origin, KST

NOW=dt.datetime(2026,12,3,12,tzinfo=KST)
LATER=NOW+dt.timedelta(days=1)

def job(i="legacy-1",company="테스트 기계",**kwargs):
    return {"id":i,"company":company,"title":"설비","url":"https://example.com/"+i,
            "source":"수동 조사","collection_method":"manual","start":"2026-12-01",
            "deadline":"2026-12-10","verified_at":"2026-12-03","pay":None,**kwargs}

def snapshot(*jobs):return {"jobs":list(jobs),"updated_at":None,"collection":{"sources":{}}}
def initial(*jobs):
    d=snapshot(*jobs)
    return migrate(d,d,NOW)

class DatabaseTests(unittest.TestCase):
    def test_legacy_migration_preserves_bookmark_ids_and_dates(self):
        old=snapshot(job())
        d=migrate(old,old,NOW)
        j=d["jobs"][0]
        self.assertEqual(j["id"],"legacy-1")
        self.assertEqual(j["first_seen_date"],"2026-12-03")
        self.assertIsNone(j["first_seen_at"])
        self.assertIsNone(j["last_seen_at"])
        self.assertEqual(j["last_confirmed_date"],"2026-12-03")
        self.assertEqual(d["database"]["changes"][0]["kind"],"imported")
        self.assertEqual(migrate(d,d,LATER),d)
        self.assertNotIn("company_id",old["jobs"][0])

    def test_exact_name_company_identity(self):
        d=initial(job("a"),job("b","테스트  기계"),job("c","테스트 기계 주식회사"))
        self.assertEqual(len(d["database"]["companies"]),2)
        self.assertEqual(d["jobs"][0]["company_id"],d["jobs"][1]["company_id"])
        self.assertNotEqual(d["jobs"][1]["company_id"],d["jobs"][2]["company_id"])

    def test_source_provenance(self):
        d=initial(job(url="https://job.alio.go.kr/recruitview.do?idx=1",evidence="https://www.jobkorea.co.kr/Recruit/1"))
        refs=d["jobs"][0]["source_refs"]
        self.assertEqual([(r["source_id"],r["relation"]) for r in refs],[("alio_jobs","listing"),("jobkorea","evidence")])
        self.assertEqual(origin("https://saramin.co.kr.example.com/"),"web:saramin.co.kr.example.com")

    def test_update_history_and_absent_preserved(self):
        old=initial(job("a"),job("b"))
        new=snapshot(job("a",deadline="2026-12-15",verified_at="2026-12-04"),job("c"))
        d=migrate(new,old,LATER)
        self.assertEqual(len(d["jobs"]),3)
        self.assertEqual(len(d["database"]["changes"]),4)
        changes=[c for c in d["database"]["changes"] if c["kind"]=="updated"]
        self.assertEqual(changes[0]["fields"]["deadline"],{"before":"2026-12-10","after":"2026-12-15"})
        self.assertEqual(d["jobs"][0]["first_seen_date"],"2026-12-03")
        self.assertEqual(d["jobs"][0]["last_confirmed_date"],"2026-12-04")
        self.assertEqual(migrate(d,d,LATER),d)

    def test_api_observations_and_attempt_history(self):
        old=initial(job())
        api=job("alio:99",collection_method="api",source_id="alio_jobs",last_seen_at=NOW.isoformat())
        cur=snapshot(api)
        cur["collection"]["sources"]["alio_jobs"]={"last_attempt_at":NOW.isoformat(),"status":"수집 성공","fetched_count":1,"job_count":1}
        d=migrate(cur,old,NOW)
        j=next(j for j in d["jobs"] if j["id"]=="alio:99")
        self.assertEqual(j["first_seen_at"],NOW.isoformat())
        self.assertEqual(d["database"]["runs"][0]["outcome"],"success")
        cur=copy.deepcopy(d)
        cur["collection"]["sources"]["alio_jobs"].update(last_attempt_at=LATER.isoformat(),status="수집 실패",error_type="TimeoutError")
        e=migrate(cur,d,LATER)
        self.assertEqual(len(e["database"]["runs"]),2)
        self.assertIsNone(e["database"]["runs"][-1]["fetched_count"])
        self.assertEqual(e["jobs"],d["jobs"])
        self.assertEqual(migrate(e,e,LATER),e)

    def test_invalid_fields_rejected(self):
        for kw in [{"start":"2026-02-30"},{"deadline":"2026-11-30"},{"deadline_time":"25:99"},{"pay":-5},{"url":"javascript:alert(1)"},{"url":"https://example.com/?serviceKey=secret"},{"last_seen_at":"2026-12-03T00:00:00"}]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                initial(job(**kw))

    def test_duplicate_and_orphan_rejected(self):
        with self.assertRaises(ValueError):initial(job(),job())
        d=initial(job());d["jobs"][0]["company_id"]="unknown"
        with self.assertRaises(ValueError):validate(d)

    def test_sqlite_integrity_and_json_equivalence(self):
        d=initial(job("a"),job("b"))
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"recruitment.sqlite"
            build_sqlite(d,p)
            with sqlite3.connect(p) as c:
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone(),("ok",))
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
                self.assertEqual([json.loads(x[0]) for x in c.execute("SELECT record_json FROM jobs ORDER BY id")],d["jobs"])
                self.assertEqual(c.execute("SELECT count(*) FROM job_sources").fetchone(),(2,))
                self.assertEqual(c.execute("SELECT count(*) FROM changes").fetchone(),(2,))
                self.assertEqual(c.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone(),("1.4",))

if __name__=="__main__":unittest.main()
