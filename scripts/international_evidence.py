"""Bounded public evidence from documented job-board metadata and UK open disclosure.
Separate from domestic normalized jobs, salary ranking and personal data.
SEC collection requires explicitly configured operator contact.
"""
import argparse,csv,datetime as dt,io,json,math,os,re,time,urllib.request,urllib.parse,urllib.error
from pathlib import Path
from html.parser import HTMLParser
from scripts.collect import atomic_write,KST

BOARDS={"zoox":"Zoox (Amazon 계열)","woven-by-toyota":"Woven by Toyota","palantir":"Palantir Technologies","mujininc":"Mujin","anybotics":"ANYbotics","osaro":"OSARO","tri":"Toyota Research Institute","weride":"WeRide","capstan-medical":"Capstan Medical","solestial":"Solestial"}
UK_IDS={"235":"SAMSUNG ELECTRONICS (UK) LIMITED","155":"SIEMENS PLC","11172":"SIEMENS INDUSTRY SOFTWARE LIMITED","10544":"ROBERT BOSCH LIMITED","10902":"SCHNEIDER ELECTRIC LIMITED","6286":"HONEYWELL CONTROL SYSTEMS LIMITED","377":"SIEMENS MOBILITY LIMITED","380":"SIEMENS ENERGY LIMITED","6897":"JAGUAR LAND ROVER LIMITED","9017":"NISSAN MOTOR MANUFACTURING (UK) LIMITED","1041":"AIRBUS OPERATIONS LIMITED","10599":"ROLLS-ROYCE PLC","14935":"BAE SYSTEMS (OPERATIONS) LIMITED","24532":"ROLLS-ROYCE SOLUTIONS UK LIMITED"}
CIKS={"0001024478":"Rockwell Automation","0000773840":"Honeywell","0001321655":"Palantir Technologies"}
LEVER_DOC="https://github.com/lever/postings-api"
UK_DATA="https://gender-pay-gap.service.gov.uk/viewing/download-data/2025"
UK_LICENSE="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
SEC_DOC="https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data"
TECH=re.compile(r"engineer|engineering|mechanic|maintenance|manufactur|automation|robot|technician|quality|test|controls?|electrical|mechatronic|production|hardware|software|設備|機械|電気|制御|開発|品質|技術|設計|생산|설비|자동화|설계|품질",re.I)
MAX_BYTES=12*1024*1024
MAX_PAGES=4
PAGE=100

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("unexpected redirect")

def get(url,agent="Career Radar public-evidence/1.0 (https://github.com/haja096111-hue/career-radar)"):
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!="https" or parsed.hostname not in {"api.lever.co","gender-pay-gap.service.gov.uk","data.sec.gov"} or parsed.username or parsed.password or parsed.port not in (None,443):
        raise ValueError("unapproved origin")
    opener=urllib.request.build_opener(NoRedirect)
    req=urllib.request.Request(url,headers={"User-Agent":agent,"Accept":"application/json,text/csv","Accept-Encoding":"identity"})
    with opener.open(req,timeout=25) as resp:
        raw=resp.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("response limit")
        return raw

def text(v,n=250):
    if not isinstance(v,str):return None
    v=" ".join(v.split())
    return v[:n] if v else None

def number(v):
    if type(v) not in (float,int) or not math.isfinite(v):return None
    return v

def salary(row):
    s=row.get("salaryRange")
    if not isinstance(s,dict):return None
    low,high=number(s.get("min")),number(s.get("max"))
    cur=s.get("currency");interval=text(s.get("interval"),40)
    if low is None or high is None or not 0<low<=high or not isinstance(cur,str) or not re.fullmatch("[A-Z]{3}",cur) or not interval:return None
    return {"min":low,"max":high,"currency":cur,"interval":interval,"scope":"공고 명시 범위 · 실제 지급 연봉 아님"}

BENEFIT_RULES={
    "health_insurance":r"\b(?:medical|health|dental|vision)\s+(?:insurance|coverage|plans?)\b",
    "retirement":r"(?:\b401\s*\(k\)(?!\w)|\b(?:retirement plan|pension plan)\b)",
    "paid_leave":r"\b(?:paid time off|paid vacation|paid sick leave|PTO)\b",
    "parental_leave":r"\b(?:paid parental leave|parental leave|maternity leave|paternity leave)\b",
    "equity":r"\b(?:stock options|equity grants|restricted stock units)\b",
    "education":r"\b(?:tuition reimbursement|education allowance|learning stipend|professional development budget)\b",
    "commuter":r"\b(?:commuter benefits?|commuting allowance|transportation allowance)\b",
}
class BenefitText(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.lines=[];self.buf=[]
    def handle_data(self,data):self.buf.append(data)
    def handle_starttag(self,tag,attrs):
        if tag in ("li","p","br","div"):self.flush()
    def handle_endtag(self,tag):
        if tag in ("li","p","div"):self.flush()
    def flush(self):
        line=" ".join("".join(self.buf).split());self.buf=[]
        if line:self.lines.append(line)
def benefit_mentions(row):
    # Only a section explicitly labelled benefits; keep categories, not source prose.
    groups=row.get("lists")
    if not isinstance(groups,list):return []
    found=set()
    for g in groups:
        if not isinstance(g,dict) or not isinstance(g.get("text"),str) or not isinstance(g.get("content"),str):continue
        heading=" ".join(g["text"].strip().lower().rstrip(":").split())
        if not re.fullmatch(r"(?:our |employee |company |what we offer: )?(?:benefits|benefits and perks|benefits & perks|compensation and benefits|compensation & benefits|benefits package)",heading):continue
        parser=BenefitText();parser.feed(g["content"][:100000]);parser.flush()
        for line in parser.lines:
            if re.search(r"\b(?:no|not|without|unpaid|ineligible|excluded|excludes|may|depending|subject to|eligible for|eligibility)\b",line,re.I):continue
            for key,pattern in BENEFIT_RULES.items():
                if re.search(pattern,line,re.I):found.add(key)
    return sorted(found)

def lever_row(board,row):
    ident=row.get("id");title=text(row.get("text"));url=row.get("hostedUrl")
    if not isinstance(ident,str) or not re.fullmatch("[0-9a-fA-F-]{36}",ident) or not title or not isinstance(url,str):raise ValueError("posting shape")
    p=urllib.parse.urlsplit(url)
    if p.scheme!="https" or p.netloc!="jobs.lever.co" or p.path.rstrip("/")!="/"+board+"/"+ident or p.query or p.fragment:raise ValueError("posting origin")
    cat=row.get("categories") or {}
    loc=text(cat.get("location"));country=row.get("country")
    if not isinstance(country,str) or not re.fullmatch("[A-Z]{2}",country):country=None
    if not TECH.search(title):return None
    return {"id":board+":"+ident,"company":BOARDS[board],"title":title,"location":loc,"country":country,"employment":text(cat.get("commitment"),80),"workplace":text(row.get("workplaceType"),30),"salary_range":salary(row),"benefit_mentions":benefit_mentions(row),"url":url,"eligibility":"지원 자격·비자·마감일 원문 확인 필요"}

def lever(board,fetch=get,sleep=time.sleep):
    seen={};raw_ids=set();complete=False
    for page in range(MAX_PAGES):
        raw=fetch("https://api.lever.co/v0/postings/"+board+"?mode=json&skip="+str(page*PAGE)+"&limit="+str(PAGE))
        rows=json.loads(raw)
        if not isinstance(rows,list) or len(rows)>PAGE:raise ValueError("pagination shape")
        for row in rows:
            if not isinstance(row,dict) or row.get("id") in raw_ids:raise ValueError("duplicate or invalid posting")
            raw_ids.add(row.get("id"))
            item=lever_row(board,row)
            if item:seen[item["id"]]=item
        if len(rows)<PAGE:complete=True;break
        sleep(.7)
    return sorted(seen.values(),key=lambda r:(r["country"]!="KR",r["title"],r["id"])),len(raw_ids),complete

def uk_rows(raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required={"EmployerName","EmployerId","CompanyNumber","DiffMeanHourlyPercent","DiffMedianHourlyPercent","MaleBonusPercent","FemaleBonusPercent","EmployerSize"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):raise ValueError("UK CSV schema")
    out={}
    def percent(s,share=False):
        if not s or not s.strip():return None
        x=float(s)
        if not math.isfinite(x) or (share and not 0<=x<=100) or (not share and x>100):raise ValueError("invalid percentage")
        return x
    for r in reader:
        ident=r["EmployerId"].strip()
        if ident not in UK_IDS:continue
        name=text(r["EmployerName"])
        if not name or name.casefold()!=UK_IDS[ident].casefold() or ident in out:raise ValueError("UK employer identity mismatch")
        out[ident]={"employer_id":ident,"name":name,"company_number":text(r["CompanyNumber"],25),"country":"GB","report_year":"2025-26","mean_hourly_gap_percent":percent(r["DiffMeanHourlyPercent"]),"median_hourly_gap_percent":percent(r["DiffMedianHourlyPercent"]),"male_bonus_share_percent":percent(r["MaleBonusPercent"],True),"female_bonus_share_percent":percent(r["FemaleBonusPercent"],True),"size":text(r["EmployerSize"],40),"scope":"영국 신고 고용주 기준 · 연봉 금액·복지 점수 아님","url":"https://gender-pay-gap.service.gov.uk/employers/"+ident+"/reporting-year-2025/gender-pay-gap-report"}
    if set(out)!=set(UK_IDS):raise ValueError("UK target coverage incomplete")
    return [out[x] for x in sorted(out)]

def sec_rows(cik,raw):
    d=json.loads(raw)
    if str(d.get("cik","")).zfill(10)!=cik:raise ValueError("SEC CIK mismatch")
    facts=d.get("facts",{}).get("us-gaap",{})
    result=[]
    for label,tags,duration in [("매출액",["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet"],True),("자산총계",["Assets"],False),("부채총계",["Liabilities"],False),("당기순이익",["NetIncomeLoss"],True)]:
        candidates=[]
        for rank,tag in enumerate(tags):
            for r in facts.get(tag,{}).get("units",{}).get("USD",[]):
                if r.get("form") not in ("10-K","10-K/A") or number(r.get("val")) is None or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",str(r.get("accn",""))):continue
                try:
                    end=dt.date.fromisoformat(r["end"]);filed=dt.date.fromisoformat(r["filed"])
                    if filed<end or filed>dt.date.today():continue
                    if duration and not 330<=(end-dt.date.fromisoformat(r["start"])).days<=400:continue
                    if not duration and r.get("start"):continue
                except (KeyError,ValueError,TypeError):continue
                candidates.append((end,filed,-rank,tag,r))
        if candidates:
            _,_,_,tag,r=max(candidates,key=lambda x:x[:3])
            acc=r["accn"]
            result.append({"cik":cik,"company":CIKS[cik],"metric":label,"tag":tag,"value":r["val"],"currency":"USD","period_end":r["end"],"filed":r["filed"],"scope":"SEC 10-K 공시 법인 연간 실적/기말 잔액 · 한국법인 아님","url":f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/{acc}-index.html"})
    if not result:raise ValueError("no comparable annual facts")
    return result

def age_ok(state,now,days):
    try:
        delta=now-dt.datetime.fromisoformat(state["last_success_at"])
        return dt.timedelta(0)<=delta<dt.timedelta(days=days)
    except (KeyError,ValueError,TypeError):return False

def collect(old,now,contact="",fetch=get,force=False,sleep=time.sleep):
    result={"version":1,"states":dict(old.get("states",{})),"boards":dict(old.get("boards",{})),"uk":old.get("uk",[]),"sec":dict(old.get("sec",{}))}
    stamp=now.isoformat()
    def run(name,days,action):
        state=result["states"].get(name,{})
        if not force and age_ok(state,now,days) and (not name.startswith("lever:") or state.get("benefit_schema")==1) and (name!='uk:2025' or {r.get('employer_id') for r in result['uk']}==set(UK_IDS)):return
        try:
            meta=action()
            result["states"][name]={"status":"success","last_success_at":stamp,**meta}
        except Exception as e:
            result["states"][name]={**state,"status":"failed_retained","attempted_at":stamp,"error_type":type(e).__name__}
    for b in BOARDS:
        def board_action(b=b):
            rows,raw_count,complete=lever(b,fetch,sleep)
            result["boards"][b]=rows
            return {"raw_count":raw_count,"count":len(rows),"salary_count":sum(r["salary_range"] is not None for r in rows),"benefit_schema":1,"benefit_count":sum(bool(r["benefit_mentions"]) for r in rows),"complete":complete,"source":"https://jobs.lever.co/"+b}
        run("lever:"+b,1,board_action);sleep(.7)
    def uk_action():
        result["uk"]=uk_rows(fetch(UK_DATA))
        return {"count":len(result["uk"]),"source":UK_DATA,"license":UK_LICENSE}
    run("uk:2025",30,uk_action)
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",contact):
        for cik in CIKS:
            def sec_action(cik=cik):
                rows=sec_rows(cik,fetch("https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json","Career Radar "+contact))
                result["sec"][cik]=rows
                return {"count":len(rows),"source":SEC_DOC}
            run("sec:"+cik,30,sec_action);sleep(1)
    else:
        for cik in CIKS:result["states"].setdefault("sec:"+cik,{"status":"contact_required"})
    return result

def target_coverage(d,folder=Path("data")):
    """A 100-target research register, not a count of fully automated firms."""
    inventory=json.loads((folder/"private-source-inventory.json").read_bytes())
    pay=json.loads((folder/"private-pay.json").read_bytes())["companies"]
    finance=json.loads((folder/"private-finance-history.json").read_bytes())["companies"]
    rows=[r for r in inventory["rows"] if r.get("source_state")=="official_group_or_company_link" and r.get("priority") in ("technical_industry","seed_candidate") and re.fullmatch(r"\d{13}",str(r.get("crno",""))) and isinstance(r.get("url"),str) and r["url"].startswith("https://")]
    rows.sort(key=lambda r:(r.get("scope") not in ("single_company","company_name_match"), not bool(finance.get(r["crno"],{}).get("records")),not bool(pay.get(r["crno"],{}).get("observations")),r["name"],r["crno"]))
    result=[];seen=set()
    for r in rows:
        if r["crno"] in seen:continue
        seen.add(r["crno"]);crno=r["crno"]
        result.append({"id":"kr:"+crno,"name":r["name"],"group":r.get("group"),"country":"KR","career_url":r["url"],"career_scope":r.get("scope"),"mode":"link_only","pay_raw_count":len(pay.get(crno,{}).get("observations",[])),"finance_count":len(finance.get(crno,{}).get("records",[])),"benefit_postings":None})
        if len(result)>=100-len(BOARDS):break
    for board,name in BOARDS.items():
        rows=d["boards"].get(board,[])
        state=d["states"].get("lever:"+board,{})
        result.append({"id":"lever:"+board,"name":name,"country":None,"career_url":"https://jobs.lever.co/"+board,"career_scope":"official_ats","mode":"auto_verified" if state.get("status")=="success" else "unverified_or_retained","posting_count":len(rows),"salary_range_count":sum(r.get("salary_range") is not None for r in rows),"benefit_postings":sum(bool(r.get("benefit_mentions")) for r in rows)})
    if len(result)!=100 or len({r["id"] for r in result})!=100:raise ValueError("target coverage")
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default="data/international-evidence.json");p.add_argument("--force",action="store_true");p.add_argument("--require-success",action="store_true");a=p.parse_args()
    path=Path(a.out);old=json.loads(path.read_bytes()) if path.exists() else {}
    d=collect(old,dt.datetime.now(KST),os.getenv("SEC_CONTACT_EMAIL","").strip(),force=a.force)
    if a.require_success and not (any(d["boards"].values()) or d["uk"] or any(d["sec"].values())):raise SystemExit("No verified source output")
    d["target_coverage"]=target_coverage(d)
    path.parent.mkdir(parents=True,exist_ok=True);atomic_write(path,d)
    print("INTERNATIONAL EVIDENCE",json.dumps(d["states"],ensure_ascii=False))
    print("INTERNATIONAL COUNTS",json.dumps({"jobs":sum(len(x) for x in d["boards"].values()),"salary_ranges":sum(r["salary_range"] is not None for x in d["boards"].values() for r in x),"benefit_postings":sum(bool(r.get("benefit_mentions")) for x in d["boards"].values() for r in x),"uk_employers":len(d["uk"]),"sec_facts":sum(len(x) for x in d["sec"].values())}))
if __name__=="__main__":main()
