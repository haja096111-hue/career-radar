import csv,datetime as dt,io,json,unittest
from scripts.international_evidence import benefit_mentions,BOARDS,UK_IDS,UK_DATA,lever_row,uk_rows,collect,salary,sec_rows,KST

def posting(board,ident="12345678-1234-1234-1234-123456789abc"):
    return {"id":ident,"text":"Automation Engineer","categories":{"location":"Seoul","commitment":"Full-time"},"country":"KR","hostedUrl":"https://jobs.lever.co/"+board+"/"+ident,"salaryRange":{"currency":"USD","interval":"per-year","min":100000,"max":130000},"description":"private irrelevant text"}
def uk_csv():
    out=io.StringIO();w=csv.DictWriter(out,fieldnames=["EmployerName","EmployerId","CompanyNumber","DiffMeanHourlyPercent","DiffMedianHourlyPercent","MaleBonusPercent","FemaleBonusPercent","EmployerSize","ResponsiblePerson"]);w.writeheader()
    for i,n in UK_IDS.items():w.writerow({"EmployerId":i,"EmployerName":n,"CompanyNumber":"00123456","DiffMeanHourlyPercent":"12.3","DiffMedianHourlyPercent":"-4.5","MaleBonusPercent":"90","FemaleBonusPercent":"80","EmployerSize":"1000 to 4999","ResponsiblePerson":"DO NOT RETAIN"})
    return out.getvalue().encode()
class InternationalEvidenceTests(unittest.TestCase):
    def test_metadata_salary_and_origin(self):
        r=posting("zoox");p=lever_row("zoox",r)
        self.assertEqual(p["salary_range"]["min"],100000);self.assertEqual(p["country"],"KR")
        self.assertNotIn("description",p)
        r["hostedUrl"]="https://example.org/x";self.assertRaises(ValueError,lever_row,"zoox",r)
        r=posting("zoox");r["salaryRange"]["currency"]="";self.assertIsNone(salary(r))
    def test_uk_legal_identity_and_privacy(self):
        d=uk_rows(uk_csv());self.assertEqual(len(d),len(UK_IDS));self.assertEqual(d[0]["median_hourly_gap_percent"],-4.5)
        self.assertNotIn("DO NOT RETAIN",json.dumps(d));self.assertNotIn("ResponsiblePerson",json.dumps(d))
        self.assertRaises(ValueError,uk_rows,uk_csv().replace(b"SIEMENS PLC",b"WRONG LEGAL ENTITY"))
    def test_failed_source_retains_previous_and_contact_gate(self):
        now=dt.datetime(2026,12,11,tzinfo=KST);calls=[]
        def fetch(url,*args):
            calls.append(url)
            if url==UK_DATA:return uk_csv()
            b=url.split("/postings/")[1].split("?")[0];return json.dumps([posting(b)]).encode()
        a=collect({},now,fetch=fetch,force=True,sleep=lambda _:None)
        self.assertEqual(len(calls),len(BOARDS)+1);self.assertEqual(len(a["boards"]),len(BOARDS));self.assertTrue(all(s["status"]=="contact_required" for k,s in a["states"].items() if k.startswith("sec:")))
        calls.clear()
        b=collect(a,now,fetch=fetch,sleep=lambda _:None);self.assertEqual(calls,[]);self.assertEqual(a,b)
        def failure(*args):raise TimeoutError()
        c=collect(a,now,fetch=failure,force=True,sleep=lambda _:None)
        self.assertEqual(c["boards"],a["boards"]);self.assertEqual(c["uk"],a["uk"]);self.assertEqual(c["states"]["uk:2025"]["status"],"failed_retained")
    def test_sec_period_and_legal_id(self):
        row={"start":"2024-01-01","end":"2024-12-31","filed":"2025-02-14","form":"10-K","accn":"0001024478-25-000001","val":100}
        quarter={**row,"start":"2024-10-01","val":900}
        raw=json.dumps({"cik":1024478,"facts":{"us-gaap":{"Revenues":{"units":{"USD":[row,quarter]}}}}}).encode()
        d=sec_rows("0001024478",raw);self.assertEqual(d[0]["value"],100);self.assertRaises(ValueError,sec_rows,"0000773840",raw)

    def test_benefits_scope_and_negative(self):
        row={"lists":[{"text":"Benefits:","content":"<li>Medical insurance</li><li>Paid time off</li><li>No pension plan</li><li>401(k)</li><li>Stock options subject to eligibility</li>"},{"text":"Requirements","content":"<li>Tuition reimbursement</li>"}]}
        self.assertEqual(benefit_mentions(row),["health_insurance","paid_leave","retirement"])
        self.assertEqual(benefit_mentions({"descriptionPlain":"Medical insurance"}),[])
