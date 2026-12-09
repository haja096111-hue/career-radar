import datetime as dt,json,unittest
from scripts.private_pay import parse,run,positive
from scripts.collect import KST
NOW=dt.datetime(2026,12,9,tzinfo=KST)
CR="1234567890123"
def payload(**kw):
    return json.dumps({"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":{"item":[{"crno":CR,"corpNm":"삼성전자","enpPn1AvgSlryAmt":"100000000","enpEmpeCnt":"100","empeAvgCnwkTermCtt":"10년","fssCorpChgDtm":"2026/11/01",**kw}]}}}}).encode()
class PrivatePayTest(unittest.TestCase):
    def test_no_inferred_annual_pay(self):
        r=parse(payload(),CR)[0];self.assertEqual(r["amount_raw"],"100000000");self.assertIsNone(r["unit"]);self.assertIsNone(r["period"]);self.assertNotIn("amount_krw",r)
    def test_zero_missing(self):
        self.assertIsNone(positive("0"));self.assertIsNone(positive("-1"));self.assertIsNone(parse(payload(enpPn1AvgSlryAmt="0"),CR)[0]["amount_raw"])
    def test_legal_id_mismatch(self):
        with self.assertRaises(ValueError):parse(payload(crno="1234567890124"),CR)
    def test_retention(self):
        d={"corporate_evidence":{"affiliates":{"records":[{"crno":CR,"name":"삼성전자","group":"삼성"}]}}};inv={"rows":[{"crno":CR,"priority":"technical_industry"}]}
        out=run(d,inv,{},"test-key",NOW,fetch=lambda *a:payload());self.assertEqual(out["summary"]["positive_this_run"],1);self.assertEqual(out["summary"]["verified_annual_pay"],0)
        def fail(*a):raise TimeoutError()
        new=run(d,inv,out,"test-key",NOW+dt.timedelta(days=31),fetch=fail);self.assertEqual(new["companies"],out["companies"]);self.assertEqual(new["summary"]["failed"],1)
