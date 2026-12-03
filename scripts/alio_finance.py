"""Annual ALIO statement tables, with source URLs, units and accounting scopes."""
import json,re
from scripts.growth import row,num,unique
from scripts.database import digest
MAP={"자산총계":"assets","부채총계":"liabilities","자본총계":"equity","순매출":"public_statement_revenue","영업이익":"operating_profit","당기순이익":"net_income","총수익":"public_income","총비용":"public_expense"}
def compact(s):return re.sub(r"\s+","",str(s))
def parse_table(entry,now):
    code=entry["code"];company=entry["company"];url=entry["url"];kind=entry["kind"]
    if not re.fullmatch(r"C\d{4}",code) or url!=f"https://alio.go.kr/item/itemReportTerm.do?apbaId={code}&reportFormRootNo="+("3120" if kind=="balance" else "3130"):raise ValueError("source identity")
    context=compact(entry["context"])
    if "단위:백만원" not in context:return []
    # Do not mix fund accounts, separate/consolidated accounts or accounting standards.
    names=re.findall(r"요약(?:연결|별도)?(?:재무상태표|포괄손익계산서|손익계산서)\((?:K-IFRS|K-GAAP)\)",context)
    if len(set(names))!=1 or "고유사업" not in context or "기금계정" in context:return []
    name=names[0];standard=re.search(r"\((K-IFRS|K-GAAP)\)",name)[1]
    if (kind=="balance")!=("재무상태표" in name):return []
    scope="ALIO 고유사업 / "+standard+" / "+("연결" if "연결" in name else "별도·비연결 표기")
    out=[];years={}
    for cells in entry["rows"]:
        if not cells:continue
        # Annual closing columns only, reject half-year and quarters.
        if compact(cells[0])=="구분":
            years={i:int(m[1]) for i,x in enumerate(cells) if (m:=re.fullmatch(r"(20\d\d)년결산",compact(x)))}
            continue
        label=compact(cells[0]);metric=MAP.get(label)
        if not metric or not years:continue
        if kind=="balance" and metric not in ("assets","liabilities","equity"):continue
        if kind=="income" and metric in ("assets","liabilities","equity"):continue
        for i,y in years.items():
            if i>=len(cells) or y>=now.year:continue
            n=num(cells[i])
            if n is None or (metric in ("assets","liabilities") and n<0):continue
            out.append(row("alio_financial_statements",digest("alio-corp",code),company,y,metric,round(n*1000000),scope,"actual",url,now.isoformat(),name+" / "+label+" / 백만원"))
    return unique(out)
def finance_rows(path,now):
    entries=json.loads(path.read_text(encoding="utf-8"))
    out=[]
    # Conflicting disclosures within one institution/report must not erase all other institutions.
    groups={}
    for entry in entries:
        groups.setdefault((entry["code"],entry["kind"]),[]).append(entry)
    for identity,group in groups.items():
        try:out.extend(unique([r for entry in group for r in parse_table(entry,now)]))
        except (ValueError,KeyError,TypeError) as e:print("ALIO FINANCE REJECTED",identity,str(e)[:120])
    out=unique(out)
    if not out:raise ValueError("no valid annual statement records")
    return out

def finance_coverage(manifest, previous, records):
    """Separate actual parsed records from attempts, empty reports and request errors."""
    codes=manifest["catalog_codes"];batch=manifest["batch_codes"];updates=manifest["outcomes"]
    if len(codes)<100 or len(codes)>1000 or len(set(codes))!=len(codes) or any(not re.fullmatch(r"C\d{4}",c) for c in codes):
        raise ValueError("invalid coverage catalog")
    if manifest["catalog_source"] not in {"https://alio.go.kr/organ/organDisclosureList.do","https://alio.go.kr/mobile/item/itemList.do","https://alio.go.kr/item/itemOrganList.do?apbaId=C0070","https://alio.go.kr/item/itemOrganList.do?reportFormRootNo=B1010"}:raise ValueError("invalid coverage source")
    catalog_status=manifest.get("catalog_status","fresh")
    verified_at=manifest.get("catalog_verified_at")
    if catalog_status not in ("fresh","cached"):raise ValueError("invalid catalog status")
    if catalog_status=="cached":
        if not verified_at or verified_at!=previous.get("catalog_verified_at") or sorted(codes)!=sorted(previous.get("catalog_codes",[])) or manifest["catalog_source"]!=previous.get("catalog_source"):
            raise ValueError("unverified cached catalog")
    if not batch or len(batch)>80 or len(batch)!=len(set(batch)) or not set(batch)<=set(codes) or set(updates)!=set(batch):
        raise ValueError("invalid coverage batch")
    history={c:dict(v) for c,v in previous.get("outcomes",{}).items() if c in codes}
    valid={}
    for r in records:
        if r["source_id"]!="alio_financial_statements" or r["derived_from"]:continue
        m=re.fullmatch(r"https://alio\.go\.kr/item/itemReportTerm\.do\?apbaId=(C\d{4})&reportFormRootNo=(3120|3130)",r["source_url"])
        if m and m[1] in codes:
            valid.setdefault(m[1],set()).add("balance" if m[2]=="3120" else "income")
    for c in batch:
        if set(updates[c])!={"balance","income"}:raise ValueError("incomplete report attempts")
        for k,item in updates[c].items():
            if item["status"] not in ("table_found","no_valid_table","request_error") or type(item["tables"]) is not int or item["tables"]<0 or not item["attempted_at"]:
                raise ValueError("invalid report outcome")
            if (item["status"]=="table_found")!=(item["tables"]>0):raise ValueError("inconsistent table count")
        history[c]=updates[c]
    return dict(catalog_source=manifest["catalog_source"],catalog_status=catalog_status,catalog_verified_at=verified_at,catalog_total=len(codes),catalog_codes=sorted(codes),
        batch_attempted=len(batch),attempted_count=sum(set(history.get(c,{}))=={"balance","income"} for c in codes),
        any_report_count=len(valid),both_report_count=sum(v=={"balance","income"} for v in valid.values()),
        balance_count=sum("balance" in v for v in valid.values()),income_count=sum("income" in v for v in valid.values()),
        request_error_count=sum(any(x.get("status")=="request_error" for x in v.values()) for v in history.values()),
        outcomes=history)
