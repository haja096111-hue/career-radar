import datetime as dt
import unittest
from scripts.ftc_directory import collect, run
from scripts.collect import KST
def fake(url,params):
    total=12
    i=(params["pageNo"]-1)*10
    rows="".join(f"<record><unityGrupCode>K{n:07}</unityGrupCode><unityGrupNm>group{n}</unityGrupNm><sumCmpnyCo>3</sumCmpnyCo><smerNm>not published</smerNm></record>" for n in range(i,min(i+10,total)))
    return f"<response><resultCode>00</resultCode><totalCount>{total}</totalCount>{rows}</response>".encode()
class FtcDirectoryTest(unittest.TestCase):
    def test_all_pages_and_public_fields(self):
        rows,total=collect("test-key-long","202605",fake)
        self.assertEqual(len(rows),total)
        self.assertEqual(total,12)
        self.assertNotIn("not published",str(rows))
    def test_failed_run_keeps_records(self):
        d={"ftc_directory":{"records":[{"code":"old"}],"month":"202505"}}
        def fail(url,params):raise TimeoutError("key")
        run(d,"test-key-long",dt.datetime(2026,12,9,tzinfo=KST),"202605",True,fail)
        self.assertEqual(d["ftc_directory"]["records"],[{"code":"old"}])
        self.assertTrue(d["ftc_directory"]["status"].startswith("수집 실패"))
