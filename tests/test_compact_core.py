import unittest
from scripts.compact_core import pack,unpack
from scripts.split_snapshot import encode
class CompactTests(unittest.TestCase):
    def test_lossless_nested_and_types(self):
        d={"jobs":[{"id":"x","title":"기술직"*100,"pay":0,"active":True,"none":None},{"id":"y","title":"기술직"*100,"pay":1.5,"active":False}],"empty":[],"obj":{},"__proto__":{"v":-1}}
        self.assertEqual(encode(unpack(pack(d))),encode(d))
        self.assertLess(len(encode(pack(d))),len(encode(d)))
    def test_reject_bad_ref(self):
        for root in ([0,99,"x"],[0,0,1,0,2],[2,True],-1,99,[]):
            with self.assertRaises(ValueError):unpack({"format":"cr-dict-v1","keys":["x"],"strings":["s"],"root":root})

    def test_text_codec_lossless_and_escape(self):
        d={"jobs":[{"id":str(i),"description":"기계 설계 자동화 설비 유지보수 채용 "+str(i)+"\n👷\uE000\uE001\uF8FF"} for i in range(100)]}
        packed=pack(d)
        self.assertEqual(packed["format"],"cr-dict-v3")
        self.assertTrue(packed["tokens"])
        self.assertEqual(encode(unpack(packed)),encode(d))
    def test_invalid_token(self):
        with self.assertRaises(ValueError):
            unpack({"format":"cr-dict-v3","keys":[],"strings":[],"tokens":[],"shapes":[],"root":"\uE001"})
