import datetime as dt, pathlib, tempfile, unittest
from scripts.monitor import build, validate, read_registry, KST
NOW=dt.datetime(2026,12,3,18,tzinfo=KST)
def seed(name,aliases=None):
    return {"name":name,"category":"private_candidate","group":"테스트","industry":"기계","classification_status":"candidate","career_url":"https://example.org/careers","link_kind":"group_portal","aliases":aliases or []}
def job(i,name,method="manual",source="manual",**kw):
    return {"id":i,"company":name,"collection_method":method,"source_id":source,**kw}
def registry(name):
    return {"name":name,"institution_type":"공기업","ministry":"부처","parent":"","address":"부산광역시 중구"}
class MonitoringTests(unittest.TestCase):
    def test_alias_and_job_coverage(self):
        d={"jobs":[job("a","기계(주)"),job("b","옛기계","api","saramin",last_seen_at=NOW.isoformat())]}
        m=build(d,[seed("기계",["옛기계"])],[],NOW,{})
        self.assertEqual(len(m["employers"]),1);r=m["employers"][0]
        self.assertEqual(r["job_count"],2);self.assertEqual(r["auto_count"],1)
        self.assertEqual(r["monitor_status"],"observed_auto")
        self.assertEqual(r["last_seen_at"],NOW.isoformat())
        self.assertEqual(set(r["aliases"]),{"옛기계","기계(주)"})
    def test_no_observation_not_closed(self):
        m=build({"jobs":[]},[seed("미수집")],[],NOW,{})
        r=m["employers"][0];self.assertEqual(r["monitor_status"],"not_observed");self.assertIsNone(r["last_seen_at"])
        self.assertEqual(r["classification_status"],"candidate")
    def test_public_registry_and_region(self):
        d={"jobs":[job("a","기관","feed","alio_csv",public_sector=True)]}
        m=build(d,[],[registry("기관")],NOW,{"status":"success"})
        r=m["employers"][0];self.assertEqual(r["category"],"public_registry");self.assertTrue(r["regional_verified"])
        self.assertEqual(r["link_kind"],"public_search")
    def test_ambiguous_alias_not_merged(self):
        d={"jobs":[job("a","동명")]}
        m=build(d,[seed("회사A",["동명"]),seed("회사B",["동명"])],[],NOW,{})
        self.assertEqual(len(m["employers"]),3)
        self.assertEqual(next(x for x in m["employers"] if x["name"]=="동명")["job_count"],1)
    def test_public_observed_without_registry(self):
        m=build({"jobs":[job("a","기관","feed","alio_csv")]},[],[],NOW,{"status":"unavailable"})
        self.assertEqual(m["employers"][0]["category"],"public_observed")
    def test_registry_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"r.csv"
            p.write_bytes(("기관명,기관유형,주무부처,상위기관,소재지\n"+"\n".join(f"기관{i},공기업,부처,,부산광역시" for i in range(100))).encode("cp949"))
            self.assertEqual(len(read_registry(p)),100)
            p.write_text("기관명\n기관",encoding="utf-8")
            with self.assertRaises(ValueError):read_registry(p)
    def test_invalid_assignment(self):
        d={"jobs":[job("a","기관")]}
        m=build(d,[],[],NOW,{})
        m["employers"][0]["job_ids"]=[]
        with self.assertRaises(ValueError):validate(m,d)
    def test_stable_ids(self):
        d={"jobs":[job("a","기관")]}
        self.assertEqual(build(d,[],[],NOW,{})["employers"][0]["id"],build(d,[],[],NOW+dt.timedelta(days=1),{})["employers"][0]["id"])
if __name__=="__main__":unittest.main()
