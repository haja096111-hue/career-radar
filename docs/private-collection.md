# V1.6 민간 채용 연결

## 공식 문서
- [고용24 일반채용 목록 API](https://www.work24.go.kr/cm/e/a/0110/selectOpenApiSvcInfo.do?fullApiSvcId=000000000000000000000000000000%5E000000000000000000000000000001)
- [고용24 공채속보 목록 API](https://www.work24.go.kr/cm/e/a/0110/selectOpenApiSvcInfo.do?apiSvcId=000000000000000000000000000002&fullApiSvcId=000000000000000000000000000000%5E000000000000000000000000000079&upprApiSvcId=000000000000000000000000000001)
- [사람인 API](https://oapi.saramin.co.kr/introduce)
- 잡코리아·원티드·인크루트·기업 공식 채용사이트: 해당 서비스의 이용 허가와 공식 데이터 명세가 확보될 때만 추가. 링크 제공과 자동 연동을 구분한다.

## 인증 및 공개 이용 허가
1. 각 공식 서비스에 신청하고, 공개 GitHub Pages 재배포 및 정규화 허용 범위를 확인한다. 인증키만으로 재배포 허가를 가정하지 않는다.
2. 저장소 Settings > Secrets and variables > Actions > Secrets에 일반채용 WORK24_JOBS_API_KEY, 공채속보 WORK24_OPEN_API_KEY를 등록한다. 사람인은 SARAMIN_API_KEY.
3. 재배포 및 정규화가 명시적으로 허용된 경우에만 Variables에서 해당 WORK24_JOBS_REDISTRIBUTION_ALLOWED, WORK24_OPEN_REDISTRIBUTION_ALLOWED, SARAMIN_REDISTRIBUTION_ALLOWED를 true로 등록한다.
4. Actions > Career Radar tested collection and Pages > Run workflow. 수집·운영 상태와 실행 로그로 실제 응답 및 공고 수를 검증한다.
5. 인증키를 공개 저장소, 채팅, 데이터 파일에 넣지 않는다.

## 구현 범위
- 공채속보: 기업 구분 10/40/50(대기업·중견·외국계) 검색.
- 일반채용: 대기업, 외국계, 청년친화강소기업, 연봉 5000만원 이상 조건별 검색 표본. 각 검색 최대 3페이지, 페이지당 100개; 최대 15회 요청, 결과의 합계는 중복 포함 검색 모수이며 전체 시장 건수 아님.
- 기존 사람인 검색 표본 수집 유지. 각 원천의 고유 ID로 중복 제거, 다른 원천 간 중복은 V1.8에서 개선.
- 공고에 명시된 단일 연간 만원 금액만 연봉 수치로 사용. 월급·범위·회사 내규를 임의 환산하지 않는다.
- 일반채용 등록일은 접수 시작일이 아니다. 채용시까지 등은 실제 날짜 미확인으로 기록.
- 공고 출처와 기업규모가 다른 개념임을 명시. 일반채용 출처에 포함된 공공기관을 완전하게 구별할 수 없는 경우 기업규모 미확인.
- 실제 네트워크 API 응답은 승인 및 인증키 등록 후 검증해야 한다. 테스트에서는 모의 데이터만 사용한다.
