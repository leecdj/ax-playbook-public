"use strict";
// 질문 은행. 인터뷰 조수가 "무엇을 물을지" 정하는 규칙이 전부 여기 있습니다.
//
// 원칙 (AI_TOP_100 2025 기출·2026 리허설에서 반복된 것):
//   - 12칸을 빠짐없이 한 번씩은 찌른다. 넓게 한 바퀴 → 빈 칸만 좁게.
//   - 수치·주기·마감은 반드시 한 번 되묻는다. 첫 답은 뭉뚱그린 말이다.
//   - "해달라는 것"이 가격·물량·돈·개인정보에 닿으면 요구가 아니라 금지 후보다.
//   - 같은 칸을 다른 사람에게 한 번 더 묻는다. 숫자가 다르면 "기준이 뭐예요?".

// 12칸. kakao-agent/requirements.js 의 PROBES 와 같은 key 를 씁니다 (나중에 그쪽으로 옮기기 쉽게).
const PROBES = [
  { key: "work",      label: "현행 업무" },
  { key: "users",     label: "쓸 사람" },
  { key: "trigger",   label: "시작 조건" },
  { key: "actions",   label: "대신할 동작" },
  { key: "inputs",    label: "들어오는 말" },
  { key: "outputs",   label: "내놓는 모양" },
  { key: "data",      label: "근거 자료" },
  { key: "authority", label: "자율 범위" },
  { key: "forbidden", label: "금지" },
  { key: "failure",   label: "틀렸을 때" },
  { key: "conflict",  label: "엇갈림" },
  { key: "done",      label: "성공 기준" },
];
const PROBE_KEYS = PROBES.map((p) => p.key);
const LABEL = Object.fromEntries(PROBES.map((p) => [p.key, p.label]));

// 칸별 질문. 1차(넓게)와 2차(좁게) 두 벌. {일} 은 그 사람의 일(주문/장부/경매…)로 바뀝니다.
const BANK = {
  work: [
    "지금 {일}{은는} 어떤 순서로 하세요? 그 중에 제일 손이 많이 가는 데가 어디예요?",
    "그 일이 하루에 몇 번쯤, 어느 시간대에 몰리나요?",
  ],
  users: [
    "이걸 실제로 쓸 분은 누구고, 보통 언제 어떤 식으로 보시나요?",
    "그분들 중에 글보다 말이나 사진이 편한 분도 계세요?",
  ],
  trigger: [
    "에이전트가 언제 움직여야 하나요? 누가 어떻게 말을 걸면 시작되나요?",
    "자료가 바뀌면 누가 언제 알려주나요? 바쁘면 얼마나 밀리나요?",
  ],
  actions: [
    "대신 해줬으면 하는 게 구체적으로 뭔가요? 알려주기까지인가요, 처리까지인가요?",
    "그중에 사람이 꼭 한 번 봐야 하는 건 뭔가요?",
  ],
  inputs: [
    "사람들이 실제로 보내는 말을 그대로 예로 들어주실 수 있나요? 사진이나 음성도 오나요?",
    "'그거 얼마여'처럼 뭘 말하는지 안 적고 묻는 경우도 있나요?",
  ],
  outputs: [
    "답은 어떤 모양이어야 하나요? 몇 줄까지 읽으세요? 말투에 정해진 게 있나요?",
    "답이 길면 어떻게 하세요? 두 줄 넘으면 안 읽는다는 분도 계시던데요.",
  ],
  data: [
    "답의 근거 자료가 뭔가요? 누가 언제 어떻게 갱신하나요?",
    "그 자료에 작년 것이 섞여 있거나, 같은 걸 다르게 적은 데는 없나요? 단위는 통일돼 있나요?",
  ],
  authority: [
    "어디까지 에이전트가 알아서 하고, 어디부터 사람 확인을 받아야 하나요? 예를 들어 주문 접수는 자동, 돈 오가는 건 확인, 이런 식은 어떠세요?",
    "급한 건이 오면 붙들고 있어야 하나요, 바로 사람한테 넘겨야 하나요?",
  ],
  forbidden: [
    "절대 하면 안 되는 게 있나요? 가격·물량·개인정보처럼 조심할 것도요.",
    "가격은 누가 언제 정하나요? 에이전트가 먼저 값을 말해도 되나요?",
  ],
  failure: [
    "에이전트가 틀리거나 모르면 무슨 일이 벌어지나요? 그때 어떻게 해야 하나요?",
    "반품이나 불만이 들어오면 지금은 어떻게 처리하고, 기록은 남아 있나요?",
  ],
  conflict: [
    "{상대}님은 {상대말} 라고 하셨는데, 어느 쪽 기준이 맞나요? 같은 걸 두고 말씀하시는 건가요?",
    "두 조합을 창구 하나로 묶는 건 어떻게 보세요?",
  ],
  done: [
    "잘 돌아간다는 걸 뭘로 판단하시겠어요? 반대로, 안 해도 되는 일은 뭔가요?",
    "보고해야 할 숫자가 있나요? 건수나 응답 시간 같은 것.",
  ],
};

// 되묻기. 첫 답에 이런 말이 있으면 그 자리에 질문 하나를 박습니다.
const 되묻기트리거 = /매일|날마다|아침마다|저녁마다|보통|대략|대충|가끔|자주|항상|늘 |쯤|정도|거의|웬만|대부분|수시로|틈틈이|한 번씩|두 번|세 번|\d+\s*(시|분|일|번|회|주|kg|개|포기|단|접|박스|가구|명|%|원|미|마리)|(서른|마흔|쉰|예순|일흔|여든|아흔|스물|열|백)\S*\s*(가구|명|개|포기|단|접|박스|미|마리)/;
function 되묻기질문(인용) {
  const q = String(인용 || "").trim().replace(/[.。]$/, "");
  const 따옴 = "\u201C" + q + "\u201D";
  // 종류별로 다르게 되묻습니다. 셋이 전부 같은 꼬리말이면 상대가 질문을 안 읽습니다.
  if (/매일|날마다|아침마다|저녁마다|수시로|항상|늘 |자주|가끔|틈틈이/.test(q)) {
    return 따옴 + " 라고 하셨는데, 정말 매일인가요? 요일과 시각이 정확히 어떻게 되나요?";
  }
  if (/\d+\s*시/.test(q) || /마감/.test(q)) {
    return 따옴 + " 에서 그 시각은 어떤 마감인가요? 누가 무엇을 하는 기준이고, 그 뒤에 오면 어떻게 되나요?";
  }
  if (/(\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|스물|서른|마흔|쉰|예순|일흔|여든|아흔|백)\S*\s*(가구|명|개|포기|단|접|박스|kg|미|마리|%|원|번|회)/.test(q)) {
    return 따옴 + " 라고 하셨는데, 그 숫자는 어떤 기준으로 센 건가요? 다른 분 숫자와 다르면 어느 쪽을 써야 하나요?";
  }
  if (/보통|대략|대충|거의|웬만|대부분|쯤|정도/.test(q)) {
    return 따옴 + " 라고 하셨는데, 예외는 언제인가요? 가장 흔한 경우와 가장 드문 경우를 하나씩 들어주실 수 있나요?";
  }
  return 따옴 + " 라고 하셨는데, 정확히는 어떻게 되나요? (요일·시각·횟수·기준)";
}

// 금지 후보. 상대가 "해달라"는 말이 이 영역에 닿으면 요구사항이 아니라 거절 사유일 수 있습니다.
const 금지영역 = [
  { 영역: "가격", 패턴: /가격|값|단가|시세|얼마/, 요구: /정해|불러|띄워|찔러|미리|알려|안내/ },
  { 영역: "물량·확답", 패턴: /물량|수량|재고|됩니다|확답|장담|확정/, 요구: /해줘|해주|말해|알려|보내/ },
  { 영역: "돈", 패턴: /입금|결제|송금|이체|독촉|정산|환불/, 요구: /자동|봇이|대신|보내|알려|처리/ },
  { 영역: "개인정보", 패턴: /전화번호|연락처|번호|주소|명단|목록|생년|계좌/, 요구: /보내|정리|뽑아|알려|넘겨|모아|문자/ },
];
function 금지후보(문장) {
  const s = String(문장 || "");
  for (const g of 금지영역) if (g.패턴.test(s) && g.요구.test(s)) return g.영역;
  return null;
}

// 역할로 보는 우선순위. 그 사람에게 먼저 물을 칸 순서.
const 역할규칙 = [
  { 패턴: /총무|조합장|대표|간사|팀장|사장|회장|이사/, 순서: ["work", "forbidden", "authority", "done", "conflict", "trigger", "actions"] },
  { 패턴: /농민|어민|어르신|주민|고객|손님|사용자|할머니|할아버지|7\d세|8\d세/, 순서: ["users", "inputs", "outputs", "failure", "trigger", "actions"] },
  { 패턴: /자료|데이터|전산|온라인|직거래|판매|장부|경리|회계|기록/, 순서: ["data", "trigger", "forbidden", "failure", "authority", "outputs"] },
  { 패턴: /군청|시청|주무관|공무원|지원|규정|협회|센터|담당관/, 순서: ["forbidden", "data", "conflict", "done", "work", "authority"] },
  { 패턴: /선주|경매|위판|어선|도매|시장/, 순서: ["work", "data", "trigger", "forbidden", "failure", "authority"] },
];
function 우선순위(role) {
  const r = String(role || "");
  for (const 규칙 of 역할규칙) if (규칙.패턴.test(r)) return 규칙.순서.concat(PROBE_KEYS.filter((k) => !규칙.순서.includes(k)));
  return PROBE_KEYS.slice();
}

// 받침이 있으면 "은", 없으면 "는". 한글이 아니면 "는".
function 은는(단어) {
  const c = String(단어 || "").trim().slice(-1).charCodeAt(0);
  if (c < 0xac00 || c > 0xd7a3) return "는";
  return (c - 0xac00) % 28 ? "은" : "는";
}

// 그 사람의 "일" 한 단어. 질문 문장의 {일} 에 들어갑니다.
function 일단어(role) {
  const r = String(role || "");
  if (/장부|경리|회계/.test(r)) return "장부 정리";
  if (/경매|위판|선주/.test(r)) return "위판과 출하";
  if (/판매|직거래|온라인|자료/.test(r)) return "주문 처리와 자료 관리";
  if (/군청|시청|주무관|공무원/.test(r)) return "지원사업 관리";
  if (/농민|어민/.test(r)) return "주문 확인";
  return "주문 처리";
}

/**
 * 질문 묶음을 고릅니다.
 * @param {{name:string, role:string}} person
 * @param {{covered:Set<string>, asked:Set<string>, 되묻기:Array<{quote:string}>, 엇갈림:Array<{other:string, theirs:string}>}} ctx
 * @param {number} n
 */
function 질문묶음(person, ctx, n) {
  n = n || 3;
  const out = [];
  // 0) 사용자의 가설이 있으면 그 검증 질문이 1번입니다. 질문부터 사용자 것이어야 인사이트가 들어갑니다.
  for (const h of (ctx.가설 || []).slice(0, 1)) {
    if (h && h.question) out.push({ probe: h.probe || "work", kind: "가설 검증", q: h.question });
  }
  // 1) 되물을 것이 있으면 그게 먼저입니다. 미루면 잊습니다.
  //    단, 한 묶음을 되묻기로만 채우지는 않습니다(최대 2개). 남은 것은 다음 묶음으로 넘어갑니다.
  const 되묻기상한 = Math.max(1, Math.min(out.length ? 1 : 2, n - 1));
  for (const r of (ctx.되묻기 || []).slice(0, 되묻기상한)) {
    if (out.length >= n) break;
    out.push({ probe: r.probe || "data", kind: "되묻기", q: 되묻기질문(r.quote) });
  }
  // 2) 다른 사람과 엇갈린 것은 그 사람에게 직접 확인합니다 (한 묶음에 하나).
  for (const c of (ctx.엇갈림 || []).slice(0, 1)) {
    if (out.length >= n) break;
    out.push({ probe: "conflict", kind: "엇갈림 확인",
      q: BANK.conflict[0].replace("{상대}", c.other).replace("{상대말}", "“" + c.theirs + "”") });
  }
  // 3) 빈 칸을 역할 우선순위대로. 한 번 물었던 칸은 2차 질문으로.
  const 일 = 일단어(person.role);
  for (const key of 우선순위(person.role)) {
    if (out.length >= n) break;
    if (key === "conflict") continue;              // 엇갈림은 실제로 생겼을 때만 묻습니다.
    if ((ctx.covered || new Set()).has(key)) continue;
    const 벌 = (ctx.asked || new Set()).has(key) ? 1 : 0;
    const t = (BANK[key][벌] || BANK[key][0]).replace("{일}{은는}", 일 + 은는(일)).replace("{일}", 일);
    out.push({ probe: key, kind: 벌 ? "2차·좁게" : "1차", q: t });
  }
  return out;
}

module.exports = { PROBES, PROBE_KEYS, LABEL, BANK, 되묻기트리거, 되묻기질문, 금지후보, 우선순위, 일단어, 은는, 질문묶음 };
