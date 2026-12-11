import json
from pathlib import Path
import tempfile
import unittest
from scripts.snapshot_archive import pack,restore

class ArchiveTests(unittest.TestCase):
    def test_exact_unicode_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);raw='{"채용":"기업","n":123}\n'.encode()*10
            (p/"src").write_bytes(raw)
            a=pack(p/"src",p/"a",17);b=pack(p/"src",p/"b",17)
            self.assertEqual(a,b);self.assertGreater(len(a["parts"]),1)
            restore(p/"a",p/"out");self.assertEqual((p/"out").read_bytes(),raw)
    def test_corruption_does_not_replace_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"src").write_bytes(b"abc"*20);m=pack(p/"src",p/"a",17)
            (p/"out").write_bytes(b"previous")
            f=p/"a"/m["parts"][0]["file"]
            f.write_bytes(b"x"*f.stat().st_size)
            with self.assertRaises(ValueError):restore(p/"a",p/"out")
            self.assertEqual((p/"out").read_bytes(),b"previous")
            self.assertFalse(list(p.glob(".snapshot-*")))
    def test_manifest_path_traversal_and_full_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"src").write_bytes(b"123")
            m=pack(p/"src",p/"a")
            path=p/"a"/"manifest.json"
            bad=json.loads(path.read_text());bad["parts"][0]["file"]="../src"
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):restore(p/"a",p/"out")
            m["sha256"]="0"*64;path.write_text(json.dumps(m))
            with self.assertRaises(ValueError):restore(p/"a",p/"out")
            self.assertFalse((p/"out").exists())
    def test_reject_overwrite_archive_and_invalid_part_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"src").write_bytes(b"x")
            with self.assertRaises(ValueError):pack(p/"src",p/"a",0)
            pack(p/"src",p/"a")
            with self.assertRaises(FileExistsError):pack(p/"src",p/"a")
