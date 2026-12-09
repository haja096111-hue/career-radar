import json
import pathlib
import tempfile
import unittest
from scripts.split_snapshot import split
class SplitTests(unittest.TestCase):
    def test_lossless_and_revision(self):
        d={"jobs":[{"id":"x"}],"growth":{"records":[{"id":"g"}]},"compensation":{"records":[]}}
        with tempfile.TemporaryDirectory() as tmp:
            split(d,tmp);p=pathlib.Path(tmp);core=json.loads((p/"core.json").read_bytes());ref=core.pop("growth_ref")
            self.assertEqual(ref["count"],1)
            self.assertNotIn("growth",core)
            core["growth"]=json.loads((p/ref["file"]).read_bytes())
            self.assertEqual(core,d)
            d["growth"]["records"].append({"id":"g2"});split(d,tmp)
            self.assertNotEqual(json.loads((p/"core.json").read_bytes())["growth_ref"]["file"],ref["file"])

    def test_corporate_sidecar(self):
        d={"growth":{"records":[]},"corporate_evidence":{"affiliates":{"records":[{"name":"x"}]}}}
        with tempfile.TemporaryDirectory() as tmp:
            split(d,tmp);p=pathlib.Path(tmp);c=json.loads((p/"core.json").read_bytes());self.assertNotIn("corporate_evidence",c);self.assertEqual(json.loads((p/c["corporate_ref"]["file"]).read_bytes()),d["corporate_evidence"])
