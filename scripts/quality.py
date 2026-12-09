"""Conservative quality audit. Keep every source ID and raw value; never infer a new deadline."""
import argparse, datetime as dt, http.client, itertools, json, pathlib, re, urllib.parse, urllib.request, urllib.error
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from scripts.collect import KST, atomic_write
from scripts.database import norm, safe_url, date_value, stamp_value, validate

MAX_LINKS=30
ALLOWED=("job.alio.go.kr","www.data.go.kr","saramin.co.kr","jobkorea.co.kr","work24.go.kr","incruit.com","jasoseol.com","gist.ac.kr","job.pusan.ac.kr","materials.careerlink.kr","www.iae.co.kr")
CLOSED={"마감","마감됨","접수마감","접수종료","종료","N"}
OPEN={"진행중","접수중","모집중","Y"}
FIELDS=("start","deadline","deadline_time","region","employment","education","pay","qualifications","recruit_count")
UNKNOWN={"","미확인","지역 미확인","연봉 미확인","고용형태 미확인","원문 확인","공고에서 처우 확인 필요"}
def known(v):return v is not None and str(v).strip() not in UNKNOWN
def title_key(s):return norm(s).casefold()
def bare_title(s):
    return norm(re.sub(r"^\s*[\[(（]?\s*(?:수정공고|수정|정정공고|정정|재공고|재채용|재모집|추가공고|추가모집)\s*[\])）:：-]?\s*","",norm(s),flags=re.I)).casefold()
def detail_identity(url):
    p=safe_url(url);h=p.hostname.lower();q=urllib.parse.parse_qs(p.query)
    def host(base):return h==base or h.endswith("."+base)
    if h=="job.alio.go.kr" and p.path.lower().endswith("/recruitview.do") and q.get("idx"):return "alio:"+q["idx"][0]
    if host("saramin.co.kr") and q.get("rec_idx") and ("/job" in p.path or "/jobs/" in p.path):return "saramin:"+q["rec_idx"][0]
    if host("jobkorea.co.kr"):
        m=re.search(r"/Recruit/GI_Read/(\d+)(?:/|$)",p.path,re.I)
        if m:return "jobkorea:"+m[1]
    if host("work24.go.kr") and q.get("wantedAuthNo") and "empDetail" in p.path:return "work24:"+q["wantedAuthNo"][0]
    if host("incruit.com"):
        m=re.search(r"/jobs/(\d+)(?:/|$)",p.path)
        if m:return "incruit:"+m[1]
    if host("jasoseol.com"):
        m=re.search(r"/career/(\d+)(?:/|$)",p.path)
        if m:return "jasoseol:"+m[1]
    return None

def link_kind(j):
    if j.get("source_id")=="alio_csv" or (j.get("source_id")=="cleaneye" and not j.get("application_url")):return "search"
    return "detail_id" if detail_identity(j["url"]) else "unverified_scope"

def status(j,now):
    today=now.date()
    start,end=date_value(j.get("start")),date_value(j.get("deadline"))
    registered=date_value(j.get("registered_date"))
    raw=re.sub(r"\s+","",str(j.get("source_status") or ""))
    flags=[]
    if registered and end and registered>end:flags.append("registration_after_deadline")
    if raw in OPEN and (end and end<today or start and start>today):flags.append("source_date_conflict")
    if raw in CLOSED and start and start>today:flags.append("source_date_conflict")
    if end and end<today:return "closed_by_date",flags
    if end==today and j.get("deadline_time"):
        t=dt.datetime.combine(end,dt.time.fromisoformat(j["deadline_time"]),KST)
        if now>=t:return "closed_by_time",flags
    if "source_date_conflict" in flags or j.get("source_collision"):return "conflict",flags
    if raw in CLOSED:return "closed_by_source",flags
    if start and start>today:return "scheduled",flags
    confirmed=date_value(j.get("last_confirmed_date") or j.get("verified_at"))
    last=stamp_value(j.get("last_seen_at"))
    stale=(now-last.astimezone(KST)>dt.timedelta(hours=48)) if last else (confirmed is None or (today-confirmed).days>1)
    if last and last>now+dt.timedelta(minutes=5) or confirmed and confirmed>today:flags.append("future_observation")
    if stale:flags.append("stale")
    if not end:return "date_unknown",flags
    if end==today and not j.get("deadline_time"):
        flags.append("deadline_time_unknown")
        return "due_time_unknown",flags
    if stale:return "stale_open_unknown",flags
    if raw in OPEN and not start:return "source_open_start_unknown",flags
    if start:return "open_by_dates",flags
    return "start_unknown",flags

def allowed_url(url):
    p=safe_url(url);h=p.hostname.lower().rstrip(".")
    return p.scheme=="https" and p.port in (None,443) and any(h==x or h.endswith("."+x) for x in ALLOWED)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None
def probe(url):
    """HEAD only; no login, cookies, page extraction or redirect following."""
    if not allowed_url(url):return {"status":"not_allowed","http":None}
    req=urllib.request.Request(url,method="HEAD",headers={"User-Agent":"CareerRadar-LinkCheck/1.0"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=5) as r:code=r.status
    except urllib.error.HTTPError as e:code=e.code
    except (OSError,ValueError,http.client.HTTPException):return {"status":"network_error","http":None}
    if 200<=code<300:s="reachable"
    elif 300<=code<400:s="redirect"
    elif code in (401,403,405,429):s="access_limited"
    elif code in (404,410):s="not_found"
    else:s="http_other"
    return {"status":s,"http":code}

def compatible(a,b):
    return all(not known(a.get(k)) or not known(b.get(k)) or norm(str(a[k]))==norm(str(b[k])) for k in ("registered_date","start","deadline","deadline_time","region","employment","pay")) and not (re.sub(r"\s+","",str(a.get("source_status") or "")) in OPEN and re.sub(r"\s+","",str(b.get("source_status") or "")) in CLOSED or re.sub(r"\s+","",str(b.get("source_status") or "")) in OPEN and re.sub(r"\s+","",str(a.get("source_status") or "")) in CLOSED)

def audit(d,now,previous=None,checker=probe,check_links=True):
    validate(d)
    previous=previous or {}
    jobs=d["jobs"];byid={j["id"]:j for j in jobs}
    employer={jid:r for r in d.get("monitoring",{}).get("employers",[]) for jid in r["job_ids"]}
    links=sorted({j["url"] for j in jobs})
    oldlinks=previous.get("quality",{}).get("links",{})
    checks={}
    # Rotate unverified/oldest URLs, prioritize previously unchecked URLs; no unbounded requests.
    due=[u for u in links if allowed_url(u)]
    due.sort(key=lambda u:oldlinks.get(u,{}).get("checked_at") or "")
    selected=due[:MAX_LINKS] if check_links else []
    if selected:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for u,r in zip(selected,ex.map(checker,selected)):
                checks[u]={**r,"checked_at":now.isoformat()}
    checks={u:checks.get(u) or oldlinks.get(u) or {"status":"not_checked" if allowed_url(u) else "not_allowed","http":None,"checked_at":None} for u in links}
    records={};buckets=defaultdict(list);direct=defaultdict(list)
    for j in jobs:
        jid=j["id"];r=employer.get(jid,{})
        employer_key=r.get("id") or j["company_id"]
        phase,flags=status(j,now)
        identity=detail_identity(j["url"])
        if j.get("source_collision"):flags.append("source_collision")
        if not identity:flags.append("detail_link_unconfirmed")
        if checks[j["url"]]["status"]=="not_found":flags.append("link_not_found")
        missing=[k for k in FIELDS if not known(j.get(k))]
        records[jid]={"standard_company":r.get("name") or norm(j["company"]),"employer_id":employer_key,
                      "phase":phase,"flags":flags,"missing_fields":missing,"link_kind":link_kind(j),
                      "duplicate_of":None,"related":[],"revision_count":0,"deadline_change_count":0}
        buckets[(employer_key,bare_title(j["title"]))].append(j)
        if identity:direct[(employer_key,title_key(j["title"]),identity)].append(j)
    # Only same recognized listing identifier + same employer + same title + no contradictory data.
    groups=[]
    for identity,rows in direct.items():
        if len(rows)<2:continue
        if any(j.get("source_collision") for j in rows) or any(not compatible(a,b) for a,b in itertools.combinations(rows,2)):continue
        if any(records[j["id"]]["duplicate_of"] for j in rows):continue
        ordered=sorted(rows,key=lambda j:(0 if j["collection_method"]=="api" else 1,len(records[j["id"]]["missing_fields"]),j["id"]))
        root=ordered[0]["id"];ids=[j["id"] for j in ordered]
        for jid in ids[1:]:records[jid]["duplicate_of"]=root
        groups.append({"representative":root,"members":ids,"basis":"same_listing_identifier_title_employer"})
    # Similar/reposted items are never automatically hidden.
    candidates=[]
    for _,rows in buckets.items():
        if len(rows)<2:continue
        for a,b in itertools.combinations(rows[:40],2):
            if records[a["id"]]["duplicate_of"]==b["id"] or records[b["id"]]["duplicate_of"]==a["id"] or (records[a["id"]]["duplicate_of"] and records[a["id"]]["duplicate_of"]==records[b["id"]]["duplicate_of"]):continue
            same_title=title_key(a["title"])==title_key(b["title"])
            dates_differ=any(known(a.get(k)) and known(b.get(k)) and a[k]!=b[k] for k in ("registered_date","start","deadline"))
            explicit=any(re.search(r"재공고|재채용|재모집|추가모집|추가공고",j["title"]) for j in (a,b))
            kind="repost_candidate" if dates_differ or explicit else "duplicate_candidate" if same_title else "revision_candidate"
            pair={"a":a["id"],"b":b["id"],"kind":kind}
            candidates.append(pair)
            for x,y in ((a,b),(b,a)):records[x["id"]]["related"].append({"id":y["id"],"kind":kind})
    for c in d["database"]["changes"]:
        r=records[c["job_id"]]
        if c["kind"]!="updated":continue
        r["revision_count"]+=1
        if "deadline" in c["fields"] or "deadline_time" in c["fields"]:r["deadline_change_count"]+=1
    for j in jobs:j["quality"]=records[j["id"]]
    summary={"raw_jobs":len(jobs),"display_jobs":len(jobs)-sum(bool(r["duplicate_of"]) for r in records.values()),
             "duplicate_groups":len(groups),"suppressed_rows":sum(bool(r["duplicate_of"]) for r in records.values()),
             "candidate_pairs":len(candidates),"missing":dict(Counter(k for r in records.values() for k in r["missing_fields"])),
             "phases":dict(Counter(r["phase"] for r in records.values())),"flags":dict(Counter(k for r in records.values() for k in r["flags"])),
             "link_checks":dict(Counter(v["status"] for v in checks.values())),"checked_this_run":len(selected),
             "deadline_change_records":sum(r["deadline_change_count"] for r in records.values()),
             "revised_jobs":sum(r["revision_count"]>0 for r in records.values())}
    d["quality"]={"version":"1.0","generated_at":now.isoformat(),"summary":summary,"links":checks,"duplicates":groups,"candidates":candidates,
                  "policy":"Confirmed grouping only for recognized identical listing ID, employer and title without conflicting fields. HEAD reachability is not content verification."}
    verify(d)
    return d
def verify(d):
    ids={j["id"] for j in d["jobs"]};q=d["quality"];seen=set()
    for g in q["duplicates"]:
        assert g["representative"] in g["members"] and set(g["members"])<=ids
        assert not (seen & set(g["members"]));seen.update(g["members"])
    for j in d["jobs"]:
        r=j["quality"]
        if r["duplicate_of"]:assert r["duplicate_of"] in ids and r["duplicate_of"]!=j["id"]
        assert all(x["id"] in ids for x in r["related"])
    assert q["summary"]["raw_jobs"]==len(ids)
    assert q["summary"]["display_jobs"]==len(ids)-sum(bool(j["quality"]["duplicate_of"]) for j in d["jobs"])
    return True
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default="data/jobs.json");p.add_argument("--previous");p.add_argument("--no-links",action="store_true");a=p.parse_args()
    path=pathlib.Path(a.data);d=json.loads(path.read_text(encoding="utf-8"));old=json.loads(pathlib.Path(a.previous).read_text(encoding="utf-8")) if a.previous else d
    audit(d,dt.datetime.now(KST),old,check_links=not a.no_links);atomic_write(path,d)
    print("QUALITY PASS:",json.dumps(d["quality"]["summary"],ensure_ascii=False,sort_keys=True))
if __name__=="__main__":main()
