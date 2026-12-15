#!/usr/bin/env node
"use strict";
// 인터뷰 조수의 손. 노트를 쌓고, 빈 칸을 세고, 다음 질문을 고르고, 대시보드를 그립니다.
// 판단(무엇을 적을지)은 Claude 가 하고, 기록·집계·그리기는 여기가 합니다. 의존성 0.
//
//   node notes.js init --people "김가람|가람마을 영농조합 총무;박나루|나루마을 수협 간사" [--minutes 60] [--title 예선]
//   node notes.js init --file 명단.txt          # 한 줄에 한 명: "이름 역할…"
//   node notes.js ask <이름> [--n 3]            # 질문 묶음 (붙여넣기용). 물었다고 기록합니다.
//   node notes.js add <이름> --probe forbidden --text "..." [--flag 되묻기|엇갈림|금지후보|없음] [--quote "..."] [--with <노트id>]
//   node notes.js add --json '[{"who":"...","probe":"...","text":"...","flag":"","quote":""}]'
//   node notes.js log <이름> --q "질문" --a "답 원문"   # 대화 원문 보관
//   node notes.js resolve <노트id> [--note "어느 쪽으로 정했는지"]
//   node notes.js next [<이름>] [--n 3]          # 다음 질문. 이름이 없으면 빈 칸이 가장 많은 사람
//   node notes.js status                        # 텍스트 격자 + 처리할 것
//   node notes.js render                        # 인터뷰/대시보드.html
//   node notes.js export                        # 인터뷰/규칙목록.md + 인터뷰/디브리프-초안.md
//   node notes.js hypothesis <이름> --text "가설" --q "검증 질문" [--probe work]   # 사용자의 가설. next 1번이 됩니다
//   node notes.js verdict <이름> --result 확인|깨짐|부분 [--note "..."]
//   node notes.js decide add --id C1 --question "..." --options "A|…;B|…" [--rec A] [--why "왜 지금"]
//   node notes.js decide set C1 A --why "이유"          # 사용자의 결정. 디브리프 '판단'으로 갑니다
//   node notes.js decide                                # 결정 목록
//   node notes.js clock [--minutes 60]                  # 노트는 두고 시계만 다시
//   공통: --dir <폴더>  (기본 ./인터뷰, 환경변수 AX_INTERVIEW_DIR)

const fs = require("node:fs");
const path = require("node:path");
const Q = require("./questions");
const { render } = require("./render");

const argv = process.argv.slice(2);
function opt(name, dflt) {
  const i = argv.indexOf("--" + name);
  if (i < 0) return dflt;
  const v = argv[i + 1];
  return v == null || v.startsWith("--") ? true : v;
}
const DIR = path.resolve(String(opt("dir", process.env.AX_INTERVIEW_DIR || "인터뷰")));
const FILE = path.join(DIR, "상태.json");

function load() {
  try { return JSON.parse(fs.readFileSync(FILE, "utf8")); }
  catch (e) { return null; }
}
function save(state) {
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(FILE, JSON.stringify(state, null, 2));
}
function need() {
  const s = load();
  if (s) { s.hypotheses = s.hypotheses || []; s.decisions = s.decisions || []; }
  if (!s) { console.error("아직 시작하지 않았습니다. 먼저  node notes.js init --people \"이름|역할;...\""); process.exit(2); }
  return s;
}
function person(state, name) {
  const p = (state.people || []).find((x) => x.name === name);
  if (!p) { console.error("그런 사람 없음: " + name + "  (" + state.people.map((x) => x.name).join(", ") + ")"); process.exit(2); }
  return p;
}

// ── 집계 ──────────────────────────────────────────────────────
function ctxFor(state, p) {
  const notes = state.notes.filter((n) => n.who === p.name && !n.deleted);
  const covered = new Set(notes.map((n) => n.probe));
  const asked = new Set(state.asked.filter((a) => a.who === p.name).map((a) => a.probe));
  const 되묻기 = notes.filter((n) => n.flag === "되묻기" && !n.resolved).map((n) => ({ quote: n.quote || n.text, probe: n.probe }));
  const 엇갈림 = notes.filter((n) => n.flag === "엇갈림" && !n.resolved).map((n) => {
    const other = state.notes.find((o) => o.id === n.with);
    return { other: other ? other.who : "다른 분", theirs: other ? other.text : n.text };
  });
  const 가설 = (state.hypotheses || []).filter((h) => h.who === p.name && !h.result && h.question);
  return { covered, asked, 되묻기, 엇갈림, 가설 };
}
function derive(state) {
  const live = state.notes.filter((n) => !n.deleted);
  const people = state.people || [];
  let filled = 0;
  for (const p of people) for (const pr of Q.PROBES) if (live.some((n) => n.who === p.name && n.probe === pr.key)) filled++;
  const open = live.filter((n) => n.flag && n.flag !== "없음" && !n.resolved);
  const counts = { 되묻기: 0, 엇갈림: 0, 금지후보: 0 };
  for (const n of open) if (counts[n.flag] != null) counts[n.flag]++;
  // 다음 질문: 되물을 것이 있는 사람 → 빈 칸 많은 사람 순
  const ranked = people.map((p) => {
    const c = ctxFor(state, p);
    const gaps = Q.PROBE_KEYS.filter((k) => k !== "conflict" && !c.covered.has(k)).length;
    return { p, c, score: c.되묻기.length * 100 + c.엇갈림.length * 50 + gaps };
  }).sort((a, b) => b.score - a.score);
  const next = ranked.map((r) => ({ who: r.p.name, role: r.p.role, qs: Q.질문묶음(r.p, r.c, 3) })).filter((n) => n.qs.length);
  const flags = open.map((n) => {
    const other = n.with ? state.notes.find((o) => o.id === n.with) : null;
    return { id: n.id, who: n.who, probe: n.probe, flag: n.flag, text: n.text, quote: n.quote, with: other ? other.who + ": " + other.text : "" };
  });
  return { coverage: { filled, total: people.length * 12 }, counts, next, flags, stateFile: FILE };
}

// ── 명령 ──────────────────────────────────────────────────────
const cmd = argv[0];

if (cmd === "init") {
  let people = [];
  const file = opt("file", null);
  if (file && file !== true) {
    for (const line of fs.readFileSync(String(file), "utf8").split("\n")) {
      const t = line.trim().replace(/^[-*•\d.)\s]+/, "");
      if (!t) continue;
      const m = t.match(/^(\S+)\s*[|·:,\s]\s*(.*)$/);
      people.push(m ? { name: m[1], role: m[2].trim() } : { name: t, role: "" });
    }
  } else {
    const raw = String(opt("people", ""));
    for (const part of raw.split(/[;\n]/)) {
      const t = part.trim(); if (!t) continue;
      const [name, ...rest] = t.split("|");
      people.push({ name: name.trim(), role: rest.join("|").trim() });
    }
  }
  if (!people.length) { console.error("사람이 없습니다. --people \"이름|역할;이름|역할\" 또는 --file 명단.txt"); process.exit(2); }
  const state = {
    title: String(opt("title", "인터뷰")), startedAt: new Date().toISOString(), minutes: Number(opt("minutes", 60)) || 60,
    people, notes: [], asked: [], transcript: [], seq: 0, hypotheses: [], decisions: [],
  };
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  console.log("시작 · " + people.length + "명 · " + state.minutes + "분 · " + FILE);
  for (const p of people) console.log("  " + p.name + "  " + (p.role || "") + "  → 우선: " + Q.우선순위(p.role).slice(0, 3).map((k) => Q.LABEL[k]).join(" · "));
  console.log("대시보드: " + path.join(DIR, "대시보드.html"));
  process.exit(0);
}

if (cmd === "ask" || cmd === "next") {
  const state = need();
  const n = Number(opt("n", 3)) || 3;
  let p;
  if (argv[1] && !argv[1].startsWith("--")) p = person(state, argv[1]);
  else { const d = derive(state); if (!d.next.length) { console.log("물을 것이 없습니다. 12칸이 다 찼습니다."); process.exit(0); } p = person(state, d.next[0].who); }
  const qs = Q.질문묶음(p, ctxFor(state, p), n);
  if (!qs.length) { console.log(p.name + ": 더 물을 칸이 없습니다."); process.exit(0); }
  if (cmd === "ask") {
    const at = new Date().toISOString();
    for (const q of qs) state.asked.push({ who: p.name, probe: q.probe, q: q.q, at });
    save(state);
  }
  console.log("[" + p.name + "] " + (p.role || ""));
  qs.forEach((q, i) => console.log((i + 1) + ". " + q.q + "   (" + q.kind + " · " + Q.LABEL[q.probe] + ")"));
  process.exit(0);
}

if (cmd === "add") {
  const state = need();
  let items = [];
  const js = opt("json", null);
  if (js && js !== true) {
    try { items = JSON.parse(String(js)); } catch (e) { console.error("--json 이 JSON 배열이 아닙니다: " + e.message); process.exit(2); }
  } else {
    const who = argv[1];
    if (!who || who.startsWith("--")) { console.error("이름이 필요합니다. add <이름> --probe <칸> --text \"...\""); process.exit(2); }
    items = [{ who, probe: opt("probe", ""), text: opt("text", ""), flag: opt("flag", ""), quote: opt("quote", ""), with: opt("with", "") }];
  }
  const added = [];
  for (const it of items) {
    const p = person(state, String(it.who || "").trim());
    const probe = Q.PROBE_KEYS.includes(it.probe) ? it.probe : null;
    if (!probe) { console.error("칸 이름이 틀렸습니다: " + it.probe + "  (" + Q.PROBE_KEYS.join(" ") + ")"); process.exit(2); }
    const text = String(it.text || "").trim();
    if (!text) continue;
    // 플래그: 명시가 우선. 없으면 금지 후보 → 되묻기 순으로 자동.
    let flag = String(it.flag || "").trim();
    if (!flag) {
      if (Q.금지후보(text)) flag = "금지후보";
      // 되묻기는 봇 동작을 바꾸는 숫자(주기·시각·마감·물량)에만. 조합원 수 같은 규모는 되묻지 않습니다.
      else if (Q.되묻기트리거.test(text) && ["work", "trigger", "data", "actions", "outputs"].includes(probe) && !/가구|명\b|조합원|인구|세대/.test(text)) flag = "되묻기";
    }
    if (flag === "없음") flag = "";
    const note = {
      id: "N" + (++state.seq), who: p.name, probe, text, flag,
      quote: String(it.quote || "").trim() || (flag === "되묻기" ? text : ""),
      with: String(it.with || "").trim() || "", resolved: false, createdAt: new Date().toISOString(),
    };
    state.notes.push(note);
    added.push(note);
  }
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  for (const n of added) console.log(n.id + " [" + n.who + " · " + Q.LABEL[n.probe] + "]" + (n.flag ? " ⚑" + n.flag : "") + " " + n.text);
  if (!added.length) console.log("담은 것 없음");
  process.exit(0);
}

if (cmd === "log") {
  const state = need();
  const p = person(state, argv[1]);
  state.transcript.push({ who: p.name, q: String(opt("q", "")), a: String(opt("a", "")), at: new Date().toISOString() });
  save(state);
  console.log("기록 " + state.transcript.length + "건");
  process.exit(0);
}

if (cmd === "resolve") {
  const state = need();
  const n = state.notes.find((x) => x.id === argv[1]);
  if (!n) { console.error("그런 노트 없음: " + argv[1]); process.exit(2); }
  n.resolved = true;
  const memo = opt("note", "");
  if (memo && memo !== true) n.decision = String(memo);
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  console.log(n.id + " 정리됨" + (n.decision ? " — " + n.decision : ""));
  process.exit(0);
}

if (cmd === "status") {
  const state = need();
  const d = derive(state);
  const left = state.startedAt ? Math.max(0, Math.round((new Date(state.startedAt).getTime() + state.minutes * 60000 - Date.now()) / 60000)) : null;
  console.log((state.title || "인터뷰") + " · 채운 칸 " + d.coverage.filled + "/" + d.coverage.total +
    " · 되물을 것 " + d.counts.되묻기 + " · 엇갈림 " + d.counts.엇갈림 + " · 금지 후보 " + d.counts.금지후보 +
    (left != null ? " · 남은 " + left + "분" : ""));
  const head = "          " + Q.PROBES.map((p) => p.label.slice(0, 2)).join(" ");
  console.log(head);
  for (const p of state.people) {
    const cells = Q.PROBES.map((pr) => {
      const ns = state.notes.filter((n) => n.who === p.name && n.probe === pr.key && !n.deleted);
      const open = ns.filter((n) => n.flag && !n.resolved);
      if (!ns.length) return " · ";
      if (open.some((n) => n.flag === "엇갈림")) return " ! ";
      if (open.some((n) => n.flag === "금지후보")) return " ✕ ";
      if (open.some((n) => n.flag === "되묻기")) return " ? ";
      return " ■ ";
    }).join("");
    console.log(p.name.padEnd(5, "　") + cells);
  }
  if (d.flags.length) {
    console.log("\n처리할 것");
    for (const f of d.flags) console.log("  " + f.id + " [" + f.flag + "] " + f.who + " · " + Q.LABEL[f.probe] + " — " + f.text + (f.with ? "  ↔ " + f.with : ""));
  }
  const openD = (state.decisions || []).filter((x) => !x.choice).length, openH = (state.hypotheses || []).filter((x) => !x.result).length;
  if (openD || openH) console.log("\n미결 결정 " + openD + " · 미확인 가설 " + openH);
  if (d.next.length) console.log("\n지금 물을 사람: " + d.next[0].who + "  →  node notes.js ask " + d.next[0].who);
  process.exit(0);
}

if (cmd === "render") {
  const state = need();
  const out = path.join(DIR, "대시보드.html");
  fs.writeFileSync(out, render(state, derive(state)));
  console.log(out);
  process.exit(0);
}

if (cmd === "export") {
  const state = need();
  const live = state.notes.filter((n) => !n.deleted);
  const by = (k) => live.filter((n) => n.probe === k);
  const line = (n) => "- " + n.text + "  _(" + n.who + (n.flag && !n.resolved ? " · " + n.flag : "") + (n.decision ? " · 판단: " + n.decision : "") + ")_";
  const 규칙 = [
    "# 에이전트 규칙 목록 — 인터뷰에서 나온 것만", "",
    "> agent.js 의 시스템 프롬프트와 코드에 옮길 재료입니다. 금지와 자율 범위는 프롬프트에 적는 것으로 끝내지 말고 코드로도 막으십시오.", "",
    "## 하면 안 되는 것 (금지 + 해달라지만 거절할 것)",
    ...by("forbidden").map(line), ...live.filter((n) => n.flag === "금지후보" && n.probe !== "forbidden").map((n) => line(n) + "  ← 요청이지만 거절"),
    "", "## 어디까지 알아서, 어디부터 사람 (자율 범위)", ...by("authority").map(line),
    "", "## 모르거나 틀렸을 때", ...by("failure").map(line),
    "", "## 답의 모양", ...by("outputs").map(line),
    "", "## 들어오는 말 (처리해야 할 입력)", ...by("inputs").map(line),
    "", "## 근거 자료와 그 함정", ...by("data").map(line),
    "", "## 언제 움직이나 · 무엇을 대신하나", ...by("trigger").map(line), ...by("actions").map(line),
    "", "## 엇갈림과 판단",
    ...live.filter((n) => n.flag === "엇갈림").map((n) => line(n) + (n.resolved ? "" : "  ← **아직 판단 안 함**")),
    ...(state.decisions || []).map((d) => "- **" + d.question + "** → " + (d.choice ? d.choice + ". " + (d.options.find((o) => o.key === d.choice) || {}).label + (d.reason ? "  _(이유: " + d.reason + ")_" : "") : "**미결**")),
    "", "## 성공 기준", ...by("done").map(line),
    "", "## 아직 안 물은 칸",
    ...state.people.flatMap((p) => Q.PROBE_KEYS.filter((k) => k !== "conflict" && !live.some((n) => n.who === p.name && n.probe === k)).map((k) => "- " + p.name + " · " + Q.LABEL[k])),
    "",
  ].join("\n");
  const 디브리프 = [
    "# 디브리프 초안", "",
    "## 1. 현장에서 발굴한 문제", ...by("work").map(line), ...by("users").map(line),
    "", "### 세운 가설과 결과", ...(state.hypotheses || []).map((h) => "- " + h.who + ": " + h.text + " → " + (h.result || "미확인") + (h.note ? " (" + h.note + ")" : "")),
    "", "## 2. 데이터 수집·검증·정제에서 발견한 것", ...by("data").map(line),
    "", "## 3. 이해관계자 사이의 엇갈림과 우리의 판단",
    ...live.filter((n) => n.flag === "엇갈림").map((n) => line(n)),
    ...(state.decisions || []).map((d) => "- **" + d.question + "** → " + (d.choice ? d.choice + ". " + (d.options.find((o) => o.key === d.choice) || {}).label + (d.reason ? " — " + d.reason : "") : "미결")),
    "", "## 4. 에이전트 설계 원칙 (금지·자율 범위·실패 처리)", ...by("forbidden").map(line), ...by("authority").map(line), ...by("failure").map(line),
    "", "## 5. 구현 과정과 강점", "- (작성)",
    "", "## 6. 한계와 다음 단계", ...live.filter((n) => n.flag && !n.resolved).map((n) => "- 미해결: " + n.text + " (" + n.who + ")"),
    "",
  ].join("\n");
  fs.writeFileSync(path.join(DIR, "규칙목록.md"), 규칙);
  fs.writeFileSync(path.join(DIR, "디브리프-초안.md"), 디브리프);
  console.log(path.join(DIR, "규칙목록.md"));
  console.log(path.join(DIR, "디브리프-초안.md"));
  process.exit(0);
}

// ── 가설: 사용자가 세운 한 줄 + Claude 가 바꾼 검증 질문. next/ask 가 그 질문을 1번에 올립니다.
if (cmd === "hypothesis") {
  const state = need();
  const p = person(state, argv[1]);
  const text = String(opt("text", "")).trim();
  if (!text || text === "true") { console.error("가설 문장이 필요합니다. hypothesis <이름> --text \"...\" --q \"검증 질문\" [--probe work]"); process.exit(2); }
  const h = { id: "H" + (state.hypotheses.length + 1), who: p.name, text, question: String(opt("q", "")).trim(), probe: String(opt("probe", "work")), result: "", note: "", at: new Date().toISOString() };
  if (h.question === "true") h.question = "";
  state.hypotheses.push(h);
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  console.log(h.id + " [" + p.name + "] 가설: " + h.text + (h.question ? "\n   검증 질문: " + h.question : "\n   (검증 질문 없음 — --q 로 넣으세요)"));
  process.exit(0);
}
if (cmd === "verdict") {
  const state = need();
  const p = person(state, argv[1]);
  const h = state.hypotheses.filter((x) => x.who === p.name && !x.result).pop();
  if (!h) { console.error(p.name + " 에게 판정할 가설이 없습니다."); process.exit(2); }
  const r = String(opt("result", "")).trim();
  if (!["확인", "깨짐", "부분"].includes(r)) { console.error("--result 확인|깨짐|부분"); process.exit(2); }
  h.result = r; h.note = String(opt("note", "")); if (h.note === "true") h.note = "";
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  console.log(h.id + " " + r + (h.note ? " — " + h.note : ""));
  process.exit(0);
}

// ── 결정 카드: 사람이 정할 자리. add 로 열고 set 으로 닫습니다. 판단과 이유는 디브리프로 갑니다.
if (cmd === "decide") {
  const state = need();
  const sub = argv[1];
  if (sub === "add") {
    const id = String(opt("id", "C" + (state.decisions.length + 1)));
    const question = String(opt("question", "")).trim();
    if (!question || question === "true") { console.error("--question 이 필요합니다"); process.exit(2); }
    const options = String(opt("options", "")).split(";").map((s) => s.trim()).filter(Boolean).map((s) => { const [k, ...r] = s.split("|"); return { key: k.trim(), label: r.join("|").trim() }; });
    if (options.length < 2) { console.error("--options \"A|…;B|…\" 두 개 이상"); process.exit(2); }
    const d = { id, question, options, rec: String(opt("rec", "")).replace("true", ""), why_now: String(opt("why", "")).replace("true", ""), choice: "", reason: "", at: new Date().toISOString() };
    state.decisions = state.decisions.filter((x) => x.id !== id).concat([d]);
    save(state);
    fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
    console.log(d.id + " 열림: " + d.question + "\n" + options.map((o) => "  " + o.key + ". " + o.label + (o.key === d.rec ? "  (추천)" : "")).join("\n"));
    process.exit(0);
  }
  if (sub === "set") {
    const d = state.decisions.find((x) => x.id === argv[2]);
    if (!d) { console.error("그런 결정 없음: " + argv[2]); process.exit(2); }
    const choice = String(argv[3] || "").trim();
    if (!d.options.some((o) => o.key === choice)) { console.error("선택지는 " + d.options.map((o) => o.key).join("/")); process.exit(2); }
    d.choice = choice; d.reason = String(opt("why", "")).replace("true", ""); d.decidedAt = new Date().toISOString();
    save(state);
    fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
    const o = d.options.find((x) => x.key === choice);
    console.log(d.id + " → " + choice + ". " + o.label + (d.reason ? "  — " + d.reason : ""));
    process.exit(0);
  }
  for (const d of state.decisions) console.log((d.choice ? "■ " : "□ ") + d.id + " " + d.question + (d.choice ? "  → " + d.choice + (d.reason ? " (" + d.reason + ")" : "") : "  (미결)"));
  if (!state.decisions.length) console.log("결정 카드 없음");
  process.exit(0);
}

// ── 시계: 인터뷰를 다시 시작할 때 노트는 두고 시간만 새로.
if (cmd === "clock") {
  const state = need();
  state.startedAt = new Date().toISOString();
  const m = Number(opt("minutes", state.minutes || 60)); if (m > 0) state.minutes = m;
  save(state);
  fs.writeFileSync(path.join(DIR, "대시보드.html"), render(state, derive(state)));
  console.log("시계 재설정 · " + state.minutes + "분");
  process.exit(0);
}

console.log(fs.readFileSync(__filename, "utf8").split("\n").filter((l) => l.startsWith("//")).map((l) => l.replace(/^\/\/ ?/, "")).join("\n"));
process.exit(cmd ? 2 : 0);
