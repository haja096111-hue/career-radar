import pathlib,tempfile,unittest
from scripts.canonical_jobs import build,hydrate,verify_mirror
class CanonicalJobsTests(unittest.TestCase):
    def test_rebuild_and_hydrate(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t);src=p/"jobs.json";dest=p/"shards";out=p/"out.json"
            src.write_bytes(b'{"jobs":[1]}\n');build(src,dest);hydrate(dest,out)
            self.assertEqual(src.read_bytes(),out.read_bytes())
            src.write_bytes(b'{"jobs":[2]}\n')
            with self.assertRaises(ValueError):hydrate(dest,src)
            self.assertEqual(src.read_bytes(),b'{"jobs":[2]}\n')
            build(src,dest);verify_mirror(src,dest)
            with self.assertRaises(ValueError):hydrate(dest,out)
            self.assertEqual(out.read_bytes(),b'{"jobs":[1]}\n')
