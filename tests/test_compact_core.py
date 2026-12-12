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
