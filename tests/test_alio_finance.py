import datetime as dt,unittest
from scripts.collect import KST
from scripts.alio_finance import parse_table
from scripts.growth import calculations,validate
NOW=dt.datetime(2026,12,3,tzinfo=KST)
class FinanceTest(unittest.TestCase):
    def test_annual_only(self):
        e=dict(code="C0388",company="기관",kind="balance",url="https://alio.go.kr/item/itemReportTerm.do?apbaId=C0388&reportFormRootNo=3120",context="고유사업 요약 재무상태표(K-IFRS) (단위: 백만원)",rows=[["구분","2025년 결산","2026년 반기"],["자산총계","100","110"],["부채총계","60","70"],["자본총계","40","40"]])
        r=parse_table(e,NOW);self.assertEqual(len(r),3);self.assertEqual({x["year"] for x in r},{2025});self.assertEqual(calculations(r)[0]["value"],150);validate(r+calculations(r))
        for context in ("고유사업 요약 재무상태표(K-IFRS) (단위: 천원)","기금계정 요약 재무상태표(K-IFRS) (단위: 백만원)"):
            self.assertEqual(parse_table(dict(e,context=context),NOW),[])
    def test_policy_explicit_amount(self):
        import tempfile,pathlib,openpyxl
        from scripts.alio_growth import workbook_rows
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"policy.xlsx";w=openpyxl.Workbook();s=w.active;s.title="1-2. 휴직급여지급현황";s.append(["(단위: 명, 천원)"]);s.append(["기관명","주무부처","상위기관","구분","항목","2025년"])
            for i in range(101):
                s.append([str(i),"부처",None,"정규직","기관 고유지급금액",3]);s.append([str(i),"부처",None,"정규직","업무외 질병",2])
            s.append(["0","부처",None,"정규직","기관 고유지급금액",4])
            s2=w.create_sheet("2-3. 퇴직금가산지급현황");s2.append(["(단위: 명, 천원)"]);s2.append(["기관명","주무부처","상위기관","구분","항목","2025년"]);s2.append(["기관","부처",None,"정규직","기관 고유지급금액",6])
            w.save(p);r=workbook_rows("policy",p,NOW);self.assertEqual(len(r),101)
            self.assertEqual(len([x for x in r if x["metric"]=="leave_policy_payment" and x["value"]==3000]),100)
            self.assertEqual([x["value"] for x in r if x["metric"]=="retirement_policy_payment"],[6000])
            self.assertFalse(any(x["company"]=="0" for x in r))
