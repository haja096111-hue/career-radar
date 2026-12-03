import datetime as dt,json,pathlib,tempfile,unittest
from scripts.collect import KST
from scripts.import_alio_handoff import import_batch,archive_catalog
from scripts.growth import summarize
NOW=dt.datetime(2026,12,4,12,tzinfo=KST)
class HandoffTest(unittest.TestCase):
    def test_validated_handoff_is_idempotent_and_archived(self):
        codes=[f"C{i:04d}" for i in range(1,101)]
        verified=(NOW-dt.timedelta(hours=1)).isoformat()
        outcome=dict(status="table_found",tables=1,attempted_at=verified)
        manifest=dict(catalog_status="fresh",catalog_source="https://alio.go.kr/item/itemOrganList.do?apbaId=C0070",catalog_codes=codes,catalog_verified_at=verified,batch_codes=[codes[0]],outcomes={codes[0]:{"balance":outcome,"income":outcome}})
        table=dict(code=codes[0],company="검증기관",kind="balance",url="https://alio.go.kr/item/itemReportTerm.do?apbaId=C0001&reportFormRootNo=3120",context="고유사업 요약 재무상태표(K-IFRS) (단위: 백만원)",rows=[["구분","2025년 결산"],["자산총계","100"],["부채총계","60"],["자본총계","40"]])
        inc=dict(table,kind="income",url="https://alio.go.kr/item/itemReportTerm.do?apbaId=C0001&reportFormRootNo=3130",context="고유사업 요약 손익계산서(K-IFRS) (단위: 백만원)",rows=[["구분","2025년 결산"],["순매출","100"],["영업이익","10"],["당기순이익","5"]])
        d=dict(jobs=[{"id":"retained"}],monitoring={"registry_rows":[{}]*100},growth=dict(records=[],sources={},summary=summarize([])))
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"tables.json";p.write_text(json.dumps([table,inc]),encoding="utf-8")
            self.assertTrue(import_batch(d,manifest,p,"123",NOW))
            self.assertEqual(d["jobs"],[{"id":"retained"}])
            self.assertGreaterEqual(len(d["growth"]["records"]),6)
            self.assertEqual(d["growth"]["sources"]["alio_financial_statements"]["coverage"]["both_report_count"],1)
            self.assertFalse(import_batch(d,manifest,p,"123",NOW))
            a=pathlib.Path(t)/"catalog.json";self.assertTrue(archive_catalog(d,a));self.assertEqual(json.loads(a.read_text())["catalog_total"],100)
            self.assertFalse(archive_catalog(d,a))
            with self.assertRaises(ValueError):import_batch(d,dict(manifest,catalog_status="cached"),p,"124",NOW)
            with self.assertRaises(ValueError):import_batch(d,dict(manifest,catalog_codes=codes[:-1]),p,"125",NOW)
