# AX Playbook

**How I run AI transformation (AX) consulting for small Korean companies with Claude Code: a nine-stage client process, the rules every stage follows, and 11 skills that do the repeat work.** More about this work: [jueun-lee-portfolio.vercel.app/work/agents.html](https://jueun-lee-portfolio.vercel.app/work/agents.html).

I wrote it between October and November 2026 while taking on my first clients. Stages 00 to 04 were used with one real client. Stage 05 is designed but has not been used yet. Stages 06 to 08 are placeholders. Every file in this copy is my own work.

> This is a public copy of a private working repository. It has no client records. Client names, people, amounts and file names were never meant to live here, and the examples use made-up companies ("가짜정밀", "가짜 고객회의"). The files themselves are in Korean, the language I work in.

---

## Structure

Each client gets a copy of `templates/client/`. Each stage folder holds three things: a contract (`CONTEXT.md`: what to read, what not to load, the steps, what to produce, and how it is checked), a check file (`check.md`) whose first line is the stage's verdict (`pass: …` or `fail: …`, written by the person or check that signed off), and an `output/` folder the next stage reads. Skills plug into the stages that call them.

```mermaid
flowchart LR
  subgraph Stages["Client stages: templates/client/"]
    S00["00 Intake<br/>접수"] --> S01["01 Learn the industry<br/>업계학습"]
    S01 --> S02["02 Design discovery<br/>디스커버리설계"]
    S02 --> S03["03 Meeting and minutes<br/>미팅과회의록"]
    S03 --> S04["04 Diagnosis, proposal, quote<br/>진단제안견적"]
    S04 --> S05["05 Contract<br/>계약"]
    S05 --> S06["06 Build<br/>개발"]
    S06 --> S07["07 Deploy<br/>배포"]
    S07 --> S08["08 Maintain and close<br/>유지보수"]
  end

  LM[learning-material] --> S01
  DISC[ax-discovery] --> S02
  DISC --> S03
  SL[consulting-slides] --> S02
  SL --> S04
  CM[consulting-methods] --> S02
  CM --> S04
  CM --> S05
  MEET[ax-meeting] --> S00
  MEET --> S03
  MEET --> S04
  MEET --> S06
  DP[ax-data-pipeline] --> S04
  HV[ax-harvest] --> S03
  HV --> S08

  subgraph Any["Any stage"]
    DB[decision-brief<br/>human checks]
    LANE[lane<br/>request routing]
    CD[copydesk<br/>wording review]
    INT[ax-interview<br/>stakeholder interviews]
  end

  RULES[("rules/<br/>client data, unknowns,<br/>client-facing writing,<br/>human checks, records")] -.-> Stages
  HV -.-> PB[("playbook/<br/>lessons and mistakes")]
```

| Folder | What is in it |
|---|---|
| [`templates/client/`](templates/client) | The client template: a record card (`CONTEXT.md`), nine stage folders (contract, `check.md`, `output/`), a decision log, a backlog with a fixed header, and folders for meetings and reports |
| [`rules/`](rules) | Seven rules every stage follows: client data, protecting originals, "unknown" over guesses, client-facing writing, human checks, manager and worker sessions, where to write things down |
| [`skills/`](skills) | 11 Claude Code skills ([list](skills/README.md)) |
| [`playbook/`](playbook) | Methods tried once or twice, and a ledger of mistakes with the place each lesson now lives |
| [`docs/decisions.md`](docs/decisions.md) | The decisions behind this structure |
| [`CLAUDE.md`](CLAUDE.md) | The entry file Claude Code reads first |

## Use it with Claude Code

```bash
git clone https://github.com/leecdj/ax-playbook-public.git
cd ax-playbook-public

# Make the skills available to Claude Code (personal skills folder)
mkdir -p ~/.claude/skills
for s in skills/*/; do ln -s "$PWD/$s" ~/.claude/skills/; done

# Start a client: copy the template, fill the five blanks in CONTEXT.md
mkdir -p clients
cp -R templates/client clients/sample-co
```

Then open Claude Code in the repo and give one line per stage, for example: `Follow clients/sample-co/00_접수/CONTEXT.md`. The contract tells the session what to read, what to leave alone, what to produce and who checks it. When a stage needs a person to decide, the session stops and puts the choice on a decision board (`decision-brief`).

Some skills run scripts: Python 3 (standard library only) for `ax-meeting`, `ax-harvest`, `learning-material`, `copydesk` and the decision board, and Node.js for `ax-interview`, `ax-discovery` and `decision-brief`. Run the tests with:

```bash
for d in skills/*/tests; do python3 -m unittest discover -s "$d"; done
node skills/ax-interview/scripts/selftest.js
node skills/decision-brief/scripts/selftest.js
```

---

## How I built this with Claude Code

Everything below is in this repo.

**A contract per stage, not one long prompt.** Each stage file has the same five parts: Inputs (split into "this run" and "every run"), `Do NOT load`, Process, Outputs and Check. A fresh session can do one stage without knowing the rest of the project, and it cannot wander into another client's folder or a later stage. See [`templates/client/03_미팅과회의록/CONTEXT.md`](templates/client/03_미팅과회의록/CONTEXT.md).

**Every stage ends with a named check.** The Check line says who signs off: a script, a small model, or a person. A small model checks the industry primer in stage 01 by answering [five questions](templates/client/01_업계학습/references/물음.md) from the page alone. People decide scope and money in stages 02, 04 and 05. Those answers are written to the stage's `check.md` and the client's decision log in a fixed format ([`rules/사람확인.md`](rules/사람확인.md)), so the next session reads the outcome instead of guessing it.

**Rules live in one place and are referenced, not copied.** Stage contracts point to [`rules/`](rules) by path. The client-data rule splits AI use into five separate permissions (file names, local counts, an outside AI reading content, outside transcription, an AI reading transcripts) that never stand in for each other ([`rules/고객자료.md`](rules/고객자료.md)).

**Skills for the repeat work.** Each skill has a `description` that tells Claude Code when to load it:

| Skill | Job |
|---|---|
| `learning-material` | A one-page industry primer for someone who has never seen the client's work |
| `ax-discovery` | Question tree, live information map and "the next question" during a discovery meeting |
| `ax-meeting` | Turns a transcript into minutes, with quotes checked against the source and decisions and to-dos linked into the client record |
| `ax-data-pipeline` | Pulls tables out of a client's file dump and tests the extraction rules against past jobs and with people |
| `consulting-methods` | Which method to use at which stage, and the ones I tried and dropped |
| `consulting-slides` | Korean client slides: conclusion titles, numbers visible in the figure |
| `ax-harvest` | Moves lessons from one client into skills, the template or the playbook, after checking for client words |
| `decision-brief` | A decision board: options with pictures, a recommendation, and a button that sends the choice back to the session |
| `ax-interview` | Stakeholder interview notes with a 12-area coverage grid and follow-up questions |
| `copydesk` | A page where a person edits only the wording of a multi-part draft |
| `lane` | Sorts a messy request into one of seven task types and runs it with the right output format |

**Checks are code where it matters.** [`check_client_terms.py`](skills/ax-harvest/scripts/check_client_terms.py) blocks client names and numbers from shared files before they are committed. `meeting.py check` in [`ax-meeting`](skills/ax-meeting/scripts/meeting.py) fails minutes whose quotes do not appear in the transcript. The skills come with 107 Python unit tests and 74 Node self-checks, all run on made-up data.

**Mistakes are written down with where the fix now lives.** [`playbook/틀렸던-것.md`](playbook/틀렸던-것.md) has 20 rows. Each says what went wrong, what to do next time, and which skill or rule now holds that lesson. Rows with no home yet are listed at the bottom, so the gaps stay visible.

**Manager and worker sessions.** One chat is the manager. It hands a stage to a worker session with a one-line instruction and merges only after running the tests itself ([`rules/관리자와일꾼.md`](rules/관리자와일꾼.md)).

---

## Decisions

See [`docs/decisions.md`](docs/decisions.md): eight decisions from the records, with what changed and why.

## Current status

- Stages 00 to 04: used once with one client (Oct to Nov 2026).
- Stage 05: designed, not used yet.
- Stages 06 to 08: placeholders with a few fixed points.
- Skills: the tests that come with them pass (Python 3.14, Node 26).
- No CI in this copy. Run the tests with the commands above.

---

## 한국어 요약

**AX 플레이북**은 작은 회사의 AI 전환(AX) 컨설팅을 Claude Code 로 진행하는 방법을 모은 저장소입니다. 고객 단계 아홉 개(00 접수 ~ 08 유지보수)의 단계 계약, 모든 단계가 따르는 규칙 일곱 개, 반복 일을 맡는 스킬 11개, 해 본 방법과 틀렸던 것을 적은 플레이북이 들어 있습니다.

- 2026년 10 ~ 11월 첫 고객 일을 하면서 만들었습니다. 00 ~ 04 단계는 실제 고객 한 곳에서 썼고, 05 는 설계만, 06 ~ 08 은 자리만 있습니다.
- 비공개 작업 저장소의 공개용 사본입니다. 고객 기록은 들어 있지 않고, 예시는 모두 지어낸 회사입니다. 이 사본의 파일은 모두 제가 쓴 것입니다.
- 쓰는 법: 스킬을 `~/.claude/skills/` 에 연결하고, `templates/client/` 를 `clients/<slug>/` 로 복사한 뒤 「`clients/<slug>/00_접수/CONTEXT.md` 를 따른다」 한 줄로 단계를 맡깁니다.
- 결정 기록은 [`docs/decisions.md`](docs/decisions.md) 에 있습니다.

## License

MIT. See [LICENSE](LICENSE).
