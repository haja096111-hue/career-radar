import datetime as dt, tempfile, pathlib, sqlite3, unittest, json, io, zipfile
from scripts.compensation import amount, record, local_rows, alio_rows, dart_records, dart_companies, refresh_source, link_records, job_rows, validate_records, summary, build_sqlite, KST
NOW=dt.datetime(2026,12,3,19,tzinfo=KST)
class CompensationTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(amount("50,000","천원"),50000000)
        self.assertEqual(amount("5,000","만원"),50000000)
        self.assertEqual(amount("50000000","원"),50000000)
        for x in ("-","미확인",None,0,True,"5000~6000"):
            self.assertIsNone(amount(x,"만원"))
    def test_record_basis(self):
        a=record("alio","기관",2025,"entry",45000000,NOW)
        b=record("alio","기관",2025,"average",45000000,NOW)
        self.assertNotEqual(a["id"],b["id"]);self.assertEqual(a["employer_key"],b["employer_key"])
    def test_local_workbook(self):
        import openpyxl
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"a.xlsx";w=openpyxl.Workbook();s=w.active;s.title="2025"
            s.append(["기관명","설립지자체","기관유형","1인당 평균임금","직원수","기본급","급여성복리후생비","제수당","성과급"])
            for i in range(100):s.append(["기관"+str(i),"부산","출연기관",50000000,10,400000000,0,0,100000000])
            w.save(p);rows=local_rows(p,NOW);self.assertEqual(len(rows),100)
            self.assertEqual(rows[0]["amount_krw"],50000000);self.assertEqual(rows[0]["components"]["organization_total_krw"]["성과급"],100000000)
    def test_alio_workbook(self):
        import openpyxl
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"alio.xlsx";w=openpyxl.Workbook();a=w.active;a.title="1. 직원평균보수";b=w.create_sheet("2. 신입사원초임")
            for sheet,kind in ((a,"average"),(b,"entry")):
                sheet.append(["(단위: 천원, 명)"])
                header=["기관명","기관유형","주무부처"]+(["구분"] if kind=="average" else [])+["항목","2025년","2026년","상위기관"]
                sheet.append(header)
                for i in range(100):
                    prefix=["기관"+str(i),"공기업","부처"]+(["정규직(일반정규직)"] if kind=="average" else [])
                    sheet.append(prefix+["기본급",30000,31000,None]);sheet.append(prefix+["성과상여금",1000,1100,None]);sheet.append(prefix+["1인당 평균 보수액" if kind=="average" else "합계",45000,46000,None])
            w.save(p);r=alio_rows(p,NOW)
            self.assertEqual(len(r),400)
            self.assertEqual(next(x for x in r if x["year"]==2025)["amount_krw"],45000000)
            self.assertTrue(all(x["basis"]=="unspecified" for x in r if x["year"]==2026))
            self.assertEqual(r[0]["components"]["per_person_krw"]["성과상여금"],1000000)
    def test_dart_segment(self):
        raw={"status":"000","list":[{"corp_code":"12345678","corp_name":"테스트","stlm_dt":"2025-12-31","jan_salary_am":"90,000,000","rcept_no":"20260320000001","fo_bbm":"제조","sexdstn":"남","sm":"10"}]}
        r=dart_records(raw,"12345678",2025,NOW)[0]
        self.assertEqual(r["amount_krw"],90000000);self.assertEqual(r["scope"],"제조 / 남");self.assertEqual(r["kind"],"dart_segment")
        self.assertEqual(dart_records(raw,"12345678",2024,NOW),[])
    def test_dart_corp_zip(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("CORPCODE.xml","<result><list><corp_code>12345678</corp_code><corp_name>테스트</corp_name><stock_code>123456</stock_code></list></result>")
        self.assertEqual(dart_companies(b.getvalue())["테스트"],[("테스트","12345678")])
    def test_failure_retention(self):
        rows=[record("alio","기관",2025,"entry",45000000,NOW)];states={}
        def fail():raise TimeoutError("secret")
        self.assertEqual(refresh_source(rows,states,"alio",NOW,fail),rows)
        self.assertEqual(states["alio"]["status"],"failed_retained")
        self.assertEqual(refresh_source(rows,states,"dart",NOW,lambda:self.fail("disabled"),False),rows)
        self.assertEqual(states["dart"]["status"],"skipped")
    def test_job_separation(self):
        d={"jobs":[{"id":"a","company":"기관","title":"공고","url":"https://example.org/a","pay":None},{"id":"b","company":"기관","title":"공고","url":"https://example.org/b","pay":5500,"verified_at":"2026-12-03"}]}
        r=job_rows(d,NOW);self.assertEqual(len(r),1);self.assertEqual(r[0]["amount_krw"],55000000);self.assertEqual(r[0]["basis"],"listing");self.assertIsNone(d["jobs"][0]["pay"])
    def test_link_ambiguity(self):
        r=record("local","기관",2025,"local_average",50000000,NOW)
        d={"monitoring":{"employers":[{"id":"1","name":"기관"},{"id":"2","name":"기관(주)"}]}}
        link_records([r],d);self.assertIsNone(r["monitor_id"])
    def test_sqlite(self):
        r=record("alio","기관",2025,"entry",45000000,NOW);c={"records":[r],"sources":{}}
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"comp.sqlite";build_sqlite(c,p)
            with sqlite3.connect(p) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(),("ok",))
                self.assertEqual(json.loads(db.execute("SELECT record_json FROM compensation").fetchone()[0]),r)
        self.assertEqual(summary([r])["records"],1)
        with self.assertRaises(ValueError):validate_records([r,r])
if __name__=="__main__":unittest.main()
