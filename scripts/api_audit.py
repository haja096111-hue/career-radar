"""Read-only V2.2 API audit. Never log credentials, response bodies or exception messages."""
import datetime as dt
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from scripts import public_jobs, private_jobs
ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = ROOT / "config/api-catalog.json"

def renewal(expires, today):
    if not expires:
        return {"days_left": None, "renewal": "unknown"}
    days = (dt.date.fromisoformat(expires) - today).days
    return {"days_left": days, "renewal": "expired" if days < 0 else "due" if days <= 90 else "valid"}

def read_https(url, params):
    if not url.startswith("https://"):
        raise ValueError("HTTPS required")
    req = urllib.request.Request(url+"?"+urllib.parse.urlencode(params), headers={"Accept":"application/json, application/xml"})
    with urllib.request.urlopen(req, timeout=18) as f:
        raw = f.read(8_000_001)
    if len(raw)>8_000_000:
        raise ValueError("oversized response")
    return raw

def xml_summary(raw):
    if re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
        raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    tag=lambda x:x.rsplit("}",1)[-1]
    if tag(root.tag).lower() in ("openapi_serviceresponse","error","errors","html"):
        raise ValueError("error response")
    for el in root.iter():
        if tag(el.tag).lower() in ("resultcode","returnreasoncode","errcode"):
            if (el.text or "").strip() not in ("0","00","0000","NORMAL_SERVICE"):
                raise ValueError("API error")
    if not any(tag(el.tag).lower()=="body" for el in root.iter()) and not any(tag(el.tag).lower() in ("item","row","items","list") for el in root.iter()):
        raise ValueError("unknown XML envelope")
    names=sorted({tag(el.tag) for el in root.iter() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",tag(el.tag))})
    return {"root":tag(root.tag) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",tag(root.tag)) else "other","fields":names[:100],"item_count":sum(tag(x.tag).lower() in ("item","row") for x in root.iter())}

def ftc_groups(raw):
    if len(raw)>8_000_000 or re.search(br"<!\\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    local=lambda tag:tag.rsplit("}",1)[-1]
    statuses=[(el.text or "").strip() for el in root.iter() if local(el.tag)=="resultCode"]
    if not statuses or any(code not in ("00","0","0000") for code in statuses):raise ValueError("FTC status")
    groups=[]
    for parent in root.iter():
        fields={local(el.tag):(el.text or "").strip() for el in parent}
        if fields.get("unityGrupCode") and fields.get("unityGrupNm"):
            code=fields["unityGrupCode"]
            if not re.fullmatch(r"[A-Za-z0-9]{1,20}",code):raise ValueError("FTC group code")
            groups.append(code)
    totals=[(el.text or "").strip() for el in root.iter() if local(el.tag)=="totalCount"]
    total=int(totals[0]) if totals and totals[0].isdigit() else None
    if not groups or len(set(groups))!=len(groups) or (total is not None and total<len(groups)):raise ValueError("FTC missing or inconsistent group rows")
    return {"rows":len(groups),"reported_total":total}

def probe(kind,key):
    if kind=="alio":
        rows,total=public_jobs.request(key,1)
        now=dt.datetime.now(public_jobs.KST)
        valid=sum(1 for row in rows if public_jobs.normalize(row,now,public_jobs.API_SOURCE))
        return {"rows":len(rows),"normalized":valid,"reported_total":total}
    if kind in ("general","open"):
        if kind=="general":
            raw=read_https(private_jobs.ROOT+private_jobs.SPECS[private_jobs.GENERAL][0],{"authKey":key,"callTp":"L","returnType":"XML","startPage":1,"display":10})
            try:rows,total=private_jobs.parse_xml(raw,private_jobs.GENERAL)
            except ValueError:
                # Safe structural diagnosis: root tag, numeric status only.
                try:
                    root=ET.fromstring(raw)
                    code=root.findtext(".//resultCode") or root.findtext(".//errorCode") or ""
                    name=root.tag.rsplit("}",1)[-1]
                    error_text=" ".join((e.text or "") for e in root.iter() if e.tag=="error")
                    categories=[label for label,pattern in (("membership",r"개인회원|기업회원|개인 회원|기업 회원|member"),("auth",r"인증|auth|인증키"),("permission",r"권한|허가|승인|permission|denied"),("ip",r"\bIP\b|아이피"),("parameter",r"파라미터|필수|parameter|요청변수"),("quota",r"트래픽|횟수|초과|quota"),("service",r"서비스|시스템|장애|service")) if re.search(pattern,error_text,re.I)]
                    print("WORK24 GENERAL DIAGNOSTIC",json.dumps({"error_categories":categories,"root":name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",name) else "other","code":code if re.fullmatch(r"[0-9]{1,8}",code) else None,"total_present":root.find("total") is not None,"fields":sorted({e.tag for e in root.iter() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",e.tag)})[:40],"known_error":next((v for v in ("INVALID_AUTH_KEY","SERVICE_KEY_IS_NOT_REGISTERED_ERROR","SERVICE_ACCESS_DENIED_ERROR","UNREGISTERED_KEY","NO_DATA") if any((e.text or "").strip()==v for e in root.iter())),None)}))
                except ET.ParseError:print("WORK24 GENERAL DIAGNOSTIC non-XML")
                raise
        else:rows,total=private_jobs.request(key,private_jobs.OPEN,{},1)
        return {"rows":len(rows),"reported_total":total}
    if kind=="cleaneye":
        return xml_summary(read_https("https://apis.data.go.kr/B551982/openApiEmployInfo/openXmlEmployInfo",{"serviceKey":key,"sidoCd":"007001","type":"xml"}))
    if kind=="sido":
        year=dt.datetime.now(public_jobs.KST).year
        return xml_summary(read_https("https://apis.data.go.kr/B551982/openApiSidoCd3/openXmlSidoCd2",{"serviceKey":key,"pageNo":1,"numOfRows":300,"type":"xml","ac_year":year}))
    if kind=="ftc":
        month=str(dt.datetime.now(public_jobs.KST).year)+"05"
        raw=read_https("https://apis.data.go.kr/1130000/appnGroupSttusList/appnGroupSttusListApi",{"ServiceKey":key,"pageNo":1,"numOfRows":10,"presentnYear":month})
        try:return {**ftc_groups(raw),"requested_month":month}
        except ValueError:
            try:
                root=ET.fromstring(raw);code=root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or ""
                print("FTC DIAGNOSTIC",json.dumps({"requested_month":month,"code":code if re.fullmatch(r"[0-9]{1,8}",code) else None,"fields":sorted({e.tag for e in root.iter() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",e.tag)})[:60]}))
            except ET.ParseError:print("FTC DIAGNOSTIC non-XML")
            raise
    if kind=="dart":
        data=json.loads(read_https("https://opendart.fss.or.kr/api/company.json",{"crtfc_key":key,"corp_code":"00126380"}))
        if data.get("status")!="000" or not data.get("corp_code"):
            raise ValueError("DART error response")
        return {"company_response":True}
    raise ValueError("unknown probe")

def audit(catalog, env, today, call=probe):
    result=[]
    for source in catalog["sources"]:
        key=env.get(source["secret"],"").strip()
        permission=source.get("permission")
        info={"secret":source["secret"],"name":source["name"],"tier":source["tier"],"proposed_cadence":source["cadence"],"expires_on":source.get("expires_on"),**renewal(source.get("expires_on"),today),"registered":bool(key),"redistribution_flag":(env.get(permission)=="true") if permission else None,"probe":"not_planned"}
        if not key:
            info["probe"]="missing_secret"
        elif source.get("probe"):
            if info["renewal"]=="expired":
                info["probe"]="expired"
            else:
                try:
                    info["result"]=call(source["probe"],key)
                    info["probe"]="response_verified"
                except Exception as exc:
                    info["probe"]="failed"
                    info["error_type"]=type(exc).__name__
        result.append(info)
    return result

def main():
    config=json.loads(CATALOG.read_text(encoding="utf-8"))
    report=audit(config,os.environ,dt.datetime.now(public_jobs.KST).date())
    for row in report:
        print("API AUDIT",json.dumps(row,ensure_ascii=False))
    print("API AUDIT SUMMARY",json.dumps({"configured":sum(r["registered"] for r in report),"total":len(report),"verified":sum(r["probe"]=="response_verified" for r in report),"failed":sum(r["probe"]=="failed" for r in report)},ensure_ascii=False))
    # No response body or user data is persisted. Only source metadata and aggregate checks.
    snapshot=ROOT/"data/jobs.json"
    d=json.loads(snapshot.read_text(encoding="utf-8"))
    print("SNAPSHOT BASELINE",json.dumps({"bytes":snapshot.stat().st_size,"jobs":len(d.get("jobs",[])),"growth_records":len(d.get("growth",{}).get("records",[])),"compensation_records":len(d.get("compensation",{}).get("records",[]))},ensure_ascii=False))

if __name__=="__main__":
    main()
