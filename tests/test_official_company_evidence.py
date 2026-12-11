import copy,json,unittest
from pathlib import Path
from scripts.official_company_evidence import check
class OfficialEvidenceTests(unittest.TestCase):
    def setUp(self):self.d=json.loads(Path("config/official-company-evidence.json").read_text(encoding="utf-8"))
    def test_real_catalog(self):
        self.assertEqual(len(check(self.d)["rows"]),12)
        self.assertEqual(sum(len(r["facts"]) for r in self.d["rows"]),7)
    def test_scope_and_untrusted_origin(self):
        d=copy.deepcopy(self.d);d["rows"][0]["career"]="https://evil.example/";self.assertRaises(ValueError,check,d)
        d=copy.deepcopy(self.d);next(x for r in d["rows"] for x in r["facts"] if x["label"]=="중위 직원 연간 총보상")["scope"]="한국 신입 연봉";self.assertRaises(ValueError,check,d)
        d=copy.deepcopy(self.d);d["rows"][0]["automation"]="enabled";self.assertRaises(ValueError,check,d)
