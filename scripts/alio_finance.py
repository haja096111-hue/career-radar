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
    for entry in entries:out.extend(parse_table(entry,now))
    out=unique(out)
    if not {"assets","liabilities","equity","public_statement_revenue","operating_profit","net_income"}<={r["metric"] for r in out}:raise ValueError("incomplete annual statements")
    return out
