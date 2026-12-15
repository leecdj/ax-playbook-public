# 04_진단제안견적 - 사실로 재고, 방향 · 범위 · 금액을 낸다

상태: 씀(첫 고객 1회)

한 가지 일: 가설을 세우고 자료로 깨 보고, 진단서와 견적서 첫 안을 내고, 발표 미팅 뒤 범위 · 금액을 사람에게 확인받는다.

## Inputs
- Working (this run): `../03_미팅과회의록/output/아픈곳.md`
- Working (this run): 디스커버리 회의록 `../회의/<YYYY-MM-DD>_<주제>/회의록.md` · `../BACKLOG.md`
- Working (this run): `../03_미팅과회의록/output/정보맵.json`
- Working (this run): `../01_업계학습/output/낱말.md`
- Working (this run): `../결정/기록.md`
- Working (this run): 고객이 가려 보낸 자료(기록 카드 AI 와 자료 표 안에서)
- Reference (every run): `../../../skills/ax-data-pipeline/SKILL.md`
- Reference (every run): `../../../skills/consulting-slides/SKILL.md`
- Reference (every run): `../../../skills/consulting-methods/SKILL.md`
- Reference (every run): `../../../rules/고객글.md`
- Reference (every run): `../../../rules/원본보호.md`

Do NOT load: 다른 고객 폴더, 기록 카드에서 막힌 고객 원본, 05 이후 계약.

## Process
1. 넣는 것이 없으면 무엇이 빠졌는지 말하고 멈춘다.
2. 가설을 세우고 깰 자료부터 본다.
3. 자료를 표본으로 원본과 맞춘다(`ax-data-pipeline`).
4. 일을 세 칸으로 가른다: 없음 · 보여 주기 · 대신하기.
5. 진단서: 결론 제목, 첫 안 + 질문.
6. 견적 칸 첫 안. 금액 칸은 비운다.
7. 발표 미팅 뒤 회의 기록 `../회의/<YYYY-MM-DD>_<주제>/`(`ax-meeting`).

## Outputs
- `가설.md` · `일목록.md` -> `output/`
- 발표 미팅 회의 기록 -> `../회의/<YYYY-MM-DD>_<주제>/`
- `진단서_v0.x_<YYYY-MM-DD>.html` · `견적서_v0.x_<YYYY-MM-DD>.html` -> `../보고/`

## Check
사람: 범위 · 금액 · 하지 않을 일을 담당의 결정판에 올린다. 금액은 사람이 넣는다. 답을 받은 관리자가 `check.md` 첫 줄과 `../결정/기록.md` 를 쓴다.

## 이 고객만
