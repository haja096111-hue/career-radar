import unittest
from scripts.domestic_ats_probe import summarize
class DomesticATSProbeTests(unittest.TestCase):
    def test_counts_only(self):
        row={"id":1,"title":"Automation Engineer","location":{"name":"Seoul, South Korea"},"absolute_url":"https://www.coupang.jobs/kr/jobs/?gh_jid=1"}
        d=summarize("coupang",{"jobs":[row],"meta":{"total":1}})
        self.assertEqual(d["korea_technical_title_candidates"],1)
        self.assertEqual(d["publication"],"not_authorized")
        self.assertNotIn("Automation Engineer",str(d))
        row["absolute_url"]="https://evil.test/1"
        with self.assertRaises(ValueError):summarize("coupang",{"jobs":[row],"meta":{"total":1}})
