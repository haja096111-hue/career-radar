# V2.0 성장성·복지 근거 데이터 (검증 전 개발판)
- ALIO 및 지방출자출연기관의 V1.9 공식 보수 데이터에서 공시 직원수와 급여성 복리후생비를 가져온다. ALIO 1인당, 지방기관 기관 전체 금액은 별도 지표. 상시종업원과 전체 임직원은 다르며 복지제도/만족도를 뜻하지 않는다. 원본: https://alio.go.kr/statistics/employeeAvg.do / https://www.data.go.kr/data/15169932/fileData.do
- 서울시설공단 결산 CSV: https://www.data.go.kr/data/15143306/fileData.do (무료, 이용허락범위 제한 없음, 금액 백만원). 수익·비용·순이익·자산·부채·자본, 민간 매출로 변환 금지. 실제 파일 형식 검증 필요.
- OpenDART 단일회사 주요계정 https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS003&apiId=2019016 및 직원 현황 https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS002&apiId=2019011 : 기존 DART_API_KEY 및 DART_REDISTRIBUTION_ALLOWED=true 설정 필요. 유일한 상장법인 이름 일치, 회당 5개 법인, 연결/별도 분리, KRW 및 연말 실적만. 근속은 명시된 년 단위만 파싱; 사업부문·성별을 합산하지 않는다.
- ALIO 임직원현황 https://alio.go.kr/statistics/employeeStatues.do / 재무정보 https://alio.go.kr/statistics/financialInfo.do / 복리후생비 https://alio.go.kr/mobile/statistics/welfarePay.do 는 확대 후보. 원본 다운로드 규격 및 이용조건 확인 전 미연동. 복지제도 정성 평가는 미구현.
- 전년 대비 변화율 = (당해/직전년 - 1)*100, 영업이익률 = 영업이익/매출액*100, 부채비율 = 부채/자본*100. 양수 분모, 동일 출처·기관·범위·실적만. 누락은 미확인. 공공기관 재무비율만으로 안정성/성장성 순위를 만들지 않는다.
- 출처별 실패 및 보존 상태, 원본 URL·기준연도·범위·관측시각·계산 입력 ID 저장. SQLite 별도 제공. 기존 채용/보상/개인 데이터와 추천 점수는 변경하지 않는다.
- 월 0원 정책, 공개 표준 Actions 러너. V2.0은 실제 파일/브라우저/운영 검증 전에는 완료 표시 금지.

## 실제 ALIO 엑셀 연동
- 임직원 현원(일반정규직·무기계약직), 고유사업 수입·지출 및 정부순지원수입, 일반정규직 예산상 복리후생 지급 항목과 사내복지기금 잔액, 육아휴직·출산휴가·단축근무·유연근무·가족돌봄 제도 이용 인원. 동일 출처/범위 비교; 남녀 유연근무 별도. 최신 연도 기준 미구분. 고유사업 수입은 매출/영업이익 아님. 복지 지출은 개인 수혜액이나 제도 이용 가능 여부가 아님.
- 기타 복리후생제도 원본 다운로드 성공, 단위 명·천원 혼재로 숫자 정규화 보류. 민간기업 재무·근속 API 미검증. ALIO 재무상태표 및 손익계산서의 별도 연동은 후속 과제.
