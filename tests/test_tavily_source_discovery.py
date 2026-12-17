import unittest
from scripts.tavily_source_discovery import budget,discover,official_url

def usage():
    return {"account":{"current_plan":"Researcher","plan_limit":1000,"plan_usage":100,"paygo_limit":0,"paygo_usage":0},"key":{"limit":1000,"usage":100}}
class TavilyTests(unittest.TestCase):
    def test_billing_gate(self):
        self.assertEqual(budget(usage()),3)
        for v in (None,100,False,-1):
            d=usage();d["account"]["paygo_limit"]=v
            self.assertEqual(budget(d),0)
        d=usage();d["account"]["plan_usage"]=950
        self.assertEqual(budget(d),0)
    def test_origin(self):
        self.assertEqual(official_url("https://talent.hyundai.com/career","hyundai.com"),"https://talent.hyundai.com/career")
        for url in ("https://hyundai.com.evil.test/x","https://hyundai.com@evil.test/x","http://hyundai.com/x","https://hyundai.com/x?key=a","https://hyundai.com/login"):
            self.assertIsNone(official_url(url,"hyundai.com"))
    def test_discovery_bounded(self):
        calls=[]
        def fetch(k,route,payload=None):
            calls.append(route)
            if route=="/usage":return usage()
            self.assertEqual(payload["search_depth"],"basic")
            self.assertFalse(payload["auto_parameters"])
            return {"results":[{"url":"https://"+payload["include_domains"][0]+"/careers","content":"DO NOT RETAIN"}]}
        d=discover("test",fetch)
        self.assertEqual(d["searches_attempted"],3)
        self.assertEqual(len(d["candidates"]),3)
        self.assertNotIn("DO NOT RETAIN",str(d))
        self.assertEqual(calls.count("/search"),3)
    def test_missing_key(self):
        self.assertEqual(discover("",lambda *args: self.fail("unexpected"))["status"],"missing_key")
