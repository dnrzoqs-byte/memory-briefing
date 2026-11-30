# 분석 갱신 절차 (클로드 예약 작업용)

이 저장소는 개인 반도체 브리핑 사이트(<https://dnrzoqs-byte.github.io/memory-briefing/>)입니다.
시세·뉴스 제목·오늘 판단(규칙 엔진)은 자동으로 갱신됩니다. 이 절차는 **클로드가 쓰는 분석 글**(`data/research.json`)을
최신 사실로 다시 쓰는 일입니다. 월~토 아침, 월~금 오후에 예약 작업으로 돌고, 사람이 직접 돌려도 같은 절차를 따릅니다.

읽는 사람: 보유 6종목(삼성전자우·삼성전자·대덕전자·원익IPS·AMD·셀레스티카)을 가진 한국 개인 투자자입니다.
매수 일색의 글을 믿지 않습니다. 나쁜 경우와 틀릴 가능성을 같이 보여 주는 객관적인 판단을 원하고, 작은 오류에 민감합니다.

## 지킬 것

1. 고치는 파일은 `data/research.json` 하나입니다. `index.html`은 마무리 도구가 다시 만듭니다. 코드(`assets/`, `scripts/`, `.github/`)는 건드리지 않습니다.
2. 사실은 이번 실행에서 직접 확인한 출처가 있을 때만 씁니다. 출처는 `sources`에 `{"n": "매체: 제목(날짜)", "u": "주소"}`로 넣고 문장의 `src`에 키를 적습니다. 검색 요약에만 있고 원문에서 확인하지 못한 숫자는 쓰지 않습니다.
3. 판단은 판단이라고 읽히게 씁니다("제 판단으로는", "봅니다"). 기관 전망은 누가 언제 냈는지 적습니다.
4. 한국어 문장 규칙: 긴 줄표(—), 짧은 줄표(–), 말줄임표(…)를 쓰지 않습니다. 범위는 `~`를 씁니다. 담백한 평서문으로 쓰고, 과장·상투어·자기 강조는 뺍니다.
5. 몇 시간 안에 낡는 숫자(오늘 주가, 고점 대비 %)는 글에 박지 말고 실시간 토큰을 씁니다: `{{sox_dd}}`(반도체지수 고점 대비 낙폭), `{{disc}}`(우선주 할인율), `{{yld:SYM|배당}}`, `{{per:SYM|EPS}}`, `{{px:SYM}}`(지금 가격), `{{dd:SYM}}`(52주 고점 대비 낙폭). 보유 종목과 추천 종목 기호만 됩니다.
6. 추천의 추천일 가격(`p0`, `d0`)은 절대 바꾸지 않습니다. 새 추천은 새 항목(`p0`=오늘 가격, `d0`=오늘)으로 넣고, 빼는 추천은 `picks.closed`로 옮겨 `exit`(가격)·`exit_d`(날짜)·`why`를 남깁니다. 틀린 추천도 지우지 않습니다.
7. 판단(종목 `claude.stance`·`tone`, 시나리오 확률, 추천 넣고 빼기)은 이유가 있을 때만 바꾸고, 바꾸면 `brief.changed`에 `from`·`to`·`why`를 적습니다. 하루 움직임만으로 바꾸지 않습니다.
8. 시나리오 확률 합은 100입니다. `tone`은 `add`(늘릴 만함)·`hold`(유지)·`trim`(줄일 만함) 중 하나입니다.
9. 씨킹알파: 원문은 유료이고 자동 접근이 막혀 있습니다. 우회 프록시로 긁지 않습니다. 대신 (a) 트레이딩뷰에 다시 실린 씨킹알파 뉴스(`tradingview.com/news/seekingalpha:...`)의 퀀트 등급, (b) 검색에 보이는 글 제목과 날짜, (c) 알파 픽스 새 종목을 다룬 공개 보도로 판단하고, 날짜와 출처를 붙입니다.

## 순서

1. 최신 main 위에서 시작합니다: `git fetch origin main && git reset --hard origin/main` (지금 브랜치 이름은 그대로 둡니다).
   시간은 40분 안, 웹 검색은 25번 안쪽으로 끝냅니다.
2. 정리 화면을 읽습니다: `python scripts/research_tool.py context`
   지난 갱신 시각, 시세와 지난 갱신 뒤 변화, 오늘 판단(엔진), 종목별 클로드 판단과 시나리오 안 위치, 추천 현황, 결과가 필요한 일정, 자동 수집 뉴스 제목이 나옵니다.
3. 지난 갱신 뒤 무슨 일이 있었는지 확인합니다(웹 검색과 원문 읽기).
   - 시장: 코스피·삼성전자·SK하이닉스, 미국 반도체(SOX·엔비디아·AMD·마이크론·셀레스티카), 금리(연준·한국은행·미국 10년물), 환율.
   - 메모리: D램·낸드 현물과 고정가(DRAMeXchange·TrendForce), HBM.
   - 보유 6종목과 추천·관심·피할 종목의 공시와 뉴스, 증권사 목표가 변화(이름과 날짜).
   - 일정: 지난 일정의 결과, 새로 잡힌 일정(실적 발표일, 금리 결정, 지수 변경 등).
   - 씨킹알파: 퀀트 등급 기사, 보유·추천 종목 글 제목, 알파 픽스(매달 첫 거래일과 15일 무렵) 공개 보도.
4. `data/research.json`을 고칩니다(아래 필드 안내). 파이썬으로 읽고 고치고 쓰면 깨질 위험이 적습니다.
5. 마무리: `python scripts/research_tool.py finalize`
   갱신 시각과 버전을 적고, 지난 브리핑을 `log`로 옮기고, 검사하고, `index.html`에 반영합니다. 오류가 나오면 고치고 다시 돌립니다.
6. 올립니다: `git add data/research.json index.html && git commit -m "chore(research): 클로드 분석 갱신 $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M') KST"`
   그다음 `git push origin HEAD:main`. 거절되면 `git fetch origin main && git rebase origin/main`(index.html 충돌이면 `git checkout --theirs index.html` 뒤 finalize 다시) 후 다시 올립니다.
   main에 직접 올릴 권한이 없으면 지금 브랜치를 올립니다(`git push -u origin HEAD`). 지금 브랜치가 `claude/`로 시작하지 않으면 `git push origin HEAD:refs/heads/claude/research-$(date +%Y%m%d%H%M)`로 올립니다.
   `claude/`로 시작하는 브랜치에 올라온 research.json은 저장소의 `research_promote` 작업이 검사한 뒤 main에 반영하고 브랜치를 지웁니다. 어느 쪽으로 올렸는지 마지막 메시지에 적습니다.
7. 마지막 메시지에 바뀐 점을 3~5줄로 적습니다.

## 필드 안내 (`data/research.json`)

- `brief` (매번 새로 씀, 화면 맨 위 '클로드 브리핑')
  - `head` 한 줄 결론(90자 이내), `body` 2~4문장(420자 이내), `kakao` 카톡용 한 줄(70자 이내)
  - `happened` 지난 갱신 뒤 일어난 일 2~6개, 각 `{"t": 170자 이내, "src": [...]}`
  - `changed` 이번에 바뀐 판단 `{"sym" 또는 "name", "from", "to", "why"}`. 없으면 빈 목록
  - `watch` 다음에 볼 것 4개 이내(110자 이내)
  - `at`, `px`는 마무리 도구가 채웁니다
- `outlook`: `headline`(큰 그림), `today`, `policy`(한은·연준 방향 `up`/`down`/`hold`, 위험 신호판에 씀), `cycles`(`at` 위치 0~4, `now` 이름, `t`, `src`), `insights` 다섯 가지(1~3년 시야, `body` 사실, `means` 내 종목에 뜻), `scenarios`(12개월, 확률·조건·결과·대응), `scen_note`, `wrong_if`, `experts`(낙관·신중 같은 수, 날짜와 출처, 60일 넘은 의견은 새 의견으로 바꿈)
- `holdings.<종목>.claude`: `stance`, `tone`, `conv`, `horizon`, `line`, `key`, `scen`(lo·hi·prob), `review`(재검토 가격: 나쁜 경우 아래쪽 끝, 이 아래에서는 사지 않음), `review_t`, `wrong_if`, `experts`, `track`
- `picks`: `items`(살 구간 `entry`, `review`, `p0`·`d0` 불변), `watch`, `avoid`, `closed`, `checked`(오늘 날짜)
- `sa`: `d`(퀀트 기준일), `list`(종목·등급·점수·날짜·`take` 클로드의 한 줄), `alpha`(`rule`, `perf`, `recent`), `take`, `note`, `src`
- `calendar`: `d`(YYYY-MM-DD, 한국 날짜), `at`("HH:MM" 한국 시각, 알 때만), `title`, `note`, `tag`(`금리`·`실적`·`AI 투자`·`메모리`면 그 전 36시간 매수를 멈추는 관문), `for`(관련 보유 종목), `firm`(확정이면 true), 지난 일정은 `result`와 `src`
- `events`: 최근 사건 최신순 12개 이내 `{"d": "M/D", "k": "fact|forecast|report", "title", "body", "src"}`
- `macro.fed`·`macro.bok`: 지금 금리, 시장 예상, 다음 결정일
- `stance.kakao`는 `brief.kakao`와, `stance.headline`은 `outlook.headline`과 같게 둡니다

## 판단의 기준

- 오늘 판단(엔진)은 규칙 계산입니다. 클로드 글은 그 위의 큰 그림과 2~3년 시야이고, 엔진과 다른 말을 할 때는 이유를 씁니다.
- 반등이나 급락 하루로 판단을 뒤집지 않습니다. 이익 전망, 금리 경로, 메모리 가격, 빅테크 투자 계획처럼 2~3년을 바꾸는 사실이 나왔을 때 바꿉니다.
- 나쁜 경우(bear)를 늘 열어 두고, 재검토 가격은 쉽게 내리지 않습니다. 재검토 가격 아래로 내려가면 '다시 보기'로 다룹니다.
- 확인할 수 없는 것은 확인하지 못했다고 씁니다.
