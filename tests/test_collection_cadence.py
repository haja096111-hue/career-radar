import datetime as dt
import unittest
from urllib.error import HTTPError,URLError
from scripts.collect import KST
from scripts.collection_cadence import plan
from scripts.transport_retry import once
from scripts.cleaneye_jobs import rows,AmbiguousEmptyResponse

NOW=dt.datetime(2026,12,11,8,tzinfo=KST)
def snapshot(days=0):
    state={"last_success_at":(NOW-dt.timedelta(days=days)).isoformat()}
    return {"compensation":{"sources":{k:dict(state) for k in ("alio","local")}},
            "growth":{"sources":{k:dict(state) for k in ("alio_staff","alio_income","alio_welfare","alio_balance","alio_policy","seoul_finance","alio_financial_statements")}}}

class CadenceTests(unittest.TestCase):
    def test_cached_due_and_manual(self):
        self.assertFalse(plan(snapshot(),NOW)["heavy_due"])
        self.assertTrue(plan(snapshot(7),NOW)["heavy_due"])
        self.assertTrue(plan(snapshot(-1),NOW)["heavy_due"])
        self.assertTrue(plan(snapshot(),NOW,True)["heavy_due"])
        self.assertTrue(plan({},NOW)["heavy_due"])
    def test_incomplete_catalogue_keeps_rotating(self):
        d=snapshot();d["growth"]["sources"]["alio_financial_statements"]["coverage"]={"catalog_total":355,"attempted_count":354}
        self.assertEqual(plan(d,NOW)["reason"],"coverage_incomplete")
        d["growth"]["sources"]["alio_financial_statements"]["coverage"]["attempted_count"]=355
        self.assertFalse(plan(d,NOW)["heavy_due"])
    def test_retry_once_only(self):
        calls=[]
        def fail():
            calls.append(1)
            if len(calls)==1:raise URLError("temporary")
            return 7
        self.assertEqual(once(fail,lambda x:None),7)
        self.assertEqual(len(calls),2)
        for code in (400,401,403,429):
            calls=[]
            def bad():
                calls.append(1);raise HTTPError("https://example.org",code,"",{},None)
            with self.assertRaises(HTTPError):once(bad,lambda x:None)
            self.assertEqual(len(calls),1)
    def test_ambiguous_empty_is_not_success(self):
        with self.assertRaises(AmbiguousEmptyResponse):rows(b"<response><resultCode>03</resultCode></response>",True)
        self.assertEqual(rows(b"<response><resultCode>03</resultCode><resultMsg>NO_DATA</resultMsg></response>",True),[])
