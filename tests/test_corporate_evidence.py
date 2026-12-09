import json,unittest
from scripts.corporate_evidence import aff_page,fsc_rows,choose
class CorporateEvidenceTests(unittest.TestCase):
    def test_affiliate_fields_and_page(self):
        raw=b"<appnGroupAffiList><resultCode>00</resultCode><totalCount>1</totalCount><pageNo>1</pageNo><appnGroupAffi><unityGrupNm>G</unityGrupNm><entrprsNm>A</entrprsNm><jurirno>1234567890123</jurirno><rprsntvNm>private</rprsntvNm></appnGroupAffi></appnGroupAffiList>"
        rows,total=aff_page(raw,1,100,{"G":"K1"});self.assertEqual(total,1);self.assertEqual(rows[0]["group_code"],"K1");self.assertNotIn("private",str(rows))
        with self.assertRaises(ValueError):aff_page(raw,2,100,{})
    def test_exact_legal_id_scope(self):
        def payload(row):return json.dumps({"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":{"item":[row]}}}}).encode()
        row={"crno":"1234567890123","bizYear":"2025","fnclDcd":"1","fnclDcdNm":"별도","curCd":"KRW","enpSaleAmt":"123"}
        self.assertEqual(fsc_rows(payload(row),row["crno"],2025)[0]["amounts"]["revenue"],"123")
        with self.assertRaises(ValueError):fsc_rows(payload(row),"1234567890124",2025)
        with self.assertRaises(ValueError):fsc_rows(payload(row),row["crno"],2024)
    def test_ambiguous_name_not_selected(self):
        self.assertEqual(choose([{"name":"삼성전자","crno":"1"},{"name":"삼성전자","crno":"2"}]),[])
