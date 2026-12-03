import datetime as dt, pathlib, tempfile, unittest, sqlite3
from scripts.collect import KST
from scripts.growth import *
NOW=dt.datetime(2026,12,3,tzinfo=KST)
def sample(m,v,y=2025,scope="CFS"):
    return row("dart_finance","code","회사",y,m,v,scope,"actual",DART,NOW.isoformat())
class GrowthTests(unittest.TestCase):
    def test_signed_zero_missing(self):
        self.assertEqual(num("-1,000"),-1000);self.assertEqual(num("0"),0)
        for x in (None,"-","미공시",True,"NaN"):self.assertIsNone(num(x))
    def test_yoy_and_ratios(self):
        a=[sample("revenue",100,2024),sample("revenue",120),sample("operating_profit",-12),sample("equity",50),sample("liabilities",75)]
        r=calculations(a);v={x["metric"]:x["value"] for x in r}
        self.assertEqual(v,{"revenue_yoy":20,"operating_margin":-10,"debt_equity":150});validate(a+r)
    def test_no_mixed_scope_or_zero_denominator(self):
        self.assertEqual(calculations([sample("revenue",0,2024),sample("revenue",120),sample("equity",50,scope="OFS"),sample("liabilities",75)]),[])
    def test_seoul_csv(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"a.csv";p.write_bytes("구분,자산,부채,자본,수익,비용,순이익\n2025년,100,40,60,80,80,0\n".encode("cp949"))
            r=seoul_rows(p,NOW);self.assertEqual(len(r),6);self.assertEqual(next(x["value"] for x in r if x["metric"]=="assets"),100000000);self.assertNotIn("revenue",{x["metric"] for x in r})
    def test_compensation_scope(self):
        p=dict(id="pay1",kind="local_average",employer_key="a",company="기관",year=2025,scope="출연",basis="actual",source_url=SEOUL,observed_at=NOW.isoformat(),staff=10,components={"organization_total_krw":{"급여성복리후생비":20000}})
        r=compensation_rows({"compensation":{"records":[p]}});self.assertEqual({x["metric"] for x in r},{"staff","payroll_welfare_total"})
    def test_failure_retains(self):
        r=sample("revenue",120);old={"growth":{"records":[r],"sources":{}}}
        g=refresh({},old,NOW,"/nonexistent");self.assertIn(r,g["records"]);self.assertEqual(g["sources"]["seoul_finance"]["status"],"failed_retained")
    def test_dart_currency_and_period(self):
        x=dict(rcept_no="12345678901234",bsns_year="2025",reprt_code="11011",fs_div="CFS",currency="KRW",sj_div="IS",account_nm="매출액",thstrm_dt="2025.01.01 ~ 2025.12.31",thstrm_amount="120",frmtrm_dt="2024.01.01 ~ 2024.12.31",frmtrm_amount="100")
        r=dart_financial({"status":"000","list":[x,{**x,"currency":"USD"}]},"a","회사",2025,NOW);self.assertEqual(len(r),2);self.assertEqual({x["year"] for x in r},{2024,2025})
    def test_sqlite(self):
        r=[sample("revenue",120)];g={"records":r,"sources":{}}
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"growth.sqlite";sqlite_build(g,p)
            with sqlite3.connect(p) as c:self.assertEqual(c.execute("SELECT count(*) FROM evidence").fetchone(),(1,))
    def test_conflicting_duplicate(self):
        with self.assertRaises(ValueError):unique([sample("revenue",100),sample("revenue",200)])
