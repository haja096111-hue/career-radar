import datetime as dt,json,unittest
from scripts.private_finance_history import run
from scripts.collect import KST
CR="1234567890123"
NOW=dt.datetime(2026,12,9,tzinfo=KST)
D={"corporate_evidence":{"affiliates":{"records":[{"crno":CR,"name":"삼성전자","group":"삼성"}]}}}
I={"rows":[{"crno":CR,"priority":"technical_industry"}]}
def mock(url,params):
    return json.dumps({"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":{"item":[{"crno":params["crno"],"bizYear":params["bizYear"],"fnclDcd":"1","fnclDcdNm":"별도","curCd":"KRW","basDt":params["bizYear"]+"1231","enpSaleAmt":"100","enpBzopPft":"-5"}]}}}}).encode()
class FinanceHistoryTest(unittest.TestCase):
    def test_three_years_no_unsafe_growth(self):
        out=run(D,I,{},"key-test",NOW,fetch=mock)
        self.assertEqual(out["summary"]["companies_all_three_years"],1)
        self.assertEqual(out["summary"]["records"],3)
        self.assertEqual(out["summary"]["verified_growth_rates"],0)
        self.assertEqual(out["companies"][CR]["records"][0]["amounts"]["operating_profit"],"-5")
    def test_failure_retains_and_cache(self):
        out=run(D,I,{},"key-test",NOW,fetch=mock)
        def fail(*a):raise TimeoutError()
        cached=run(D,I,out,"key-test",NOW+dt.timedelta(days=1),fetch=fail)
        self.assertEqual(cached["summary"]["attempted"],0)
        new=run(D,I,out,"key-test",NOW+dt.timedelta(days=91),fetch=fail)
        self.assertEqual(new["summary"]["failed"],3)
        self.assertEqual(new["companies"],out["companies"])
    def test_limit_and_unique_id(self):
        self.assertEqual(run(D,I,{},"key-test",NOW,limit=1,fetch=mock)["summary"]["attempted"],1)
        d={"corporate_evidence":{"affiliates":{"records":D["corporate_evidence"]["affiliates"]["records"]*2}}}
        self.assertEqual(run(d,I,{},"key-test",NOW,fetch=mock)["summary"]["eligible"],0)

    def test_unattempted_company_years_precede_expired_refresh(self):
        start=dt.datetime(2026,6,1,tzinfo=KST)
        first=run(D,I,{},"key-test",start,limit=1,fetch=mock)
        next_run=run(D,I,first,"key-test",start+dt.timedelta(days=91),limit=1,fetch=mock)
        self.assertEqual(next_run["summary"]["records"],2)
        self.assertEqual({r["year"] for r in next_run["companies"][CR]["records"]},{2025,2024})
