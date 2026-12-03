# V1.9 기업 보상 데이터

## 공식 출처와 수집
- ALIO 공식 통계 다운로드: https://alio.go.kr/statistics/employeeAvg.do
- 이용 조건: https://www.data.go.kr/data/15087793/fileData.do (무료, 이용허락범위 제한 없음). 공식 팝업의 직원 평균보수 항목 엑셀만 다운로드한다.
- 지방출자출연기관: https://www.data.go.kr/data/15169932/fileData.do (무료, 이용허락범위 제한 없음). 공식 2023~2025 연도별 시트의 1인당 평균임금을 수집한다.
- OpenDART 직원 현황: https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS002&apiId=2019011 및 고유번호 https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019018. 무료 인증키 필요. 회사명 표기 정규화 후 유일하게 일치하는 상장법인 코드만 대상으로 직전 사업연도 사업보고서를 회당 최대 15개사 조회한다. 원문 접수번호와 사업부문·성별을 보존한다. 전체 회사 평균을 임의로 계산하지 않는다.
- GitHub Settings > Secrets and variables > Actions에 DART_API_KEY를 등록하고, 공개 재배포 이용조건을 확인한 경우에만 DART_REDISTRIBUTION_ALLOWED=true를 변수로 등록한다. 비밀키는 공개 저장소에 넣지 않는다.
- 채용공고: 기존 수집기에서 확인된 단일 연간 만원 수치 pay만 별도 보상 레코드로 가져온다. 공고에 없는 보상은 채우지 않는다.
- 지방공기업(공사·공단) 별도 공식 평균임금 API https://www.data.go.kr/data/15057923/openapi.do 는 인증·응답 검증 전 미연동 상태.

## 의미와 데이터 규격
- source_id, source_url, source_unit, raw_value, amount_krw, year, basis, kind, scope, region, staff, components, observed_at, source_ref, confidence, employer_key, monitor_id 및 match_status 보존.
- 금액은 원 단위로 정규화하고 만원 단위로 화면에 표시. 0, 공백, 미공시, 숫자 아닌 값은 보상으로 채우지 않는다.
- ALIO 일반정규직 평균보수와 신입사원 초임을 별도 저장. 시트의 명시 합계 행 사용(구성항목 합산으로 총액을 추정하지 않음). 완료된 연도와 현재 연도 구분; 현재 연도 열은 파일에 결산/예산 표기가 없어 기준 미구분으로 표시한다.
- 지방기관 구성항목은 기관 전체 지급액이며 1인당 성과급이 아니다. ALIO 구성항목은 공시 1인당 금액이다. 성과상여금과 경영평가 성과급의 중복 합산 금지.
- 기업명 기반 유일 일치만 모니터링에 참고 연결. 법인 동일성 검증 아님. 지방기관 동일 이름 다지역은 연결하지 않는다.
- 비교는 지표·연도·기준을 고정. DART는 사업부문·성별 범위, 지방기관은 설립지자체가 근무지가 아님을 표시한다. 공시 평균급여를 신입 초봉 또는 구직자의 실제 급여로 간주하지 않는다. 추천 점수는 기존 공고 명시 연봉만 사용한다.
- 공개 JSON compensation 객체 및 별도 compensation.sqlite 읽기 전용 다운로드. 수집 실패 시 해당 출처의 기존 레코드 보존. 공개 자료 수집 시간과 보수 기준연도를 구분.
- 자동 테스트에는 합성 데이터가 사용되며 공개 데이터에 포함되지 않는다. 기존 모집 공고·개인 스크랩·API 연동 미완료 상태를 유지한다.
- 무료 표준 GitHub Actions 러너 사용. 유료 DB나 API 추가 없음.
