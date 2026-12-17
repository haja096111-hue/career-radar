"""Canonical jobs snapshot stored as verified, deterministic gzip shards.
The raw jobs.json is a generated working copy and public compatibility export."""
import argparse,hashlib,json,pathlib,tempfile,shutil
from scripts.snapshot_archive import pack,restore

def verify_mirror(source,folder):
    source=pathlib.Path(source);folder=pathlib.Path(folder)
    with tempfile.TemporaryDirectory() as t:
        out=pathlib.Path(t)/"jobs.json";m=restore(folder,out)
        if not source.exists() or hashlib.file_digest(source.open("rb"),"sha256").hexdigest()!=m["sha256"]:
            raise ValueError("canonical mirror mismatch")
        if source.stat().st_size!=m["bytes"]:raise ValueError("canonical mirror size")
        return m

def build(source,folder):
    source=pathlib.Path(source);folder=pathlib.Path(folder)
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as t:
        fresh=pathlib.Path(t)/"fresh"
        m=pack(source,fresh)
        verify_mirror(source,fresh)
        if folder.exists():
            old=pathlib.Path(t)/"old"
            folder.rename(old)
            try:fresh.rename(folder)
            except BaseException:
                old.rename(folder);raise
        else:fresh.rename(folder)
    return m

def hydrate(folder,destination):
    destination=pathlib.Path(destination)
    if destination.exists():
        # Existing raw mirror must match; refuse drift rather than overwrite.
        return verify_mirror(destination,folder)
    destination.parent.mkdir(parents=True,exist_ok=True)
    return restore(folder,destination)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["pack","verify","hydrate"])
    p.add_argument("--source",default="data/jobs.json")
    p.add_argument("--folder",default="data/canonical-jobs")
    a=p.parse_args()
    m=build(a.source,a.folder) if a.mode=="pack" else verify_mirror(a.source,a.folder) if a.mode=="verify" else hydrate(a.folder,a.source)
    print("CANONICAL "+a.mode.upper()+" PASS",json.dumps({"bytes":m["bytes"],"sha256":m["sha256"],"parts":len(m["parts"]),"packed_bytes":sum(x["packed_bytes"] for x in m["parts"])}))
if __name__=="__main__":main()
