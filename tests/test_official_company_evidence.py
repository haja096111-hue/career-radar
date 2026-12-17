import copy,json,unittest
from pathlib import Path
from scripts.official_company_evidence import check
class OfficialEvidenceTests(unittest.TestCase):
    def setUp(self):self.d=json.loads(Path("config/official-company-evidence.json").read_text(encoding="utf-8"))
    def test_real_catalog(self):
        self.assertEqual(len(check(self.d)["rows"]),16)
        self.assertEqual(sum(len(r["facts"]) for r in self.d["rows"]),9)
    def test_scope_and_untrusted_origin(self):
        d=copy.deepcopy(self.d);d["rows"][0]["career"]="https://evil.example/";self.assertRaises(ValueError,check,d)
        d=copy.deepcopy(self.d);next(x for r in d["rows"] for x in r["facts"] if x["label"]=="중위 직원 연간 총보상")["scope"]="한국 신입 연봉";self.assertRaises(ValueError,check,d)
        d=copy.deepcopy(self.d);d["rows"][0]["automation"]="enabled";self.assertRaises(ValueError,check,d)

    def test_report_pay_and_welfare_scope(self):
        r=next(r for r in self.d["rows"] if r["id"]=="kr-samsung-electronics")
        pay=next(x for x in r["facts"] if x["label"]=="직원 1인 연간 평균 보상")
        self.assertEqual((pay["value"],pay["currency"],pay["report_page"]),(158000000,"KRW",251))
        d=copy.deepcopy(self.d);r=next(r for r in d["rows"] if r["id"]=="kr-samsung-electronics")
        r["facts"][0]["scope"]="신입초임";self.assertRaises(ValueError,check,d)
        d=copy.deepcopy(self.d);r=next(r for r in d["rows"] if r["id"]=="kr-samsung-electronics")
        r["facts"][1]["unit"]="KRW";self.assertRaises(ValueError,check,d)
