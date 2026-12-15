# Key decisions

These come from my working records (decision logs, design notes and the playbook) from October and November 2026. Some were made in a written design review with the people I worked with at the time. The rules that resulted are in this repo, linked from each row.

| # | Decision | Why | Where it lives now |
|---|---|---|---|
| 1 | One contract per stage folder, with fixed parts: Inputs, `Do NOT load`, Process, Outputs, Check. Each client copies the blank template and keeps only the stages it has reached. No shared root folder of stages | A per-client contract keeps that client's state on disk next to it: which stage it reached, and whether the check passed. A shared stage folder would need a second place for each client's state. In a trial with two AI sessions that had no memory and a made-up client, "continue" took 3 file reads instead of 6, and one stage needed about 4,000 to 6,000 tokens of reading. Writing the inputs and outputs down exposed 6 places where one stage did not feed the next | [`templates/client/`](../templates/client) |
| 2 | Each fact about stage progress has one source: the folder means the workspace is ready, the `BACKLOG.md` header says the current stage, and the stage's `check.md` says who approved which output. A folder existing, or "done" in the backlog, does not move a client to the next stage | A folder or a backlog note can run ahead of what a person actually approved. If an output changes after it was approved, it has to be checked again | [`rules/사람확인.md`](../rules/사람확인.md), [`rules/기록.md`](../rules/기록.md) |
| 3 | AI and client data, first version (Nov 13): a five-row permission table, and anything not marked "allowed" is not done. Revised (Nov 14, adopted Nov 16): tell the client how AI is used before the first meeting, and only leave out what they block. Outside transcription stays off unless asked separately. Sensitive raw data stays off regardless | My call on Nov 14: at the start of a project, using AI should be the default, and asking for an "allowed" mark on every file was a bar that did not fit the work. The rows stay separate, so allowing an outside AI to read a file never implies allowing outside transcription, and existing client restrictions were not loosened by this | [`rules/고객자료.md`](../rules/고객자료.md), [`templates/client/CONTEXT.md`](../templates/client/CONTEXT.md) |
| 4 | Write things down by a three-way test: facts that will be wrong in a month are rewritten in the backlog header; events are appended to the changelog and never edited; anything that changes how the next job is done goes to `LESSONS.md` | So that no session has to decide case by case what goes where in a client folder. One fact lives in one place; everything else points to it | [`rules/기록.md`](../rules/기록.md) |
| 5 | Meeting minutes have one home per client, `회의/<date>_<topic>/`. Decisions and to-dos from a meeting go to the decision log and backlog as one line each that points back. Transcripts stay out of git | Meetings happen in four stages (00, 03, 04, 06). One shelf per client answers "what did we decide last meeting?" in one place, and the content lives only in the minutes | [`skills/ax-meeting/`](../skills/ax-meeting), [`templates/client/03_미팅과회의록/CONTEXT.md`](../templates/client/03_미팅과회의록/CONTEXT.md) |
| 6 | Do not quote a price before the scope is set, not even a rough one | The first contract price was revised six times in six days. Estimates by number of days were far from the hours the work really took | [`skills/consulting-methods/`](../skills/consulting-methods), [`playbook/틀렸던-것.md`](../playbook/틀렸던-것.md) |
| 7 | Separate the listening meeting from the selling meeting. A sales framework is used only as a speaking order in the selling meeting, never to restructure the discovery deck | The discovery deck's order was changed four times in one day because listening and selling were mixed in one deck | [`skills/consulting-methods/`](../skills/consulting-methods) |
| 8 | Ask for permission to record and to let AI read the transcript before any call, and say so first if a transcript arrives before permission was given | A transcript made with an outside service was handed over and used for minutes before the client had been asked. The plan was to tell the client about it at the start of the next call | [`skills/ax-meeting/`](../skills/ax-meeting), [`playbook/틀렸던-것.md`](../playbook/틀렸던-것.md) |

## Decisions that became code

- **Client words stay out of shared files.** [`check_client_terms.py`](../skills/ax-harvest/scripts/check_client_terms.py) checks new lines against a client word list that lives outside the repo. The list is kept outside because the words themselves are client data.
- **Minutes must quote the source.** `meeting.py check` fails minutes whose quotes are not found in the transcript, or whose transcript was put into git.
- **Look at the working folder, not only commits.** The harvest scanner once reported "nothing new" because decision lines are written before they are committed. It was caught by a trial run in the real folder, fixed in [`harvest_scan.py`](../skills/ax-harvest/scripts/harvest_scan.py), and covered by a test.

---

## 한국어 요약

이 저장소의 구조를 만든 결정 여덟 가지입니다. 2026년 10 ~ 11월 작업 기록(결정 기록, 설계 글, 플레이북)에서 골랐습니다.

1. 단계마다 계약 파일 하나(넣는 것 · 읽지 않을 것 · 차례 · 낼 것 · 확인). 고객은 빈틀을 복사해 들어간 단계만 둡니다.
2. 단계 진행은 값마다 정본 하나: 폴더는 작업 자리 준비, `BACKLOG.md` 머리는 지금 단계, `check.md` 는 누가 어떤 결과를 확인했는지입니다.
3. AI 와 고객 자료: 「됨이 아니면 하지 않음」에서 「첫 미팅 전에 안내하고 고객이 막은 것만 뺌」으로 바꿨습니다. 바깥 받아쓰기는 따로 묻고, 민감 원자료는 늘 금지입니다.
4. 기록은 세 갈래 시험으로 적는 곳을 정합니다(고쳐 쓰기 · 이어 쓰기 · 교훈).
5. 회의록은 고객마다 `회의/<날짜>_<주제>/` 한 곳에 둡니다.
6. 범위가 정해지기 전에는 금액을 말하지 않습니다(첫 계약 금액을 엿새 동안 여섯 번 고친 일에서).
7. 듣는 미팅과 파는 미팅을 나눕니다.
8. 녹음과 받아쓰기를 AI 가 읽는 허락은 통화 전에 받습니다.
