"""Daily collection, disabled unless redistribution is explicitly authorized."""
import os,json,urllib.request,urllib.parse,datetime,pathlib,time
p=pathlib.Path("data/jobs.json")
old=json.loads(p.read_text(encoding="utf-8"))
now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
key=os.environ.get("SARAMIN_API_KEY","")
if not key or os.environ.get("SARAMIN_REDISTRIBUTION_ALLOWED")!="true":
    print("Collection disabled: approved API key and redistribution permission required.")
    raise SystemExit(0)
jobs={}
try:
    for keyword in ["생산기술","설비기술","자동화","기계설계","품질관리","장비기술","제어","정비"]:
        params=urllib.parse.urlencode({"access-key":key,"keywords":keyword,"count":40,"start":0})
        req=urllib.request.Request("https://oapi.saramin.co.kr/job-search?"+params,headers={"Accept":"application/json"})
        with urllib.request.urlopen(req,timeout=25) as r:
            d=json.load(r)
        for j in d.get("jobs",{}).get("job",[]):
            pos=j.get("position",{})
            ts=j.get("expiration-timestamp")
            start_ts=j.get("opening-timestamp")
            start=datetime.datetime.fromtimestamp(int(start_ts),now.tzinfo).date().isoformat() if start_ts else ""
            deadline=datetime.datetime.fromtimestamp(int(ts),now.tzinfo).date().isoformat() if ts else ""
            if deadline and deadline<now.date().isoformat(): continue
            company=j.get("company",{}).get("detail",{}).get("name","")
            url=j.get("url","")
            if not url.startswith("https://"): continue
            ident=str(j.get("id") or url)
            jobs[ident]={"id":ident,"company":company,"title":pos.get("title",""),"region":pos.get("location",{}).get("name","").replace("&gt;",">"),"salary":j.get("salary",{}).get("name","연봉 미확인"),"pay":None,"start":start,"employment":pos.get("job-type",{}).get("name",""),"deadline":deadline,"url":url,"source":"사람인","description":pos.get("job-code",{}).get("name","")}
        time.sleep(1)
except Exception as e:
    print("Collection failed:",type(e).__name__)
    raise SystemExit(1)
manual=[j for j in old.get("jobs",[]) if j.get("source","").startswith("수동") and (not j.get("deadline") or j["deadline"]>=now.date().isoformat())]
p.write_text(json.dumps({"updated_at":now.isoformat(),"status":"사람인 검색 표본 (최대 320건 요청) + 수동 확인 공고; 연봉 정량 확인 필요","jobs":manual+list(jobs.values())},ensure_ascii=False,indent=2),encoding="utf-8")
