"""Curated official sources, deliberately separate from local pay/ranking and automatic jobs."""
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
HOSTS={"www.samsungcareers.com","www.samsung.com","talent.hyundai.com","www.hyundai.com","talent.skhynix.com","news.skhynix.com","www.siemens.com","press.siemens.com","www.bosch.com","www.se.com","careers.se.com","www.rockwellautomation.com","www.sec.gov","careers.honeywell.com","careers.lg.com","www.lge.co.kr","careers.mobis.com","www.mobis.com","www.ls-electric.com","www.palantir.com","investors.palantir.com","www.doosanenerbility.com","www.hanwhaaerospace.com","recruit.hd.com","www.hd-hyundaielectric.com","www.samsungshi.com"}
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
            if type(x["value"]) is not int or x["value"]<=0 or x["currency"] not in ("KRW","USD","EUR") or not x["period"] or not x["scope"]:raise ValueError("fact")
            if x["label"] not in ("매출액","중위 직원 연간 총보상"):raise ValueError("metric")
            if x["label"]=="중위 직원 연간 총보상" and ("신입/한국법인 연봉 아님" not in x["scope"] or urlsplit(x["source"]).hostname!="www.sec.gov"):raise ValueError("pay scope")
    return d
def main():
    p=ROOT/"config/official-company-evidence.json"
    d=check(json.loads(p.read_text(encoding="utf-8")))
    print("OFFICIAL COMPANY EVIDENCE PASS",len(d["rows"]),sum(len(r["facts"]) for r in d["rows"]))
if __name__=="__main__":main()
