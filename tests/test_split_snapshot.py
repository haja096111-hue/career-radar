import gzip
import hashlib
from unittest.mock import patch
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
            comp=core.pop("compensation_ref");self.assertNotIn("compensation",core)
            core["compensation"]=json.loads((p/comp["file"]).read_bytes())
            self.assertEqual(core,d)
            d["growth"]["records"].append({"id":"g2"});split(d,tmp)
            self.assertNotEqual(json.loads((p/"core.json").read_bytes())["growth_ref"]["file"],ref["file"])

    def test_corporate_sidecar(self):
        d={"growth":{"records":[]},"corporate_evidence":{"affiliates":{"records":[{"name":"x"}]}}}
        with tempfile.TemporaryDirectory() as tmp:
            split(d,tmp);p=pathlib.Path(tmp);c=json.loads((p/"core.json").read_bytes());self.assertNotIn("corporate_evidence",c);self.assertEqual(json.loads((p/c["corporate_ref"]["file"]).read_bytes()),d["corporate_evidence"])

    def test_compensation_sidecar_content_address_and_lossless(self):
        d={"jobs":[{"id":"j"}],"growth":{"records":[]},"compensation":{"records":[{"id":"p","amount_krw":50000000}],"summary":{"employers":1}}}
        with tempfile.TemporaryDirectory() as tmp:
            split(d,tmp);p=pathlib.Path(tmp);core=json.loads((p/"core.json").read_bytes());r=core["compensation_ref"]
            self.assertEqual(r["count"],1);self.assertNotIn("compensation",core)
            self.assertEqual(json.loads((p/r["file"]).read_bytes()),d["compensation"])
            d["compensation"]["records"][0]["amount_krw"]=60000000;split(d,tmp)
            self.assertNotEqual(json.loads((p/"core.json").read_bytes())["compensation_ref"]["file"],r["file"])

    def test_compressed_core_byte_exact_and_deterministic(self):
        d={"jobs":[{"id":"j","company":"회사","title":"기술직"}],"growth":{"records":[]},"compensation":{"records":[]}}
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);split(d,tmp)
            raw=(p/"core.json").read_bytes();packed=(p/"core.json.gz").read_bytes()
            self.assertEqual(gzip.decompress(packed),raw)
            split(d,tmp)
            self.assertEqual((p/"core.json.gz").read_bytes(),packed)
            self.assertEqual(json.loads(gzip.decompress(packed)),json.loads(raw))

    def test_growth_chunks_roundtrip_and_size(self):
        d={"jobs":[],"growth":{"records":[{"id":str(i),"text":"한글"*20} for i in range(12)]}}
        with tempfile.TemporaryDirectory() as tmp, patch("scripts.split_snapshot.GROWTH_PART_BYTES",100):
            split(d,tmp);p=pathlib.Path(tmp);r=json.loads((p/"core.json").read_bytes())["growth_ref"]
            self.assertGreater(len(r["parts"]),1)
            result=[]
            for item in r["parts"]:
                raw=gzip.decompress((p/item["file"]).read_bytes())
                self.assertEqual(len(raw),item["bytes"])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),item["sha256"])
                result.append(raw)
            self.assertEqual(b"".join(result),(p/r["file"]).read_bytes())
            self.assertEqual(hashlib.sha256(b"".join(result)).hexdigest(),r["sha256"])
