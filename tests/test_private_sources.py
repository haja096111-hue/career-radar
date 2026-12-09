import datetime as dt,json,unittest
from scripts.private_sources import build,page,incheon_probe
from scripts.collect import KST
class PrivateSourcesTests(unittest.TestCase):
    def test_identity_and_permissions(self):
        d={"corporate_evidence":{"affiliates":{"month":"202605","reported_total":2,"records":[{"name":"A","group":"G","crno":"1234567890123"},{"name":"B","group":"G","crno":""}]}}}
        industry=[{"crno":"1234567890123","group":"G","industry":"기계 제조업","industry_code":"C29"}]
        policy={"portals":[{"group":"G","url":"https://example.com","scope":"group_portal","evidence":"https://example.com","permission":"unconfirmed","mode":"link_only"}],"api_policy":[]}
        out=build(d,[],policy,industry,dt.datetime(2026,12,9,tzinfo=KST))
        self.assertEqual(out["summary"]["affiliates"],2)
        self.assertEqual(out["summary"]["industry_matched"],1)
        self.assertEqual(out["summary"]["automated_company_sources"],0)
        self.assertEqual(out["rows"][0]["priority"],"technical_industry")
        self.assertEqual(out["rows"][1]["permission"],"unconfirmed")
    def test_page_complete(self):
        raw=b"<affiliationCompSttusList><resultCode>00</resultCode><pageNo>1</pageNo><totalCount>1</totalCount><affiliationCompSttus><entrprsNm>A</entrprsNm><unityGrupNm>G</unityGrupNm><jurirno>1234567890123</jurirno><indutyNm>machine</indutyNm></affiliationCompSttus></affiliationCompSttusList>"
        self.assertEqual(page(raw,1)[1],1)
        with self.assertRaises(ValueError):page(raw,2)
    def test_probe_no_publication_or_key(self):
        def mock(url,params):return json.dumps({"status":"OK","data":{"count":1,"list":[{"rcrut_info_sn":"1","corp_nm":"Example","wage_amt":"5000"}]}}).encode()
        out=incheon_probe("secret-value",mock);self.assertEqual(out["status"],"response_verified");self.assertEqual(out["published"],0);self.assertNotIn("secret-value",str(out));self.assertNotIn("Example",str(out))

    def test_direct_portal_overrides_group_only_exact(self):
        d={"corporate_evidence":{"affiliates":{"month":"202605","reported_total":2,"records":[{"name":"A","group":"G","crno":"1234567890123"},{"name":"B","group":"G","crno":"1234567890124"}]}}}
        policy={"portals":[{"group":"G","url":"https://example.com/group","scope":"group_portal","evidence":"https://example.com/group"}],"companies":[{"group":"G","name":"A","url":"https://example.com/company","scope":"single_company","evidence":"https://example.com/company"}],"api_policy":[]}
        out=build(d,[],policy,[],dt.datetime(2026,12,9,tzinfo=KST))
        self.assertEqual(out["rows"][0]["url"],"https://example.com/company");self.assertEqual(out["rows"][1]["url"],"https://example.com/group");self.assertTrue(all(x["permission"]=="unconfirmed" for x in out["rows"]))

    def test_name_only_source_is_not_identity_join(self):
        d={"corporate_evidence":{"affiliates":{"month":"202605","reported_total":1,"records":[{"name":"A","group":"G","crno":"1234567890123"}]}}}
        policy={"portals":[],"companies":[{"group":None,"name":"A","url":"https://example.com/career","scope":"company_name_match","evidence":"https://example.com/career"}],"api_policy":[]}
        out=build(d,[],policy,[],dt.datetime(2026,12,9,tzinfo=KST))
        self.assertEqual(out["rows"][0]["scope"],"company_name_match")
        self.assertEqual(out["rows"][0]["permission"],"unconfirmed")
        self.assertEqual(out["summary"]["official_link_scopes"],{"company_name_match":1})
        self.assertEqual(out["summary"]["automated_company_sources"],0)
