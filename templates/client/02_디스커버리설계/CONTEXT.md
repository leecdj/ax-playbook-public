# 02_디스커버리설계 - 미팅에서 들을 것을 미리 그린다

상태: 씀(첫 고객 1회)

한 가지 일: 디스커버리 미팅의 질문 나무 · 정보맵 미팅 전 판 · 디스커버리 덱을 만든다.

## Inputs
- Working (this run): `../01_업계학습/output/낱말.md`
- Working (this run): `../01_업계학습/output/모르는것.md`
- Working (this run): `../00_접수/output/접수.md`
- Reference (every run): `../../../skills/ax-discovery/SKILL.md`
- Reference (every run): `../../../skills/ax-discovery/templates/질문트리.md`
- Reference (every run): `../../../skills/ax-discovery/templates/정보맵-영역.md`
- Reference (every run): `../../../skills/consulting-slides/SKILL.md`
- Reference (every run): `../../../rules/고객글.md`
- Reference (every run): `../../../skills/consulting-methods/SKILL.md`(자리마다 쓰는 틀)

Do NOT load: 다른 고객 폴더, `01_업계학습/output/학습자료.html` 통째로(낱말만), 기록 카드에서 막힌 고객 원본, 03 이후 단계의 계약.

## Process
1. 넣는 것이 없거나 비면 무엇이 빠졌는지 말하고 멈춘다.
2. 기록 카드의 AI 와 자료 표를 본다. 막힌 줄이 있으면 그 자료 없이 공개 자료와 접수 글로 만든다.
3. 우리가 그린 업무 흐름 한 장(고객이 고쳐 줄 것). 처음 보는 업종을 자료 없이 그리면 「보입니다」로 적는다.
4. 하이레벨 8~10문, 문항마다 좁히기 2~3단계. `모르는것.md` 의 줄은 빠짐없이 질문이나 「이번엔 안 물음」으로 옮긴다. 꼭 받을 답 셋(금지선 · AI 와 자료 · 다음 날짜)은 덱 앞쪽에 둔다.
5. 사례 장은 출처 있는 숫자만. 화면 시안은 순위를 받은 뒤에 연다.
6. 정보맵 미팅 전 판: 영역마다 아는 것(출처) · 모르는 것.
7. 덱은 `consulting-slides` 로 제목부터 쓴다.

## Outputs
- `질문트리.md` -> `output/`
- `정보맵.json`(미팅 전 판) -> `output/`
- `디스커버리덱_v0.1_<YYYY-MM-DD>.html` -> `../보고/`

## Check
사람: 덱 흐름 · 꼭 받을 답 셋 · 보일 사례를 담당의 결정판에 올린다. 답을 받은 관리자가 `check.md` 첫 줄과 `../결정/기록.md` 를 쓴다.

## 이 고객만
