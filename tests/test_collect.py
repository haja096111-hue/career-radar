import datetime as dt
import json
import pathlib
import tempfile
import unittest
from scripts.collect import KST, KEYWORDS, atomic_write, collect, saramin_job

NOW = dt.datetime(2026,12,3,12,tzinfo=KST)
OLD = {"updated_at":"2026-12-02T08:07:00+09:00","status":"old","jobs":[{"id":"manual:1","source":"수동","title":"old manual"},{"id":"saramin:9","source":"사람인","title":"old api"}]}

def raw(i=1):
    return {"id":str(i),"company":{"detail":{"name":"테스트 기업"}},"position":{"title":"설비","location":{"name":"서울 &gt; 전체"}},
            "url":"https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx="+str(i),
            "opening-timestamp":int(NOW.timestamp()),"expiration-timestamp":int((NOW+dt.timedelta(days=2)).timestamp())}

class CollectionTests(unittest.TestCase):
    def test_no_key_retains_data(self):
        def no_call(*args): self.fail("disabled collector contacted network")
        for key, allowed in [("",True),("secret",False),("",False)]:
            with self.subTest(key=bool(key),allowed=allowed):
                d=collect(OLD,key,allowed,NOW,no_call)
                self.assertEqual(d["jobs"],OLD["jobs"])
                self.assertEqual(d["updated_at"],OLD["updated_at"])
                self.assertIn("건너뜀",d["collection"]["sources"]["saramin"]["status"])
    def test_check_only_no_attempt(self):
        d=collect(OLD,"secret",True,NOW,lambda *_:self.fail("network"),check_only=True)
        self.assertNotIn("attempted_at",d["collection"])
        self.assertEqual(d["jobs"],OLD["jobs"])
        self.assertEqual(d["updated_at"],OLD["updated_at"])
    def test_partial_failure_keeps_previous_snapshot(self):
        def fetch(key, keyword):
            if keyword==KEYWORDS[0]: return [raw()]
            raise TimeoutError("must not leak key")
        d=collect(OLD,"secret",True,NOW,fetch,delay=0)
        self.assertEqual(d["jobs"],OLD["jobs"])
        self.assertEqual(d["updated_at"],OLD["updated_at"])
        self.assertEqual(d["collection"]["sources"]["saramin"]["error_type"],"TimeoutError")
        self.assertNotIn("secret",json.dumps(d))
    def test_success_dedup_and_preservation(self):
        d=collect(OLD,"secret",True,NOW,lambda *_:[raw()],delay=0)
        self.assertEqual(len(d["jobs"]),3)
        self.assertEqual(d["updated_at"],NOW.isoformat())
        self.assertEqual(d["collection"]["sources"]["saramin"]["fetched_count"],1)
        self.assertEqual(d["jobs"][-1]["deadline_time"],"12:00")
        self.assertEqual(d["jobs"][-1]["region"],"서울 > 전체")
        self.assertEqual(len(OLD["jobs"]),2)
    def test_empty_success_is_not_data_loss(self):
        d=collect(OLD,"secret",True,NOW,lambda *_:[],delay=0)
        self.assertEqual(d["jobs"],[OLD["jobs"][0],{**OLD["jobs"][1],"source_id":"saramin","collection_method":"api"}])
        self.assertEqual(d["collection"]["sources"]["saramin"]["fetched_count"],0)
    def test_invalid_source(self):
        r=raw()
        r["url"]="https://saramin.co.kr.example.org/"
        with self.assertRaises(ValueError): saramin_job(r,NOW)
    def test_reverse_date(self):
        r=raw()
        r["expiration-timestamp"]=r["opening-timestamp"]-1
        with self.assertRaises(ValueError): saramin_job(r,NOW)
    def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/"jobs.json"
            atomic_write(path, OLD)
            self.assertEqual(json.loads(path.read_text()), OLD)
            self.assertEqual(len(list(path.parent.iterdir())),1)

if __name__ == "__main__":
    unittest.main()
