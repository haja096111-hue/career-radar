"""Build lossless, versioned static growth sidecar; full public export is unchanged."""
import argparse, gzip, hashlib, json, pathlib
def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode("utf-8")
GROWTH_PART_BYTES=16*1024*1024
def growth_parts(raw,folder,filename):
    parts=[]
    for i,start in enumerate(range(0,len(raw),GROWTH_PART_BYTES)):
        chunk=raw[start:start+GROWTH_PART_BYTES]
        packed=gzip.compress(chunk,compresslevel=6,mtime=0)
        name=filename[:-5]+f"-{i:03d}.json.gz"
        (folder/name).write_bytes(packed)
        parts.append({"file":name,"bytes":len(chunk),"packed_bytes":len(packed),"sha256":hashlib.sha256(chunk).hexdigest()})
    if not parts or len(parts)>64:raise ValueError("growth part count")
    if b"".join(gzip.decompress((folder/p["file"]).read_bytes()) for p in parts)!=raw:raise ValueError("growth parts mismatch")
    return {"parts":parts,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def split(d,folder):
    folder=pathlib.Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if "growth" not in d or not isinstance(d["growth"].get("records"),list):
        raise ValueError("missing growth dataset")
    growth=encode(d["growth"])
    filename="growth-"+hashlib.sha256(growth).hexdigest()[:24]+".json"
    core={k:v for k,v in d.items() if k!="growth"}
    if "growth_ref" in core:raise ValueError("reserved field")
    core["growth_ref"]={"file":filename,"count":len(d["growth"]["records"]),**growth_parts(growth,folder,filename)}
    (folder/filename).write_bytes(growth)
    if "corporate_evidence" in core:
        corporate=encode(core.pop("corporate_evidence"))
        name="corporate-"+hashlib.sha256(corporate).hexdigest()[:24]+".json"
        (folder/name).write_bytes(corporate)
        core["corporate_ref"]={"file":name,"count":len(d["corporate_evidence"].get("affiliates",{}).get("records",[]))}
    if "compensation" in core:
        if "compensation_ref" in core:raise ValueError("reserved field")
        comp=encode(core.pop("compensation"))
        name="compensation-"+hashlib.sha256(comp).hexdigest()[:24]+".json"
        core["compensation_ref"]={"file":name,"count":len(d["compensation"]["records"])}
        (folder/name).write_bytes(comp)
    raw=encode(core);(folder/"core.json").write_bytes(raw)
    packed=gzip.compress(raw,compresslevel=6,mtime=0)
    if gzip.decompress(packed)!=raw:raise ValueError("compressed core does not reconstruct source")
    (folder/"core.json.gz").write_bytes(packed)
    restored=json.loads((folder/"core.json").read_bytes());ref=restored.pop("growth_ref")
    restored["growth"]=json.loads((folder/ref["file"]).read_bytes())
    if "corporate_ref" in restored:
        ref=restored.pop("corporate_ref");restored["corporate_evidence"]=json.loads((folder/ref["file"]).read_bytes())
    if "compensation_ref" in restored:
        ref=restored.pop("compensation_ref");restored["compensation"]=json.loads((folder/ref["file"]).read_bytes())
    if restored!=d:raise ValueError("split does not reconstruct source")
    return len(raw),len(growth)
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="public/data/jobs.json");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_bytes())
    core,growth=split(d,path.parent)
    print("PAYLOAD PASS",json.dumps({"full_bytes":path.stat().st_size,"initial_bytes":core,"lazy_growth_bytes":growth,"compressed_initial_bytes":(path.parent/"core.json.gz").stat().st_size}))
if __name__=="__main__":main()
