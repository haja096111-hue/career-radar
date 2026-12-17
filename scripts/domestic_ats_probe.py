"""Read-only Greenhouse source evaluation; aggregate counts only, not a public feed."""
import datetime as dt,json,re,urllib.request,urllib.parse,pathlib
from scripts.collect import KST,atomic_write
BOARDS={"coupang":{"name":"Coupang","hosts":{"www.coupang.jobs","coupang.jobs","job-boards.greenhouse.io","boards.greenhouse.io"}},"krafton":{"name":"KRAFTON","hosts":{"job-boards.greenhouse.io","boards.greenhouse.io","careers.krafton.com"}}}
DOC="https://developers.greenhouse.io/job-board.html"
KOREA=re.compile(r"\b(?:Seoul|South Korea|Republic of Korea|Busan|Pangyo|Incheon|Suwon|Korea)\b|서울|부산|판교|인천|수원|대한민국|한국",re.I)
TECH=re.compile(r"engineer|technician|automation|robot|maintenance|mechanical|electrical|facility|manufactur|설비|자동화|기계|전기|품질|안전|엔지니어",re.I)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("redirect")
def fetch(board):
    assert board in BOARDS
    req=urllib.request.Request("https://boards-api.greenhouse.io/v1/boards/"+board+"/jobs",headers={"Accept":"application/json","User-Agent":"Career Radar source evaluation/1.0"})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=25) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError("limit")
    return json.loads(raw)
def summarize(board,d):
    rows=d["jobs"];total=d["meta"]["total"]
    if type(total) is not int or not isinstance(rows,list) or len(rows)!=total or total>10000:raise ValueError("incomplete")
    ids=set();kr=tech=0
    for r in rows:
        ident=r.get("id");title=r.get("title");loc=(r.get("location") or {}).get("name");u=urllib.parse.urlsplit(r.get("absolute_url") or "")
        if type(ident) is not int or ident<=0 or ident in ids or not isinstance(title,str) or not title or u.scheme!="https" or u.hostname not in BOARDS[board]["hosts"] or u.username or u.password or u.port not in (None,443):raise ValueError("row identity")
        ids.add(ident)
        if isinstance(loc,str) and KOREA.search(loc):
            kr+=1;tech+=int(bool(TECH.search(title)))
    return {"status":"response_verified","total":total,"korea_location_mentions":kr,"korea_technical_title_candidates":tech,"publication":"not_authorized","source":"https://boards-api.greenhouse.io/v1/boards/"+board+"/jobs"}
def main():
    result={"checked_at":dt.datetime.now(KST).isoformat(),"reference":DOC,"boards":{}}
    for board in BOARDS:
        try:result["boards"][board]=summarize(board,fetch(board))
        except Exception as e:result["boards"][board]={"status":"failed","error_type":type(e).__name__,"publication":"not_authorized"}
    atomic_write(pathlib.Path("/tmp/domestic-ats-probe.json"),result)
    print("DOMESTIC ATS PROBE",json.dumps(result["boards"],ensure_ascii=False))
if __name__=="__main__":main()
