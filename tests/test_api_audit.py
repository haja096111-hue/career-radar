import datetime as dt
import json
import unittest
from scripts.api_audit import audit, renewal, xml_summary, CATALOG

class ApiAuditTest(unittest.TestCase):
    def test_inventory(self):
        rows=json.loads(CATALOG.read_text(encoding="utf-8"))["sources"]
        self.assertEqual(len(rows),34)
        self.assertEqual(len({r["secret"] for r in rows}),len(rows))
        self.assertTrue(all(r["cadence"]=="disabled" for r in rows if r["tier"]=="C"))
    def test_renewal(self):
        day=dt.date(2026,12,9)
        self.assertEqual(renewal(None,day)["renewal"],"unknown")
        self.assertEqual(renewal("2026-12-08",day)["renewal"],"expired")
        self.assertEqual(renewal("2027-01-01",day)["renewal"],"due")
    def test_missing_and_error(self):
        config={"sources":[{"secret":"MISSING","name":"A","tier":"S","cadence":"daily","probe":"a"},{"secret":"PRESENT","name":"B","tier":"S","cadence":"daily","probe":"b","permission":"ALLOW"}]}
        def fail(kind,key):
            raise ValueError(key)
        rows=audit(config,{"PRESENT":"sensitive-test-value"},dt.date(2026,12,9),fail)
        self.assertEqual(rows[0]["probe"],"missing_secret")
        self.assertEqual(rows[1]["probe"],"failed")
        self.assertFalse(rows[1]["redistribution_flag"])
        self.assertNotIn("sensitive-test-value",json.dumps(rows))
    def test_xml(self):
        self.assertEqual(xml_summary(b"<response><header><resultCode>00</resultCode></header><body><items><item><title>secret text</title></item></items></body></response>")["item_count"],1)
        for raw in (b"<html/>",b"<response><header><resultCode>30</resultCode></header><body/></response>",b"<!DOCTYPE x><x/>"):
            with self.assertRaises(ValueError): xml_summary(raw)

    def test_ftc_documented_rows(self):
        from scripts.api_audit import ftc_groups
        raw=b"<response><resultCode>00</resultCode><totalCount>2</totalCount><record><unityGrupCode>K1000032</unityGrupCode><unityGrupNm>test</unityGrupNm></record></response>"
        self.assertEqual(ftc_groups(raw),{"rows":1,"reported_total":2})
        with self.assertRaises(ValueError):ftc_groups(b"<response><resultCode>00</resultCode></response>")
