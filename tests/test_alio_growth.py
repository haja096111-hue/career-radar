import datetime as dt, tempfile, pathlib, unittest
import openpyxl
from scripts.collect import KST
from scripts.alio_growth import workbook_rows
NOW=dt.datetime(2026,12,3,tzinfo=KST)
class AlioGrowthTests(unittest.TestCase):
    def book(self,title,unit,headers,rows,kind):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"data.xlsx";w=openpyxl.Workbook();s=w.active;s.title=title;s.append([unit]);s.append(headers)
            for i in range(101):
                for r in rows:s.append([f"기관{i}","부처",None]+r)
            w.save(p);w.close();return workbook_rows(kind,p,NOW)
    def test_staff_current_year_and_zero(self):
        r=self.book("1. 임직원 수","명",["기관명","주무부처","상위기관","항목","2025년","2026년"],[["정규직-일반정규직-현원-계",0,5]],"staff")
        self.assertEqual({(x["value"],x["basis"]) for x in r},{(0,"actual"),(5,"unspecified")})
    def test_funding_not_sales(self):
        r=self.book("수입지출현황(고유사업)","백만원",["기관명","주무부처","상위기관","항목","2025년"],[["수입 > 수입합계",25]],"income")
        self.assertEqual({(x["metric"],x["value"]) for x in r},{("public_funding_receipts",25000000)})
    def test_welfare_categories_separate(self):
        r=self.book("1. 예산상 복리후생비","천원",["기관명","주무부처","상위기관","구분","항목","2025년"],[["정규직(일반정규직)","급여성 > 보육비",2],["정규직(일반정규직)","비급여성 > 보육비",3]],"welfare")
        self.assertEqual({x["value"] for x in r},{2000,3000});self.assertEqual(len({x["scope"] for x in r}),2)
    def test_sex_scope_separate(self):
        r=self.book("4. 일가정-유연근무현황","명",["기관명","주무부처","상위기관","항목","2025년 남","2025년 여"],[["원격근무제-전체-계-인원수",3,5]],"balance")
        self.assertEqual(len({x["scope"] for x in r}),2)
