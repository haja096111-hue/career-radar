"""Bounded, optional Tavily source discovery. No source prose, salary or benefit facts imported.
Fail closed unless account usage confirms a free plan with zero pay-as-you-go limit.
"""
import argparse,datetime as dt,json,os,pathlib,re,urllib.parse,urllib.request,urllib.error
from scripts.collect import atomic_write,KST

MAX_RESPONSE=2*1024*1024
MAX_SEARCHES=3
RESERVE=50
API="https://api.tavily.com"
# Known official domains already reviewed in the existing directory.
TARGETS=(
    ("현대자동차","hyundai.com","채용 복리후생 인재채용"),
    ("현대모비스","mobis.com","채용 복리후생 인재채용"),
    ("한화에어로스페이스","hanwhaaerospace.com","채용 복리후생 인재채용"),
)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("redirect not allowed")

def request(key,route,payload=None):
    if route not in ("/usage","/search"):raise ValueError("route")
    req=urllib.request.Request(API+route,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode("utf-8"),headers={"Authorization":"Bearer "+key,"Accept":"application/json","Content-Type":"application/json"})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as r:
        raw=r.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE:raise ValueError("response size")
    d=json.loads(raw)
    if not isinstance(d,dict):raise ValueError("response schema")
    return d

def budget(d):
    a=d.get("account");k=d.get("key")
    if not isinstance(a,dict) or not isinstance(k,dict):return 0
    if str(a.get("current_plan","")).casefold() not in ("researcher","free"):return 0
    # Null/missing does not establish that paid overage is disabled.
    if type(a.get("paygo_limit")) is not int or a["paygo_limit"]!=0:return 0
    if type(a.get("paygo_usage")) is not int or a["paygo_usage"]!=0:return 0
    fields=(a.get("plan_limit"),a.get("plan_usage"),k.get("limit"),k.get("usage"))
    if any(type(v) is not int or v<0 for v in fields):return 0
    limit,used,klimit,kused=fields
    if limit!=1000 or used>limit or kused>klimit:return 0
    return max(0,min(MAX_SEARCHES,limit-used-RESERVE,klimit-kused-RESERVE))

def official_url(url,domain):
    if not isinstance(url,str) or len(url)>2048:return None
    try:
        p=urllib.parse.urlsplit(url)
        h=p.hostname or ""
        if p.scheme!="https" or p.username or p.password or p.port not in (None,443) or (h!=domain and not h.endswith("."+domain)):return None
        if any(ord(c)<32 or ord(c)==127 for c in url):return None
        # Avoid storing query strings, fragments, session IDs or opaque tracking data.
        if p.query or not p.path or re.search(r"(?i)(login|logout|session|token|password|auth)",p.path):return None
        return urllib.parse.urlunsplit(("https",h,p.path,"",""))
    except ValueError:return None

def discover(key,fetch=request):
    out={"status":"missing_key","searches_attempted":0,"candidates":[]}
    if not key:return out
    try:usage=fetch(key,"/usage")
    except Exception as e:return {**out,"status":"usage_check_failed","error_type":type(e).__name__}
    out["status"]="usage_verified_no_search"
    allowance=budget(usage)
    if not allowance:return {**out,"status":"usage_verified_budget_or_billing_unconfirmed"}
    for name,domain,topic in TARGETS[:allowance]:
        try:
            # Recheck shared account before each credit-consuming call.
            if budget(fetch(key,"/usage"))<1:break
            out["searches_attempted"]+=1
            result=fetch(key,"/search",{"query":name+" "+topic,"search_depth":"basic","max_results":5,"include_domains":[domain],"auto_parameters":False,"include_answer":False,"include_raw_content":False,"include_images":False})
            rows=result.get("results")
            if not isinstance(rows,list):raise ValueError("results")
            urls=sorted({u for r in rows if isinstance(r,dict) and (u:=official_url(r.get("url"),domain))})
            out["candidates"].extend({"company":name,"url":u,"status":"search_candidate_only","scope":"원문·법인·이용조건 별도 검증 필요"} for u in urls)
        except Exception as e:
            out["status"]="search_failed_retained"
            out["error_type"]=type(e).__name__
            return out
    out["status"]="search_candidates" if out["candidates"] else "no_verified_candidate"
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default="/tmp/tavily-source-discovery.json");a=p.parse_args()
    result=discover(os.getenv("TAVILY_API_KEY","").strip())
    result["checked_at"]=dt.datetime.now(KST).isoformat()
    path=pathlib.Path(a.out);path.parent.mkdir(parents=True,exist_ok=True);atomic_write(path,result)
    print("TAVILY DISCOVERY",json.dumps({"status":result["status"],"searches_attempted":result["searches_attempted"],"candidate_count":len(result["candidates"])},ensure_ascii=False))
if __name__=="__main__":main()
