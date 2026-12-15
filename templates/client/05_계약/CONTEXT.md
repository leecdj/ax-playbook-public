# 05_계약 - 기대를 글로 적고 서명한다

상태: 설계만

한 가지 일: 고른 견적과 범위로 계약서 첫 안을 내고 서명까지 간다.

## Inputs
- Working (this run): `../보고/` 의 고른 `견적서_*`
- Working (this run): `../04_진단제안견적/output/일목록.md`
- Working (this run): `../결정/기록.md`
- Reference (every run): `../../../skills/consulting-methods/SKILL.md`(계약에 넣는 것)
- Reference (every run): `../../../rules/고객자료.md`

Do NOT load: 다른 고객 폴더, 서명본 · 계좌 원문.

## Process
1. 계약서 칸 첫 안. 금액 · 조항은 사람이 넣는다.
2. 대신하는 범위는 `일목록.md` 의 「대신하기」 칸에서 가져온다.
3. 서명본은 저장소 밖 고객 폴더에만 두고, git 에는 자리와 날짜만 적는다.

## Outputs
- `계약서_v0.x_<YYYY-MM-DD>.html`(서명 없는 초안) -> `../보고/`
- `계약요약.md`(범위 · 기간 · 단계 · 담당 · 서명일, 금액은 「저장소 밖」) -> `output/`

## Check
사람: 서명 전 조항을 담당의 결정판에 올린다. 서명 뒤 `check.md` 첫 줄 `pass: 서명 <YYYY-MM-DD>`.

## 이 고객만
