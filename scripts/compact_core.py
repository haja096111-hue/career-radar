"""Lossless JSON dictionary coding: no fields dropped, original export retained."""
import argparse, collections, json, pathlib
from scripts.split_snapshot import encode

def pack(value):
    keys=collections.Counter(); strings=collections.Counter()
    def scan(x):
        if isinstance(x,dict):
            keys.update(x.keys())
            for y in x.values():scan(y)
        elif isinstance(x,list):
            for y in x:scan(y)
        elif isinstance(x,str):strings[x]+=1
    scan(value)
    # Stable, frequent keys first; intern repeated strings only when likely smaller.
    key_list=[k for k,_ in keys.most_common()]
    str_list=[s for s,n in strings.most_common() if n>1 and (len(encode(s))-6)*(n-1)>10]
    ki={k:i for i,k in enumerate(key_list)};si={s:i for i,s in enumerate(str_list)}
    def node(x):
        if isinstance(x,dict):
            return [0,*[v for k,y in x.items() for v in (ki[k],node(y))]]
        if isinstance(x,list):return [1,*map(node,x)]
        if isinstance(x,str):return si[x] if x in si else x
        if type(x) in (int,float):return [2,x]
        if x is None or type(x) is bool:return x
        raise TypeError(type(x).__name__)
    return {"format":"cr-dict-v1","keys":key_list,"strings":str_list,"root":node(value)}

def unpack(p):
    if p["format"]!="cr-dict-v1":raise ValueError("format")
    keys=p["keys"];strings=p["strings"]
    def node(x):
        if isinstance(x,list):
            if not x:raise ValueError("empty node")
            if x[0]==0 and len(x)%2==1:
                out={}
                for k,v in zip(x[1::2],x[2::2]):
                    if type(k) is not int or not 0<=k<len(keys) or keys[k] in out:raise ValueError("key")
                    out[keys[k]]=node(v)
                return out
            if x[0]==1:return list(map(node,x[1:]))
            if x[0]==2 and len(x)==2 and type(x[1]) in (int,float):return x[1]
            raise ValueError("node")
        if type(x) is int:
            if not 0<=x<len(strings):raise ValueError("string")
            return strings[x]
        if x is None or isinstance(x,(str,bool)):return x
        raise ValueError("scalar")
    return node(p["root"])

def main():
    a=argparse.ArgumentParser();a.add_argument("--core",default="public/data/core.json");p=a.parse_args()
    path=pathlib.Path(p.core);raw=path.read_bytes();d=json.loads(raw);packed=encode(pack(d))
    restored=unpack(json.loads(packed))
    if encode(restored)!=encode(d):raise ValueError("compact bytes mismatch")
    (path.parent/"core.compact.json").write_bytes(packed)
    print("COMPACT CORE PASS",json.dumps({"raw_bytes":len(raw),"compact_bytes":len(packed),"ratio":len(packed)/len(raw),"jobs":len(d["jobs"])}))
    print("COMPACT CONTRIBUTIONS",json.dumps({k:{"raw":len(encode(v)),"compact":len(encode(pack(v)))} for k,v in d.items()}))
    for k in ("database","quality","monitoring"):
        if isinstance(d.get(k),dict):print("COMPACT DETAIL",k,json.dumps({a:len(encode(pack(b))) for a,b in d[k].items()}))
    # Measure exact compact text codec without reducing data or changing public loader.
    import gzip
    print("COMPACT GZIP",len(gzip.compress(packed,compresslevel=6,mtime=0)))
if __name__=="__main__":main()
