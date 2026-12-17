"""Lossless JSON dictionary coding: no fields dropped, original export retained."""
import argparse, collections, gzip, hashlib, json, pathlib, re
from scripts.split_snapshot import encode

TOKEN_START=0xE001
TOKEN_MAX=0xF8FF
TOKEN_ESCAPE=chr(0xE000)
TOKEN_RE=re.compile(r"\s+|\w+[ \t]?|[^\w\s]+")
def text_codec(values):
    # Unique strings matter here: repeated entire strings are already interned.
    counts=collections.Counter()
    for text in values:
        counts.update(TOKEN_RE.findall(text))
    candidates=[]
    for token,n in counts.items():
        size=len(encode(token))-2
        saving=(size-3)*n-size-3
        if saving>12 and not any(0xE000<=ord(c)<=TOKEN_MAX for c in token):
            candidates.append((saving,token))
    tokens=[t for _,t in sorted(candidates,reverse=True)[:TOKEN_MAX-TOKEN_START+1]]
    refs={t:chr(TOKEN_START+i) for i,t in enumerate(tokens)}
    def encode_text(text):
        return "".join(refs.get(part,"".join(TOKEN_ESCAPE+c if 0xE000<=ord(c)<=TOKEN_MAX else c for c in part)) for part in TOKEN_RE.findall(text))
    return tokens,encode_text
def decode_text(text,tokens):
    out=[];i=0
    while i<len(text):
        c=text[i];i+=1
        if c==TOKEN_ESCAPE:
            if i==len(text) or not 0xE000<=ord(text[i])<=TOKEN_MAX:raise ValueError("text escape")
            out.append(text[i]);i+=1
        elif TOKEN_START<=ord(c)<=TOKEN_MAX:
            n=ord(c)-TOKEN_START
            if n>=len(tokens):raise ValueError("token")
            out.append(tokens[n])
        else:out.append(c)
    return "".join(out)

def pack(value):
    keys=collections.Counter(); strings=collections.Counter(); shapes=collections.Counter()
    def scan(x):
        if isinstance(x,dict):
            keys.update(x.keys()); shapes[tuple(x.keys())]+=1
            for y in x.values():scan(y)
        elif isinstance(x,list):
            for y in x:scan(y)
        elif isinstance(x,str):strings[x]+=1
    scan(value)
    # Stable, frequent keys first; intern repeated strings only when likely smaller.
    key_list=[k for k,_ in keys.most_common()]
    str_list=[s for s,n in strings.most_common() if n>1 and (len(encode(s))-6)*(n-1)>10]
    ki={k:i for i,k in enumerate(key_list)};si={s:i for i,s in enumerate(str_list)}
    shape_list=[k for k,_ in shapes.most_common()]; shape_ids={k:i for i,k in enumerate(shape_list)}
    tokens,encode_text=text_codec(strings.keys())
    def node(x):
        if isinstance(x,dict):
            return [0,shape_ids[tuple(x.keys())],*map(node,x.values())]
        if isinstance(x,list):return [1,*map(node,x)]
        if isinstance(x,str):return si[x] if x in si else encode_text(x)
        if type(x) in (int,float):return [2,x]
        if x is None or type(x) is bool:return x
        raise TypeError(type(x).__name__)
    return {"format":"cr-dict-v3","keys":key_list,"strings":[encode_text(x) for x in str_list],"tokens":tokens,"shapes":[[ki[k] for k in shape] for shape in shape_list],"root":node(value)}

def unpack(p):
    if p["format"] not in ("cr-dict-v1","cr-dict-v2","cr-dict-v3"):raise ValueError("format")
    keys=p["keys"];strings=p["strings"];v3=p["format"]=="cr-dict-v3"
    tokens=p.get("tokens",[])
    if v3:
        if not isinstance(tokens,list) or len(tokens)>TOKEN_MAX-TOKEN_START+1 or any(not isinstance(t,str) for t in tokens):raise ValueError("tokens")
        strings=[decode_text(x,tokens) for x in strings]
    def node(x):
        if isinstance(x,list):
            if not x:raise ValueError("empty node")
            if x[0]==0 and p["format"] in ("cr-dict-v2","cr-dict-v3"):
                shapes=p["shapes"]
                if len(x)<2 or type(x[1]) is not int or not 0<=x[1]<len(shapes):raise ValueError("shape")
                shape=shapes[x[1]]
                if len(shape)!=len(x)-2 or len(set(shape))!=len(shape):raise ValueError("shape length")
                if any(type(k) is not int or not 0<=k<len(keys) for k in shape):raise ValueError("key")
                return {keys[k]:node(v) for k,v in zip(shape,x[2:])}
            if x[0]==0 and p["format"]=="cr-dict-v1" and len(x)%2==1:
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
        if isinstance(x,str):return decode_text(x,tokens) if v3 else x
        if x is None or isinstance(x,bool):return x
        raise ValueError("scalar")
    return node(p["root"])

def compact_workspace(d,folder):
    """Retain full job and search inputs; defer only dedicated workspace payloads."""
    folder=pathlib.Path(folder)
    if "workspace_ref" in d:raise ValueError("reserved field")
    details={k:d[k] for k in ("database","monitoring","quality") if k in d}
    raw_details=encode(details)
    sha=hashlib.sha256(raw_details).hexdigest()
    filename="workspace-"+sha[:24]+".json"
    (folder/filename).write_bytes(raw_details)
    initial=dict(d)
    if "database" in details:initial["database"]={"sources":details["database"].get("sources",[])}
    if "monitoring" in details:
        initial["monitoring"]={"employers":[{k:r[k] for k in ("id","name","aliases") if k in r} for r in details["monitoring"].get("employers",[])]}
    if "quality" in details:initial["quality"]={k:v for k,v in details["quality"].items() if k!="candidates"}
    initial["workspace_ref"]={"file":filename,"sha256":sha}
    compact=encode(pack(initial))
    decoded=unpack(json.loads(compact));ref=decoded.pop("workspace_ref")
    decoded.update(json.loads((folder/ref["file"]).read_bytes()))
    if encode(decoded)!=encode(d):raise ValueError("workspace compact reconstruction mismatch")
    packed=gzip.compress(compact,compresslevel=6,mtime=0)
    assert gzip.decompress(packed)==compact
    (folder/"core.json.compact").write_bytes(compact)
    (folder/"core.json.compact.gz").write_bytes(packed)
    return {"initial_compact_bytes":len(compact),"initial_gzip_bytes":len(packed),"workspace_bytes":len(raw_details)}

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
    print("WORKSPACE SPLIT PASS",json.dumps(compact_workspace(d,path.parent)))
if __name__=="__main__":main()
