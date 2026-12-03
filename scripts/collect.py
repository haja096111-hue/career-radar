"""Bounded, opt-in collection with atomic snapshots. No credentials are logged."""
import argparse
import copy
import datetime as dt
import html
import json
import os
import pathlib
import tempfile
import time
import urllib.parse
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
KEYWORDS = ("생산기술", "설비기술", "자동화", "기계설계", "품질관리", "장비기술", "제어", "정비")
ENDPOINT = "https://oapi.saramin.co.kr/job-search"
LIMIT = 40

def saramin_job(j, now):
    pos = j.get("position") or {}
    company = ((j.get("company") or {}).get("detail") or {}).get("name")
    title = pos.get("title")
    url = j.get("url")
    raw_id = j.get("id")
    if not raw_id or not isinstance(company, str) or not company.strip() or not isinstance(title, str) or not title.strip() or not isinstance(url, str):
        raise ValueError("missing recruitment identity")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or not (parsed.hostname == "saramin.co.kr" or parsed.hostname.endswith(".saramin.co.kr")):
        raise ValueError("invalid source link")
    def stamp(k):
        v = j.get(k)
        return dt.datetime.fromtimestamp(int(v), KST) if v and int(v) > 0 else None
    start, end = stamp("opening-timestamp"), stamp("expiration-timestamp")
    if start and end and start > end:
        raise ValueError("reversed recruitment dates")
    def name(obj, key):
        return html.unescape(str((obj.get(key) or {}).get("name") or ""))
    return {
        "id": "saramin:" + str(raw_id), "company": html.unescape(company), "title": html.unescape(title),
        "url": url, "region": name(pos, "location"), "salary": name(j, "salary") or "연봉 미확인",
        "pay": None, "start": start.date().isoformat() if start else "",
        "deadline": end.date().isoformat() if end else "", "deadline_time": end.strftime("%H:%M") if end else "",
        "employment": name(pos, "job-type"), "description": name(pos, "job-code"),
        "source": "사람인", "collection_method": "api", "source_id": "saramin",
        "verified_at": now.date().isoformat(), "last_seen_at": now.isoformat(),
    }

def request_page(key, keyword):
    params = urllib.parse.urlencode({"access-key": key, "keywords": keyword, "count": LIMIT, "start": 0})
    req = urllib.request.Request(ENDPOINT+"?"+params, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        payload = json.loads(response.read(8_000_001))
    block = payload.get("jobs")
    if not isinstance(block, dict) or not isinstance(block.get("job"), list):
        raise ValueError("unexpected response")
    return block["job"]

def source_row(j):
    return j.get("source_id") == "saramin" or j.get("source") == "사람인"

def collect(old, key, allowed, now, fetch=request_page, check_only=False, delay=1):
    out = copy.deepcopy(old)
    if not isinstance(out.get("jobs"), list):
        raise ValueError("invalid existing snapshot")
    state = out.setdefault("collection", {})
    sources = state.setdefault("sources", {})
    info = sources.setdefault("saramin", {})
    info["configuration"] = "설정 확인" if key and allowed else "미연동 (인증키 또는 공개 이용 허가 필요)"
    info["configuration_checked_at"] = now.isoformat()
    if check_only:
        info.setdefault("status", "수집 실행 기록 없음" if key and allowed else "미연동")
        return out
    info["last_attempt_at"] = now.isoformat()
    state["attempted_at"] = now.isoformat()
    if not key or not allowed:
        info["status"] = "건너뜀: 인증키 또는 공개 이용 허가 미설정"
        info["job_count"] = sum(source_row(j) for j in out["jobs"])
        out["status"] = "자동 수집 미연동 · 이전 데이터 유지"
        return out
    jobs = {}
    try:
        for keyword in KEYWORDS:
            for raw in fetch(key, keyword):
                job = saramin_job(raw, now)
                jobs[job["id"]] = job
            if delay:
                time.sleep(delay)
    except Exception as exc:
        info["status"] = "수집 실패 · 이전 데이터 유지"
        info["error_type"] = type(exc).__name__
        info["job_count"] = sum(source_row(j) for j in out["jobs"])
        out["status"] = "사람인 수집 실패 · 이전 데이터 유지"
        return out
    # Preserve previously seen rows because the bounded search is not exhaustive.
    merged = {}
    for job in out["jobs"]:
        if source_row(job):
            previous = copy.deepcopy(job)
            raw_id = str(previous.get("id") or "")
            previous["id"] = raw_id if raw_id.startswith("saramin:") else "saramin:" + raw_id
            previous["source_id"] = "saramin"
            previous["collection_method"] = "api"
            merged[previous["id"]] = previous
        else:
            merged[job["id"]] = job
    merged.update(jobs)
    out["jobs"] = list(merged.values())
    out["updated_at"] = now.isoformat()
    info.update(status="수집 성공 (검색 표본)", last_success_at=now.isoformat(),
                job_count=sum(source_row(j) for j in out["jobs"]), fetched_count=len(jobs))
    info.pop("error_type", None)
    out["status"] = "사람인 검색 표본 수집 완료 · 이전 공고 보존 · 실제 모집 여부 원문 확인"
    return out

def atomic_write(path, data):
    fd, temp = tempfile.mkstemp(prefix=".jobs-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--data", default="data/jobs.json")
    args = parser.parse_args()
    path = pathlib.Path(args.data)
    old = json.loads(path.read_text(encoding="utf-8"))
    new = collect(old, os.environ.get("SARAMIN_API_KEY", ""),
                  os.environ.get("SARAMIN_REDISTRIBUTION_ALLOWED") == "true",
                  dt.datetime.now(KST), check_only=args.check_only)
    atomic_write(path, new)
    print(new["collection"]["sources"]["saramin"]["status"])

if __name__ == "__main__":
    main()
