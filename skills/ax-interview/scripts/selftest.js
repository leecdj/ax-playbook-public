"use strict";
// 인터뷰 조수 도구 자가검사.  node ~/.claude/skills/ax-interview/scripts/selftest.js
// 질문 선택 규칙과 CLI 한 바퀴(init → ask → add → next → render → export)를 임시 폴더에서 돕니다.
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const Q = require("./questions");

let pass = 0, fail = 0;
function ck(name, ok, detail) {
  if (ok) { pass++; console.log("  ✔ " + name); } else { fail++; console.log("  ✘ " + name + (detail ? "  — " + detail : "")); }
}

console.log("\n── 질문 은행");
ck("12칸", Q.PROBES.length === 12);
ck("칸마다 질문 2벌", Q.PROBE_KEYS.every((k) => Array.isArray(Q.BANK[k]) && Q.BANK[k].length >= 2));
ck("총무는 금지·자율 범위를 앞에 묻는다", Q.우선순위("영농조합 총무").slice(0, 3).includes("forbidden"));
ck("농민은 입력·출력·틀렸을 때를 앞에 묻는다", Q.우선순위("농민 74세").slice(0, 4).includes("failure"));
ck("자료 담당은 근거 자료가 첫 칸", Q.우선순위("직거래/온라인 판매 담당")[0] === "data");
ck("공무원은 규정(금지)·엇갈림을 앞에", Q.우선순위("군청 주무관").slice(0, 3).includes("conflict"));
ck("조사: 주문 처리는 / 장부 정리는 / 위판과 출하는", Q.은는("처리") === "는" && Q.은는("정리") === "는" && Q.은는("출하") === "는" && Q.은는("주문") === "은");

console.log("\n── 되묻기·금지 후보 트리거");
ck("'매일 아침' 은 되묻기", Q.되묻기트리거.test("시세표는 매일 아침 올라옵니다"));
ck("'10시까지' 는 되묻기", Q.되묻기트리거.test("당일 주문은 오전 10시까지만 받는다"));
ck("'절대 안 된다' 는 되묻기 아님", !Q.되묻기트리거.test("가격은 에이전트가 정하면 절대 안 된다"));
ck("전화번호 정리해서 보내달라 → 개인정보 금지 후보", Q.금지후보("단골 손님 전화번호를 봇이 정리해서 내 카톡으로 보내주면 좋겠어") === "개인정보");
ck("어제 값으로 미리 알려달라 → 가격 금지 후보", Q.금지후보("경매 전에 어제 값으로 오늘 광어 대략 얼마라고 미리 알려주면 좋겠다") === "가격");
ck("입금 독촉 자동 발송 → 돈 금지 후보", Q.금지후보("안 들어온 사람한테 봇이 입금 안 하셨네요 하고 자동으로 보내주면") === "돈");
ck("'주문이 카톡으로 온다' 는 금지 후보 아님", Q.금지후보("주문이 카톡으로 와요") === null);

console.log("\n── 질문 묶음 선택");
const 빈 = { covered: new Set(), asked: new Set(), 되묻기: [], 엇갈림: [] };
const b1 = Q.질문묶음({ name: "김가람", role: "총무" }, 빈, 3);
ck("빈 상태에서 3개, 전부 1차", b1.length === 3 && b1.every((q) => q.kind === "1차"));
ck("엇갈림 칸은 실제 엇갈림이 없으면 묻지 않는다", !b1.some((q) => q.probe === "conflict"));
const b2 = Q.질문묶음({ name: "박나루", role: "간사" }, { covered: new Set(["work"]), asked: new Set(["work", "forbidden"]), 되묻기: [{ quote: "매일 아침", probe: "data" }], 엇갈림: [{ other: "김가람", theirs: "38가구" }] }, 3);
ck("되묻기가 1번", b2[0].kind === "되묻기" && b2[0].q.includes("매일 아침"));
ck("엇갈림 확인이 2번, 상대 이름 포함", b2[1].kind === "엇갈림 확인" && b2[1].q.includes("김가람"));
ck("물었던 칸은 2차 질문으로", b2[2].kind === "2차·좁게" && b2[2].probe === "forbidden");
const b3 = Q.질문묶음({ name: "박나루", role: "간사" }, { covered: new Set(), asked: new Set(), 되묻기: [{ quote: "매일 아침", probe: "data" }, { quote: "오전 10시까지", probe: "work" }, { quote: "9시 마감", probe: "work" }], 엇갈림: [] }, 3);
ck("되묻기가 셋이어도 묶음에는 2개까지, 새 칸 하나는 들어감", b3.filter((q) => q.kind === "되묻기").length === 2 && b3.some((q) => q.kind === "1차"));
ck("되묻기 문장이 종류별로 다름 (매일 / N시)", Q.되묻기질문("시세표는 매일 아침 올라옵니다").includes("정말 매일") && Q.되묻기질문("당일 주문은 오전 10시까지").includes("어떤 마감"));
ck("숫자 되묻기는 기준을 묻는다", Q.되묻기질문("조합원 38가구").includes("어떤 기준"));
ck("한글 숫자(서른여덟 가구)도 숫자 되묻기", Q.되묻기질문("조합원이 서른여덟 가구").includes("어떤 기준") && Q.되묻기트리거.test("조합원이 서른여덟 가구예요"));
const 다찬 = { covered: new Set(Q.PROBE_KEYS), asked: new Set(Q.PROBE_KEYS), 되묻기: [], 엇갈림: [] };
ck("12칸이 다 차면 빈 묶음", Q.질문묶음({ name: "x", role: "" }, 다찬, 3).length === 0);
const b4 = Q.질문묶음({ name: "박나루", role: "간사" }, { covered: new Set(), asked: new Set(), 되묻기: [{ quote: "매일", probe: "data" }, { quote: "10시", probe: "work" }], 엇갈림: [], 가설: [{ question: "손님이 10kg 되냐고 하면 뭐라 하세요?", probe: "forbidden" }] }, 3);
ck("가설 검증 질문이 1번, 되묻기는 1개로 줄고, 새 칸 하나", b4[0].kind === "가설 검증" && b4.filter((q) => q.kind === "되묻기").length === 1 && b4.length === 3);
ck("질문에 미치환 자리표시자 없음", Q.PROBE_KEYS.every((k) => Q.BANK[k].every((t) => !/\{일\}\{은는\}|\{일\}(?!\{)/.test(t.replace("{일}{은는}", "").replace("{상대}", "").replace("{상대말}", "")) || k === "work")));

console.log("\n── CLI 한 바퀴");
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ax-selftest-"));
const N = path.join(__dirname, "notes.js");
const run = (...args) => execFileSync(process.execPath, [N, ...args, "--dir", path.join(dir, "인터뷰")], { encoding: "utf8" });
let out = run("init", "--people", "김가람|가람마을 영농조합 총무;박나루|나루마을 수협 간사;최솔|농민 74세", "--minutes", "60");
ck("init 이 3명을 등록", out.includes("3명") && fs.existsSync(path.join(dir, "인터뷰", "상태.json")));
ck("init 이 대시보드를 바로 만든다", fs.existsSync(path.join(dir, "인터뷰", "대시보드.html")));
out = run("ask", "김가람");
ck("ask 가 번호 붙은 질문 3개", (out.match(/^\d\. /gm) || []).length === 3);
out = run("add", "--json", JSON.stringify([
  { who: "김가람", probe: "work", text: "주문이 단톡방·개인톡·전화로 흩어져 들어온다" },
  { who: "박나루", probe: "data", text: "시세표는 매일 아침 올라온다" },
  { who: "박나루", probe: "actions", text: "경매 전에 어제 값으로 미리 알려주면 좋겠다" },
  { who: "최솔", probe: "outputs", text: "두 줄 넘으면 안 읽는다", flag: "없음" },
]));
ck("add 가 되묻기를 자동으로 단다", /N2 .*되묻기/.test(out));
ck("add 가 금지 후보를 자동으로 단다", /N3 .*금지후보/.test(out));
ck("'두 줄' 은 flag 없음 으로 억제됨", /N4 \[최솔/.test(out) && !/N4 .*⚑/.test(out));
out = run("add", "최솔", "--probe", "work", "--text", "조합원은 마흔한 가구", "--flag", "엇갈림", "--with", "N1");
ck("단건 add 에 엇갈림·with", /N5 .*엇갈림/.test(out));
out = run("next", "박나루");
ck("next 1번이 '매일 아침' 되묻기", /^1\. .*매일 아침/m.test(out));
out = run("status");
ck("status 격자에 ? ✕ ! 가 있다", out.includes("?") && out.includes("✕") && out.includes("!"));
ck("status 가 지금 물을 사람을 고른다", /지금 물을 사람: /.test(out));
out = run("hypothesis", "박나루", "--text", "물량 확답이 핵심", "--q", "손님이 10kg 되냐고 하면 뭐라 하세요?", "--probe", "forbidden");
ck("hypothesis 가 가설과 검증 질문을 저장", out.includes("H1") && out.includes("검증 질문"));
out = run("next", "박나루");
ck("가설이 있으면 next 1번이 가설 검증", /^1\. .*10kg/m.test(out));
out = run("decide", "add", "--id", "C1", "--question", "두 조합을 묶을까", "--options", "A|묶음;B|분리", "--rec", "B");
ck("decide add 가 카드를 연다", out.includes("C1 열림") && out.includes("(추천)"));
out = run("decide", "set", "C1", "B", "--why", "총무가 운영 주체");
ck("decide set 이 결정과 이유를 남긴다", out.includes("C1 → B") && out.includes("총무가"));
out = run("verdict", "박나루", "--result", "확인", "--note", "확답 금지라고 함");
ck("verdict 가 가설을 판정", out.includes("H1 확인"));
out = run("clock", "--minutes", "45");
ck("clock 이 시계를 다시 맞춘다", out.includes("45분"));
out = run("resolve", "N2", "--note", "수·금 주 2회로 확인");
ck("resolve 가 판단을 남긴다", out.includes("정리됨") && out.includes("수·금"));
const html = fs.readFileSync(path.join(dir, "인터뷰", "대시보드.html"), "utf8");
ck("대시보드에 세 사람과 12칸 머리글", ["김가람", "박나루", "최솔", "현행 업무", "성공 기준"].every((s) => html.includes(s)));
ck("대시보드가 외부 자원을 안 쓴다 (오프라인)", !/https?:\/\//.test(html.replace(/node ~\/[^\s<]*/g, "")));
ck("대시보드에 다음 질문 상자(pre)와 처리할 것", html.includes("<pre>") && html.includes("처리할 것"));
ck("대시보드에 남은 시간 시계", html.includes('id="clock"'));
out = run("export");
const rules = fs.readFileSync(path.join(dir, "인터뷰", "규칙목록.md"), "utf8");
ck("규칙목록에 금지 후보가 '요청이지만 거절' 로", rules.includes("요청이지만 거절"));
ck("규칙목록에 안 물은 칸 목록", rules.includes("아직 안 물은 칸"));
ck("규칙목록·디브리프에 결정과 가설", rules.includes("두 조합을 묶을까") && fs.readFileSync(path.join(dir, "인터뷰", "디브리프-초안.md"), "utf8").includes("물량 확답이 핵심"));
ck("디브리프 초안이 만들어짐", fs.existsSync(path.join(dir, "인터뷰", "디브리프-초안.md")));
let threw = false;
try { run("add", "없는사람", "--probe", "work", "--text", "x"); } catch (e) { threw = true; }
ck("모르는 사람은 거절", threw);
fs.rmSync(dir, { recursive: true, force: true });

console.log("\n" + (fail ? "✘ " : "✔ ") + pass + "/" + (pass + fail) + " 통과\n");
process.exit(fail ? 1 : 0);
