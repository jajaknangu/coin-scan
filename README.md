# coin-scan
업비트 원화 코인을 4시간마다 훑어 웹 화면으로 올립니다. 공개 시세만 사용하며 주문 기능과 API 키가 없습니다.
결과는 살펴볼 후보이며 매수 추천이 아닙니다.
- 실행: Actions 탭 → coin-scan → Run workflow
- 예약: 한국시간 01:10, 05:10, 09:10, 13:10, 17:10, 21:10 (늦어질 수 있음)
- 화면과 기록은 비밀번호로 잠급니다(Settings → Secrets and variables → Actions → SCAN_PASSWORD, 12자 이상).
- 기록: paper/candidates.enc (잠김). 화면 아래 '후보 기록 내려받기'로 받습니다.
