"""Lossless bounded snapshot archive; experimental, not used by production.

Keep original UTF-8 bytes exactly. Each part is separately hashed and compressed.
Restore verifies every part and the full input before atomically replacing output.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile

PART_BYTES=16*1024*1024
MAX_PART_BYTES=32*1024*1024
MAX_PARTS=128

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def pack(source, folder, part_bytes=PART_BYTES):
    if type(part_bytes) is not int or not 1<=part_bytes<=MAX_PART_BYTES:
        raise ValueError("invalid part size")
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    parts=[];size=0;whole=hashlib.sha256()
    with Path(source).open("rb") as f:
        while raw:=f.read(part_bytes):
            if len(parts)>=MAX_PARTS:raise ValueError("too many parts")
            whole.update(raw);size+=len(raw)
            compressed=gzip.compress(raw,compresslevel=6,mtime=0)
            name=f"part-{len(parts):04d}-{digest(compressed)[:24]}.gz"
            (folder/name).write_bytes(compressed)
            parts.append({"file":name,"bytes":len(raw),"packed_bytes":len(compressed),
                          "sha256":digest(raw),"packed_sha256":digest(compressed)})
    if not parts:raise ValueError("empty snapshot")
    manifest={"format":1,"bytes":size,"sha256":whole.hexdigest(),"parts":parts}
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    return manifest

def restore(folder, output):
    folder=Path(folder);output=Path(output)
    manifest=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    parts=manifest["parts"]
    if manifest["format"]!=1 or not isinstance(parts,list) or not 1<=len(parts)<=MAX_PARTS:
        raise ValueError("invalid manifest")
    whole=hashlib.sha256();size=0;temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent,prefix=".snapshot-",delete=False) as f:
            temp=Path(f.name)
            for i,p in enumerate(parts):
                name=f"part-{i:04d}-{p['packed_sha256'][:24]}.gz"
                if p["file"]!=name or not all(c in "0123456789abcdef" for c in p["packed_sha256"]) or len(p["packed_sha256"])!=64:
                    raise ValueError("invalid part name")
                n=p["bytes"];pn=p["packed_bytes"]
                if type(n) is not int or not 1<=n<=MAX_PART_BYTES or type(pn) is not int or not 1<=pn<=MAX_PART_BYTES+65536:
                    raise ValueError("invalid part sizes")
                path=folder/name
                if path.is_symlink() or path.stat().st_size!=pn:raise ValueError("packed size mismatch")
                packed=path.read_bytes()
                if digest(packed)!=p["packed_sha256"]:raise ValueError("packed hash mismatch")
                with gzip.GzipFile(fileobj=io.BytesIO(packed)) as g:
                    raw=g.read(n+1)
                if len(raw)!=n or digest(raw)!=p["sha256"]:raise ValueError("part mismatch")
                f.write(raw);whole.update(raw);size+=n
            if size!=manifest["bytes"] or whole.hexdigest()!=manifest["sha256"]:
                raise ValueError("snapshot mismatch")
        os.replace(temp,output);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return manifest

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("pack");a.add_argument("source");a.add_argument("folder")
    a=sub.add_parser("restore");a.add_argument("folder");a.add_argument("output")
    a=p.parse_args()
    m=pack(a.source,a.folder) if a.command=="pack" else restore(a.folder,a.output)
    print(json.dumps({"command":a.command,"bytes":m["bytes"],"sha256":m["sha256"],"parts":len(m["parts"]),"packed_bytes":sum(x["packed_bytes"] for x in m["parts"]),"max_packed_part":max(x["packed_bytes"] for x in m["parts"])}))
if __name__=="__main__":main()
