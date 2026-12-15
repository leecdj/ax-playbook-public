# 01_업계학습 - 이 업계가 어떻게 돌아가는지 그림으로 배운다

상태: 씀(첫 고객 1회)

한 가지 일: 처음 보는 업계를 우리가 머리에 그릴 수 있게 학습 페이지와 업계 낱말을 만든다.

## Inputs
- Working (this run): `../00_접수/output/접수.md`
- Working (this run): `../CONTEXT.md`
- Reference (every run): `../../../skills/learning-material/SKILL.md`
- Reference (every run): `../../../rules/고객자료.md`
- Reference (every run): `../../../rules/모름.md`
- Reference (every run): `references/물음.md`

Do NOT load: 다른 고객 폴더, 기록 카드에서 막힌 고객 파일 내용, 02 이후 단계의 계약.

## Process
1. 넣는 것이 없거나 비면 무엇이 빠졌는지 말하고 멈춘다.
2. 기록 카드의 AI 와 자료 표를 본다. C 가 막혔으면 고객 파일 내용을 직접 읽지 않는다. B 까지면 스크립트가 낸 개수 · 비율만, A 뿐이면 파일 목록만 쓰고, 나머지는 공개 자료와 접수 글로 만든다.
3. 공개 자료로 업계를 조사한다. 고객 이름 · 값은 검색어에 넣지 않는다. 출처를 남긴다.
4. 일의 단위와 주인공 건 하나를 고른다(자료가 없으면 공개 사례).
5. `learning-material` 의 모양대로 학습 페이지를 만든다.
6. 고객 말 검사를 돌린다(`../../../skills/ax-harvest/scripts/check_client_terms.py`, 금지어 파일은 저장소 밖).

## Outputs
- `학습자료.html` -> `output/`
- `낱말.md`(업계 말, 02 · 03 · 04 가 읽음) -> `output/`
- `모르는것.md`(02 가 질문으로 바꿈) -> `output/`

## Check
작은 모델: 페이지만 주고 `references/물음.md` 의 다섯 물음에 답하게 한다. 하나라도 못 답하면 `check.md` 첫 줄 `fail: <못 답한 물음>`, 다 답하면 `pass`. 바깥 AI 가 막힌 고객이면 사람이 같은 다섯 물음으로 본다.

## 이 고객만
