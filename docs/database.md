# Career Radar V1.4 데이터베이스 규격

## 저장 구조
- data/jobs.json: 공개 공고와 기업·출처·변경·수집 이력의 정본. 스키마 버전 1.4.
- data/recruitment.sqlite: 배포 시 같은 JSON에서 생성한 읽기 전용 다운로드용 관계형 데이터베이스. SQL 서버·유료 DB 없음.
- 테이블: companies, sources, jobs, job_sources, collection_runs, changes, metadata.
- companies.id는 NFKC 및 공백 정규화한 표시 이름의 SHA-256 기반 내부 ID. 법인번호·사업자번호가 아니며 동명이인이나 별칭의 법인 일치는 검증하지 않음.
- jobs.id는 기존 ID 보존. 신규 출처는 출처명과 원천 ID로 구성한다(예: saramin:123). 서로 다른 사이트의 동일 공고 판별은 V1.8에서 수행한다.
- jobs.source_id와 source_refs는 원문 및 추가 참고 URL에 대한 출처 식별 관계. 원문 호스트 식별은 자동 연동이나 원문 실시간 확인을 의미하지 않는다.
- 날짜는 YYYY-MM-DD, 정확한 시각이 확인된 경우 ISO 8601 오프셋 포함. 마감 시각은 한국시간 HH:MM. 급여는 확인된 연간 만원 단위 숫자만, 미확인은 null.
- first_seen_date/first_seen_at, last_confirmed_date/last_seen_at, recorded_at: 최초 발견일·확인 시각·등록 시각을 분리. 과거 수동 자료는 기존 확인일만 승계하며 새 확인 시각을 생성하지 않는다.
- changes: imported(기존 이관), created(새 발견), updated(필드별 이전/이후 값). 같은 원천 ID의 날짜·직무·조건 변경 기록.
- collection_runs: 출처별 실제 실행 시도와 성공·실패·건너뜀 결과. 설정 검사만으로 실행 성공을 기록하지 않는다.
- 신규 검색 결과에서 누락됐다는 이유만으로 기존 공고 삭제 또는 마감 처리하지 않는다.
- 공개 데이터만 포함. API 인증키·개인 프로필·스크랩·자소서는 포함하지 않는다.
- 이전 JSON을 보존한 뒤 수집 및 정규화. 정규화 검증 실패 시 저장하지 않는다. SQLite 외래키와 integrity_check 통과 후 배포.
- JSON 및 SQLite는 GitHub Pages에서 내려받을 수 있다. 데이터베이스 화면에는 최근 변경/실행 이력 100개와 기업 200개까지만 표시하며 원본 다운로드에는 전체 기록을 유지한다.
## 테스트 및 제한
- python3 -m unittest discover -s tests -p 'test_*.py' -v
- python3 -m scripts.database --validate-only --sqlite /tmp/recruitment.sqlite
- Chromium 배포 전 회귀 검사, 배포 후 실제 공개 JSON 및 SQLite 바이트 일치 검증.
- 실제 API 미연동 상태라 신규 API 수집 결과는 검증하지 못함. 기존 공고의 내용 진위는 별도 원문 재확인 필요.
