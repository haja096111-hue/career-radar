"""Curated official sources, deliberately separate from local pay/ranking and automatic jobs."""
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
HOSTS={"www.samsungcareers.com","www.samsung.com","talent.hyundai.com","www.hyundai.com","talent.skhynix.com","news.skhynix.com","www.siemens.com","press.siemens.com","www.bosch.com","www.se.com","careers.se.com","www.rockwellautomation.com","www.sec.gov","careers.honeywell.com","careers.lg.com","www.lge.co.kr","careers.mobis.com","www.mobis.com","www.ls-electric.com","www.palantir.com","investors.palantir.com","www.doosanenerbility.com","www.hanwhaaerospace.com","recruit.hd.com","www.hd-hyundaielectric.com","www.samsungshi.com","images.samsung.com"}
def url(u):
    p=urlsplit(u)
    if p.scheme!="https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443) or p.query or p.fragment:
        raise ValueError("invalid official source")
def check(d):
    if d["version"]!=1 or not isinstance(d["rows"],list):raise ValueError("version")
    ids=set()
    for r in d["rows"]:
        if r["id"] in ids or r["automation"]!="link_only" or r["country"] not in ("KR","US","DE","FR"):raise ValueError("identity or policy")
        ids.add(r["id"])
        for k in ("career","finance","welfare"):
            if r[k] is not None:url(r[k])
        for x in r["facts"]:
            url(x["source"])
            if type(x["value"]) is not int or x["value"]<=0 or (x.get("currency") not in ("KRW","USD","EUR") and x.get("unit")!="명") or not x["period"] or not x["scope"]:raise ValueError("fact")
            if x["label"] not in ("매출액","중위 직원 연간 총보상","직원 1인 연간 평균 보상","육아휴직 사용 직원 수"):raise ValueError("metric")
            if x["label"] in ("직원 1인 연간 평균 보상","육아휴직 사용 직원 수"):
                if r["country"]!="KR" or r["id"]!="kr-samsung-electronics" or urlsplit(x["source"]).hostname!="images.samsung.com" or x.get("report_page")!=251 or x["period"]!="2025 사업연도":raise ValueError("report evidence")
                if x["label"]=="직원 1인 연간 평균 보상" and (x.get("currency")!="KRW" or "신입초임 아님" not in x["scope"] or "국내 본사 별도 기준" not in x["scope"] or x.get("unit") is not None):raise ValueError("average scope")
                if x["label"]=="육아휴직 사용 직원 수" and (x.get("unit")!="명" or x.get("currency") is not None or "연중" not in x["scope"]):raise ValueError("welfare scope")
            elif x.get("currency") not in ("KRW","USD","EUR") or x.get("unit") is not None:raise ValueError("currency")
            if x["label"]=="중위 직원 연간 총보상" and ("신입/한국법인 연봉 아님" not in x["scope"] or urlsplit(x["source"]).hostname!="www.sec.gov"):raise ValueError("pay scope")
    return d
def main():
    p=ROOT/"config/official-company-evidence.json"
    d=check(json.loads(p.read_text(encoding="utf-8")))
    print("OFFICIAL COMPANY EVIDENCE PASS",len(d["rows"]),sum(len(r["facts"]) for r in d["rows"]))
if __name__=="__main__":main()
