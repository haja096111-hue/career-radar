# V1.5 공공기관 채용 수집

## 공식 자료
- API: https://www.data.go.kr/data/15125273/openapi.do (무료, 개발단계 자동승인, 운영단계 심의승인, 개발계정 신청 가능 트래픽 1000)
- CSV: https://www.data.go.kr/data/15050508/fileData.do (무료, 이용허락범위 제한 없음, 최근 한 달치)
- 공식 CSV 다운로드: https://job.alio.go.kr/recruit.do
- 지방공기업/지방출자출연기관: https://job.cleaneye.go.kr/user/ypRecruitment.do
- 클린아이 API 목록: https://www.cleaneye.go.kr/user/openDataSet.do (채용정보 조회 서비스 REST, 별도 명세/인증 확인 필요)

## API 활성화
1. 공공데이터포털에서 해당 서비스 활용신청 및 승인.
2. 일반 인증키(Decoding)를 GitHub 저장소 Settings > Secrets and variables > Actions > New repository secret에서 ALIO_API_KEY로 등록한다.
3. Actions의 Career Radar tested collection and Pages > Run workflow 실행.
4. 수집·운영 상태에서 API 성공과 실제 건수를 확인한다. 인증키는 코드/채팅/공개 파일에 넣지 않는다.
5. 운영 활용 조건을 충족하고 필요하면 운영계정 심의 승인을 받는다.
## 운영
- 매일 한국시간 08:07 예약, GitHub Actions 표준 러너. 예약 실행 지연 가능.
- API 최대 25페이지(100건 단위), HTTP 요청 시간 제한. CSV 공식 버튼 다운로드 실패 시 기존 자료 유지.
- 공공기관 API 상세 필드 매핑은 공식 서비스 및 공개 활용 사례의 규격에 기반. 실제 키로 응답을 검증해야 완료.
- 공개 CSV와 API는 별도 원천 ID. 교차 출처 중복 제거는 V1.8에서 추가.
- API/CSV 실패·미설정 시 수집 결과 및 마지막 성공 기록을 유지한다.
- 공고 등록일을 접수 시작일로 추정하지 않으며, 학력·인원·자격 등은 원문에 있는 경우만 표시.
- 지방공기업 자동 수집은 API 승인 및 명세 확보 후 추가. 현재는 링크 제공.
