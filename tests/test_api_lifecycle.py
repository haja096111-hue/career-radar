import unittest
from scripts.api_lifecycle import build
class LifecycleTest(unittest.TestCase):
    def test_no_keys_and_no_false_activation(self):
        c={"sources":[{"secret":"ALIO_API_KEY","name":"ALIO","tier":"S","cadence":"daily","reference":"https://example.com","expires_on":None},{"secret":"TEST_API_KEY","name":"test","tier":"A","cadence":"monthly","reference":"https://example.com","expires_on":"2028-12-09"}],"deferred":[]}
        d={"collection":{"sources":{"alio_jobs":{"status":"success","fetched_count":20,"secret":"never publish"}}}}
        out=build(c,d)
        self.assertEqual(out["sources"][0]["fetched_count"],20)
        self.assertEqual(out["sources"][1]["collection_status"],"별도 수집 연동 미확인")
        self.assertNotIn("secret",str(out))
        self.assertNotIn("API_KEY",str(out))
