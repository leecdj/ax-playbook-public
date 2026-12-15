# 03_미팅과회의록 - 듣고 적고, 모르는 것을 남긴다

상태: 씀(첫 고객 1회)

한 가지 일: 디스커버리 미팅을 돕고, 당일에 회의 기록 · 정보맵 미팅 뒤 판 · 아픈 곳을 쓴다.

## Inputs
- Working (this run): `../02_디스커버리설계/output/질문트리.md`
- Working (this run): `../02_디스커버리설계/output/정보맵.json`
- Working (this run): `../보고/` 의 최신 `디스커버리덱_*`
- Working (this run): 받아쓰기(기록 카드 E 줄이 막히지 않았을 때만 AI 가 읽음, 원문은 git 밖)
- Reference (every run): `../../../skills/ax-discovery/SKILL.md`
- Reference (every run): `../../../skills/ax-meeting/SKILL.md`
- Reference (every run): `../../../rules/기록.md`
- Reference (every run): `../../../rules/고객자료.md`
- Reference (every run): `../../../rules/모름.md`

Do NOT load: 다른 고객 폴더, 받아쓰기 원문을 git 으로, 04 이후 단계의 계약.

## Process
1. 미팅 중: 답마다 다음 질문 하나(`ax-discovery`).
2. 당일: 받아쓰기를 다시 훑고 정보맵 미팅 뒤 판을 쓴다.
3. 회의 기록: `ax-meeting` 순서로 `../회의/<YYYY-MM-DD>_<주제>/` 를 만들고 회의록(결론 · 정한 것 · 할 일 · 열린 질문 · 근거 인용)을 쓴다. 사람은 역할로, 돈 · 개인정보는 있음/없음만 적는다. 꼭 받을 답 셋(금지선 · AI 와 자료 · 다음 날짜)은 정한 것 또는 열린 질문에 「모름」이라도 한 줄씩 적는다.
4. 회의 기록 검사(`meeting.py check`)가 통과하면 잇기(`meeting.py link`): 정한 것은 `../결정/기록.md`, 할 일은 `../BACKLOG.md` 에 한 줄씩 붙는다. 정할 것은 회의록 열린 질문과 `BACKLOG.md` `> 결정:` 줄에 둔다.
5. 아픈 곳 표(무엇 · 자주 · 아픔 · AI 예/일부/아니오 · 근거 발언).
6. 정할 것은 관리자에게 올린다(담당의 결정판).
7. 거두기(`ax-harvest`)의 때다.

## Outputs
- 회의 기록(회의록 · check) -> `../회의/<YYYY-MM-DD>_<주제>/`
- `정보맵.json`(미팅 뒤 판) -> `output/`
- `아픈곳.md` -> `output/`
- 할 일 · 정한 것 한 줄씩 -> `../BACKLOG.md` · `../결정/기록.md`

## Check
사람: 관리자가 꼭 받을 답 셋과 정보맵 영역 상태를 보고 이 폴더 `check.md` 를 쓴다. 회의 기록 검사(인용이 원문에 있음 · 출처 시각 · 금지어 · 원문이 git 밖)는 과정 4에서 돌린다.

## 이 고객만
