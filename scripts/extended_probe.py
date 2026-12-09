"""Read-only schema probes. Output field names and aggregate metadata, never keys or records."""
import os,json,re,datetime as dt,xml.etree.ElementTree as ET
from scripts.api_audit import read_https
from scripts.collect import KST
def xmlshape(raw):
    if re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    tag=lambda e:e.tag.rsplit("}",1)[-1]
    fields=sorted({tag(e) for e in root.iter() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",tag(e))})
    total=root.findtext(".//totalCount")
    code=root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or ""
    groups={}
    for e in root.iter():
        names=sorted({tag(c) for c in e if len(c)==0})
        if len(names)>=3 and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",x) for x in names):
            groups.setdefault(tag(e),{"fields":names,"count":0})["count"]+=1
    return {"code":code if code.isdigit() and len(code)<=4 else None,"total":int(total) if total and total.isdigit() else None,"fields":fields[:100],"rows":groups}
def jsonshape(raw):
    d=json.loads(raw)["response"]
    h=d["header"];b=d["body"];items=b.get("items") or {}
    rows=items.get("item",[]) if isinstance(items,dict) else items
    if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list):raise ValueError("unknown rows")
    def safe_fields(row):return sorted(k for k in row if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",k))
    return {"code":str(h.get("resultCode")) if str(h.get("resultCode")).isdigit() else None,"total":b.get("totalCount") if str(b.get("totalCount")).isdigit() else None,"rows":len(rows),"fields":sorted({k for row in rows for k in safe_fields(row)})}
def main():
    year=dt.datetime.now(KST).year
    specs=[
      ("FTC_AFFILIATE_API_KEY","ftc_bulk","https://apis.data.go.kr/1130000/appnGroupAffiList/appnGroupAffiListApi",{"pageNo":1,"numOfRows":100,"presentnYear":str(year)+"05"},"ServiceKey",xmlshape),
      ("FSC_CORP_API_KEY","fsc_corp","https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2",{"pageNo":1,"numOfRows":10,"resultType":"json","crno":"1101113892240"},"ServiceKey",jsonshape),
      ("FSC_FINANCE_API_KEY","fsc_finance","https://apis.data.go.kr/1160100/service/GetFinaStatInfoService_V2/getSummFinaStat_V2",{"pageNo":1,"numOfRows":10,"resultType":"json","crno":"1746110000741","bizYear":"2019"},"serviceKey",jsonshape),
      ("CLEANEYE_API_KEY","cleaneye_007005","https://apis.data.go.kr/B551982/openApiEmployInfo/openXmlEmployInfo",{"sidoCd":"007005","type":"xml"},"serviceKey",xmlshape)]
    for env,name,url,params,param,parser in specs:
        key=os.getenv(env,"").strip()
        if not key:print("SCHEMA",name,"missing key");continue
        try:
            raw=read_https(url,{**params,param:key})
            result=parser(raw)
            if name=="cleaneye_007005":
                root=ET.fromstring(raw);message=(root.findtext(".//resultMsg") or "").strip()
                result["message_categories"]=[n for n,p in [("no_data",r"없|NO.?DATA|NODATA|0건"),("invalid",r"오류|잘못|INVALID|ERROR"),("success",r"정상|SUCCESS|NORMAL")] if re.search(p,message,re.I)]
                result["message_present"]=bool(message)
            print("SCHEMA",name,json.dumps(result,ensure_ascii=False))
        except Exception as e:print("SCHEMA",name,"failed",type(e).__name__)
if __name__=="__main__":main()
