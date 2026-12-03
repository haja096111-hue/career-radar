"""V2.0: comparable, source-scoped employer evidence; no inferred career scores."""
import argparse, csv, datetime as dt, json, math, os, pathlib, re, sqlite3
from collections import defaultdict, Counter
from scripts.collect import KST, atomic_write
from scripts.database import digest, safe_url
from scripts.compensation import fetch_dart, dart_companies
from scripts.monitor import legalkey

SEOUL="https://www.data.go.kr/data/15143306/fileData.do"
DART="https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS003&apiId=2019016"
METRICS={"staff":"명","payroll_welfare_per_person":"원","payroll_welfare_total":"원","revenue":"원","public_income":"원","public_expense":"원","operating_profit":"원","net_income":"원","assets":"원","liabilities":"원","equity":"원","staff_yoy":"%","revenue_yoy":"%","operating_margin":"%","debt_equity":"%","tenure_years":"년"}
SOURCES={"alio_pay","local_pay","seoul_finance","dart_finance","dart_staff"}
METRICS.update({"regular_staff":"명","contract_staff":"명","regular_staff_yoy":"%","public_funding_receipts":"원","public_funding_outlays":"원","government_net_support":"원","public_funding_receipts_yoy":"%","welfare_total":"원","welfare_payroll":"원","welfare_nonpayroll":"원","welfare_childcare":"원","welfare_education":"원","welfare_health":"원","welfare_housing":"원","welfare_selective":"원","welfare_culture":"원","welfare_fund_balance":"원","parental_leave_users":"명","maternity_leave_users":"명","childcare_reduced_hours_users":"명","pregnancy_reduced_hours_users":"명","flexible_hours_users":"명","remote_work_users":"명","family_care_leave_users":"명","family_care_break_users":"명"})
SOURCES.update({"alio_staff","alio_income","alio_welfare","alio_balance","alio_policy"})
METRICS.update({"leave_policy_payment":"원","retirement_policy_payment":"원","public_statement_revenue":"원","public_statement_revenue_yoy":"%","public_statement_margin":"%"})
SOURCES.update({"alio_financial_statements"})
def num(x):
    if x is None or isinstance(x,bool):return None
    s=str(x).strip().replace(",","")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?",s):return None
    v=float(s)
    return v if math.isfinite(v) else None

def row(source,key,company,year,metric,value,scope,basis,url,observed,ref="",region="",monitor_id=None,derived_from=None):
    if value is None:return None
    ident=digest("growth",json.dumps([source,key,year,metric,scope,basis],ensure_ascii=False))
    return dict(id=ident,source_id=source,employer_key=key,company=company,year=year,metric=metric,value=value,unit=METRICS[metric],scope=scope,basis=basis,source_url=url,observed_at=observed,source_ref=ref,region=region,monitor_id=monitor_id,derived_from=derived_from or [],confidence="calculated_from_official" if derived_from else "official_disclosure")

def validate(rows):
    seen=set()
    for x in rows:
        if x["id"] in seen:raise ValueError("duplicate growth record")
        seen.add(x["id"])
        if x["source_id"] not in SOURCES or x["metric"] not in METRICS or x["unit"]!=METRICS[x["metric"]] or x["basis"] not in ("actual","unspecified"):raise ValueError("dimensions")
        if type(x["year"])!=int or not 2000<=x["year"]<=2100 or type(x["value"]) not in (int,float) or not math.isfinite(x["value"]):raise ValueError("value")
        if x["metric"] in ("staff","payroll_welfare_per_person","payroll_welfare_total","assets","liabilities","tenure_years") and x["value"]<0:raise ValueError("negative nonnegative metric")
        if not x["scope"] or not x["company"]:raise ValueError("missing scope")
        safe_url(x["source_url"])
    if any(not set(x["derived_from"])<=seen for x in rows):raise ValueError("missing calculation inputs")
    return True

def unique(rows):
    out={}
    for x in rows:
        if not x:continue
        if x["id"] in out and out[x["id"]]["value"]!=x["value"]:raise ValueError("conflicting values")
        out[x["id"]]=x
    return list(out.values())

def compensation_rows(d):
    out=[]
    for p in d.get("compensation",{}).get("records",[]):
        if p["kind"] not in ("average","local_average"):continue
        source="alio_pay" if p["kind"]=="average" else "local_pay"
        scope=("ALIO 보수 공시 상시종업원·일반정규직" if source=="alio_pay" else "지방출자출연기관 보수 공시 직원수")+" / "+(p.get("scope") or "범위 미확인")+((" / "+p["source_ref"]) if source=="alio_pay" and p.get("source_ref") else "")
        def add(m,v):
            v=num(v)
            if v is not None and v>=0:out.append(row(source,p["employer_key"],p["company"],p["year"],m,v,scope,p["basis"],p["source_url"],p["observed_at"],p["id"],p.get("region",""),p.get("monitor_id")))
        add("staff",p.get("staff"))
        k="per_person_krw" if source=="alio_pay" else "organization_total_krw"
        for name,v in p.get("components",{}).get(k,{}).items():
            if re.sub(r"\s+","",name)=="급여성복리후생비":add("payroll_welfare_per_person" if source=="alio_pay" else "payroll_welfare_total",v)
    return unique(out)

def seoul_rows(path,now):
    raw=pathlib.Path(path).read_bytes()
    if not raw or len(raw)>2_000_000:raise ValueError("CSV size")
    for enc in ("utf-8-sig","cp949"):
        try:s=raw.decode(enc);break
        except UnicodeDecodeError:continue
    else:raise ValueError("CSV encoding")
    reader=csv.DictReader(s.splitlines())
    names={re.sub(r"\s+","",k):k for k in reader.fieldnames or []}
    columns={"자산":"assets","부채":"liabilities","자본":"equity","수익":"public_income","비용":"public_expense","순이익":"net_income"}
    if not {"구분",*columns}<=names.keys():raise ValueError("unexpected official finance CSV headers")
    out=[]
    for line in reader:
        year=re.fullmatch(r"(20\d\d)(?:년|년도)?",str(line[names["구분"]]).strip())
        if not year:continue
        for label,m in columns.items():
            n=num(line[names[label]])
            if n is not None:out.append(row("seoul_finance","seoul_facilities","서울시설공단",int(year[1]),m,round(n*1000000),"공단 결산 / 수익은 민간 매출과 별개","actual",SEOUL,now.isoformat(),"백만원 / "+label))
    if not out:raise ValueError("no financial data")
    return unique(out)

def dart_financial(payload,code,name,year,now):
    if payload.get("status")=="013":return []
    if payload.get("status")!="000" or not isinstance(payload.get("list"),list):raise ValueError("DART finance response")
    out=[]
    mapping={("BS","자산총계"):"assets",("BS","부채총계"):"liabilities",("BS","자본총계"):"equity",("IS","매출액"):"revenue",("IS","영업이익"):"operating_profit",("IS","당기순이익"):"net_income"}
    for x in payload["list"]:
        receipt=str(x.get("rcept_no",""));fs=x.get("fs_div")
        if str(x.get("bsns_year"))!=str(year) or x.get("reprt_code")!="11011" or fs not in ("CFS","OFS") or x.get("currency")!="KRW" or not re.fullmatch(r"\d{14}",receipt):continue
        m=mapping.get((x.get("sj_div"),str(x.get("account_nm","")).strip()))
        if not m:continue
        for i,prefix in enumerate(("thstrm","frmtrm","bfefrmtrm")):
            # Confirm calendar-year end and do not use quarterly or non-calendar records.
            date=str(x.get(prefix+"_dt",""));y=year-i
            if not re.search(str(y)+r"[.\-/]12[.\-/]31(?:\D|$)",date):continue
            n=num(x.get(prefix+"_amount"))
            if n is not None:out.append(row("dart_finance",code,name,y,m,n,fs,"actual","https://dart.fss.or.kr/dsaf001/main.do?rcpNo="+receipt,now.isoformat(),receipt))
    return unique(out)

def dart_staff(payload,code,name,year,now):
    if payload.get("status")=="013":return []
    if payload.get("status")!="000" or not isinstance(payload.get("list"),list):raise ValueError("DART staff response")
    out=[]
    for x in payload["list"]:
        if x.get("corp_code")!=code:raise ValueError("DART identity mismatch")
        receipt=str(x.get("rcept_no",""))
        if not re.fullmatch(r"\d{14}",receipt) or x.get("stlm_dt")!=str(year)+"-12-31":continue
        scope=" / ".join(str(x.get(k) or "미확인") for k in ("fo_bbm","sexdstn"))
        for m,raw in (("staff",x.get("sm")),("tenure_years",x.get("avrg_cnwk_sdytrn"))):
            # Explicit year suffix or decimal years only; no interpretation of year/month strings.
            if m=="tenure_years":
                match=re.fullmatch(r"(\d+(?:\.\d+)?)\s*년",str(raw).strip())
                n=num(match[1]) if match else None
            else:n=num(raw)
            if n is not None and n>=0:out.append(row("dart_staff",code,name,year,m,n,scope,"actual","https://dart.fss.or.kr/dsaf001/main.do?rcpNo="+receipt,now.isoformat(),receipt))
    return unique(out)

def dart_batch(d,now,key,state,fetch=fetch_dart):
    idx=dart_companies(fetch("corpCode.xml",key));targets={}
    for e in d.get("monitoring",{}).get("employers",[]):
        if e.get("category") not in ("private_candidate","foreign_candidate","private_observed"):continue
        matches=idx.get(legalkey(e["name"]),[])
        if len(matches)==1:targets[matches[0][1]]=matches[0][0]
    codes=sorted(targets);start=int(state.get("cursor",0))%max(1,len(codes));batch=(codes+codes)[start:start+min(5,len(codes))]
    out=[];year=now.year-1
    for code in batch:
        for endpoint,parser in (("fnlttSinglAcnt.json",dart_financial),("empSttus.json",dart_staff)):
            out.extend(parser(json.loads(fetch(endpoint,key,corp_code=code,bsns_year=year,reprt_code="11011")),code,targets[code],year,now))
    state.update(cursor=(start+len(batch))%max(1,len(codes)),requested_companies=len(batch),eligible_companies=len(codes))
    return unique(out)

def calculations(rows):
    groups=defaultdict(dict)
    for x in rows:
        if x["basis"]=="actual" and not x["derived_from"]:
            groups[(x["source_id"],x["employer_key"],x["scope"])][(x["metric"],x["year"])]=x
    out=[]
    for g in groups.values():
        for (m,y),a in g.items():
            def add(metric,b):
                if b is None or b["value"]<=0:return
                v=(a["value"]/b["value"]-(1 if metric.endswith("_yoy") else 0))*100
                out.append(row(a["source_id"],a["employer_key"],a["company"],y,metric,round(v,2),a["scope"],"actual",a["source_url"],a["observed_at"],a["source_ref"],a["region"],a["monitor_id"],[a["id"],b["id"]]))
            if m in ("staff","revenue","regular_staff","public_funding_receipts","public_statement_revenue"):add(m+"_yoy",g.get((m,y-1)))
            if m=="operating_profit":
                add("operating_margin",g.get(("revenue",y)))
                add("public_statement_margin",g.get(("public_statement_revenue",y)))
            if m=="liabilities":add("debt_equity",g.get(("equity",y)))
    return unique(out)

def summarize(rows):
    return {"records":len(rows),"employers":len({(r["source_id"],r["employer_key"]) for r in rows}),"metrics":dict(Counter(r["metric"] for r in rows)),"sources":dict(Counter(r["source_id"] for r in rows))}

def refresh(d,old,now,seoul_path,key="",allowed=False):
    prev=old.get("growth",{});states=dict(prev.get("sources",{}));rows=[x for x in prev.get("records",[]) if not x["derived_from"]]
    def run(ids,loader,enabled=True,merge=False):
        nonlocal rows
        s=dict(states.get(ids[0],{}));s["attempted_at"]=now.isoformat()
        if not enabled:s.update(status="skipped",reason="인증키 또는 이용조건 미설정")
        else:
            try:
                new=unique(loader())
                if not new or any(x["source_id"] not in ids for x in new):raise ValueError("empty or wrong source")
                validate(new)
                # Never erase a previously published record merely because it is absent in a new export.
                kept={x["id"]:x for x in rows};kept.update({x["id"]:x for x in new})
                rows=list(kept.values());s.update(status="success",last_success_at=now.isoformat(),fetched_count=len(new));s.pop("reason",None);s.pop("error_type",None)
            except Exception as e:
                s.update(status="failed_retained",error_type=type(e).__name__)
                if ids[0].startswith("alio_") and isinstance(e,ValueError):
                    print("ALIO PARSE ERROR:",ids[0],str(e)[:180])
        for id in ids:states[id]=dict(s)
    for id,upstream in (("alio_pay","alio"),("local_pay","local")):
        if d.get("compensation",{}).get("sources",{}).get(upstream,{}).get("status")!="success":
            # Older verified upstream records are still usable; distinguish reuse from a fresh fetch.
            selected=[x for x in compensation_rows(d) if x["source_id"]==id]
            if selected:
                kept={x["id"]:x for x in rows};kept.update({x["id"]:x for x in selected});rows=list(kept.values())
            states[id]={"status":"upstream_retained","attempted_at":now.isoformat(),"fetched_count":0}
        else:
            run([id],lambda:[x for x in compensation_rows(d) if x["source_id"]==id])
            if states[id]["status"]=="success":
                states[id]["status"]="upstream_reused"
                states[id]["last_success_at"]=d["compensation"]["sources"][upstream].get("last_success_at")
                states[id]["reprocessed_count"]=states[id].pop("fetched_count")
                states[id]["fetched_count"]=0
    run(["seoul_finance"],lambda:seoul_rows(seoul_path,now))
    from scripts.alio_growth import workbook_rows
    for kind in ("staff","income","welfare","balance","policy"):
        run(["alio_"+kind],lambda kind=kind:workbook_rows(kind,pathlib.Path("/tmp/alio-growth-"+kind+".xlsx"),now))
    from scripts.alio_finance import finance_rows
    run(["alio_financial_statements"],lambda:finance_rows(pathlib.Path("/tmp/alio-finance.json"),now))
    dart_state=dict(states.get("dart_finance",{}))
    run(["dart_finance","dart_staff"],lambda:dart_batch(d,now,key,dart_state),bool(key and allowed),True)
    if states["dart_finance"]["status"]=="success":
        for id in ("dart_finance","dart_staff"):states[id].update({k:v for k,v in dart_state.items() if k in ("cursor","requested_companies","eligible_companies")})
    rows=sorted(unique(rows+calculations(rows)),key=lambda x:x["id"]);validate(rows)
    coverage=dict(prev.get("finance_coverage",{}))
    try:
        incoming=json.loads(pathlib.Path("/tmp/alio-finance-coverage.json").read_text())
        if not isinstance(incoming["codes"],list) or any(not re.fullmatch(r"C\d{4}",x) for x in incoming["codes"]):raise ValueError("invalid directory codes")
        coverage.update(incoming)
    except (OSError,ValueError,KeyError,TypeError):pass
    from urllib.parse import parse_qs,urlparse
    by_kind=defaultdict(set)
    for r in rows:
        if r["source_id"]=="alio_financial_statements":
            q=parse_qs(urlparse(r["source_url"]).query)
            if q.get("apbaId") and q.get("reportFormRootNo"):by_kind[q["apbaId"][0]].add(q["reportFormRootNo"][0])
    coverage.update(collected_codes=sorted(by_kind),both_statements_codes=sorted(k for k,v in by_kind.items() if {"3120","3130"}<=v))
    print("FINANCE COVERAGE:",json.dumps({k:v for k,v in coverage.items() if k not in ("codes","collected_codes","both_statements_codes")},ensure_ascii=False),"collected",len(by_kind),"both",len(coverage["both_statements_codes"]))
    return {"version":"1.0","generated_at":now.isoformat(),"records":rows,"sources":states,"summary":summarize(rows),"finance_coverage":coverage}

def sqlite_build(g,path):
    validate(g["records"]);p=pathlib.Path(path);tmp=p.with_suffix(".tmp");tmp.unlink(missing_ok=True)
    c=sqlite3.connect(tmp)
    try:
        c.executescript("CREATE TABLE evidence(id TEXT PRIMARY KEY,company TEXT NOT NULL,employer_key TEXT NOT NULL,year INTEGER NOT NULL,metric TEXT NOT NULL,value REAL NOT NULL,unit TEXT NOT NULL,source_id TEXT NOT NULL,scope TEXT NOT NULL,basis TEXT NOT NULL,record_json TEXT NOT NULL);CREATE INDEX metric_lookup ON evidence(metric,year,source_id,basis,scope);CREATE TABLE sources(id TEXT PRIMARY KEY,record_json TEXT NOT NULL);")
        c.executemany("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?)",[(x["id"],x["company"],x["employer_key"],x["year"],x["metric"],x["value"],x["unit"],x["source_id"],x["scope"],x["basis"],json.dumps(x,ensure_ascii=False)) for x in g["records"]])
        c.executemany("INSERT INTO sources VALUES(?,?)",[(k,json.dumps(v,ensure_ascii=False)) for k,v in sorted(g["sources"].items())])
        if c.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise ValueError("SQLite integrity")
        c.commit()
    finally:c.close()
    tmp.replace(p)

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--previous");p.add_argument("--seoul",default="/tmp/seoul-finance.csv");p.add_argument("--sqlite");p.add_argument("--validate-only",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"))
    if a.validate_only:
        g=d["growth"];validate(g["records"])
        if g["summary"]!=summarize(g["records"]):raise ValueError("growth summary mismatch")
    else:
        old=json.loads(pathlib.Path(a.previous).read_text(encoding="utf-8")) if a.previous else d
        g=refresh(d,old,dt.datetime.now(KST),a.seoul,os.getenv("DART_API_KEY","").strip(),os.getenv("DART_REDISTRIBUTION_ALLOWED")=="true");d["growth"]=g;atomic_write(path,d)
    if a.sqlite:sqlite_build(g,a.sqlite)
    print("GROWTH PASS:",json.dumps(g["summary"],ensure_ascii=False));print("GROWTH SOURCES:",json.dumps(g["sources"],ensure_ascii=False))
if __name__=="__main__":main()
