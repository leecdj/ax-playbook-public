"use strict";
// node ~/.claude/skills/decision-brief/scripts/selftest.js
const path = require("node:path");
const { render } = require("./brief");
const spec = require(path.join(__dirname, "..", "templates", "spec.example.json"));
let pass = 0, fail = 0;
const ck = (n, ok, d) => { if (ok) { pass++; console.log("  ✔ " + n); } else { fail++; console.log("  ✘ " + n + (d ? " — " + d : "")); } };
const html = render(spec);
ck("title 과 style 로 시작", html.startsWith("<title>") && html.includes("<style>"));
ck("결정·선택지가 들어감", html.includes("점심을 어디서 먹을까") && html.includes("A. 구내식당") && html.includes("B. 밖에서"));
ck("예시(이렇게 됩니다)·위험·추천 이유", html.includes("이렇게 됩니다") && html.includes("위험: 메뉴가") && html.includes("추천 이유"));
ck("결과 4축 점", html.includes("●○○") && html.includes("●●●"));
ck("결정 후 일어나는 일", html.includes("결정하면 바로 일어나는 일"));
ck("선택 버튼이 db 에 저장", html.includes('db.doc("decisions/"') && html.includes("claude.use(\"db\")"));
ck("외부 자원 없음", !/https?:\/\//.test(html));
ck("요약 복사 상자", html.includes('id="copy"') && html.includes("D1-?"));
// 그림 없는 스펙은 예전 모양 그대로(질문하기 칸만 더해짐)
ck("그림 없으면 예전 모양(vopts 없음)", !html.includes('class="opts vopts"') && html.includes('<div class="opts"><div class="opt rec"'));
ck("질문하기 칸과 보내는 글 꼴", html.includes('<div class="ask" data-d="D1">') && html.includes('"결정판 " + id + " 질문: " + q') && html.includes("cm.sendToClaude"));
ck("질문하기는 sendToClaude 가 없으면 칸을 감춤", html.includes('typeof c.sendToClaude !== "function"') && html.includes('.ask.off .ask-row'));
ck("질문하기 끄기(ask:false)", !render(Object.assign({}, spec, { ask: false })).includes('<div class="ask"'));
// 그림 카드
const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"><rect width="40" height="20" fill="#ccc"/></svg>';
const vis = JSON.parse(JSON.stringify(spec));
const d1 = vis.decisions[0];
d1.picture = { items: [{ svg: SVG, label: "지금" }, { svg: SVG, label: "바꾼 뒤" }], alt: "나란히 <그림>", caption: "① 여기가 바뀝니다" };
d1.options[0].picture = { svg: SVG, alt: "A 그림", caption: "A 를 고르면" };
d1.options[0].line = "가깝고 빠른 한 줄";
d1.options[0].reason_line = "회의가 1시라서";
const vh = render(vis);
ck("그림 카드: 큰 그림 · 나란히 이름표 · 캡션", vh.includes('<figure class="pic pic-main">') && vh.includes('<span class="pl">지금</span>') && vh.includes("① 여기가 바뀝니다"));
ck("그림은 data URI 로(밖 주소 없음)", vh.includes('src="data:image/svg+xml;base64,') && !/https?:\/\/(?!www\.w3\.org)/.test(vh));
ck("alt 글은 이스케이프", vh.includes('alt="나란히 &lt;그림&gt;"'));
ck("추천 띠에 까닭 한 줄", vh.includes('<p class="recbar"><b>추천 A. 구내식당</b><span>회의가 1시라서</span></p>'));
ck("선택지: 한 줄이 앞, 나머지는 접힘", vh.includes('<p class="line">가깝고 빠른 한 줄</p>') && vh.includes('<details class="more"><summary>자세히') && vh.includes("위험: 메뉴가"));
ck("그림 없는 선택지는 nopic", vh.includes('class="opt nopic"'));
ck("결정판 add.py 가 읽는 줄 모양 그대로", /<div class="opt rec"[^>]*>\s*<div class="lab"><b>A\. 구내식당<\/b>/.test(vh) && vh.includes('<section class="d" id="D1">'));
ck("카드 안에 section 이 겹치지 않음", (vh.match(/<section class="d"/g) || []).length === (vh.match(/<\/section>/g) || []).length - 1);
ck("v2 블록 둘(style · script)", vh.includes('<style data-brief="v2">') && vh.includes('<script data-brief="v2">'));
let threw = false; try { render({ decisions: [{ id: "D9", question: "q", picture: { src: "없는그림.png" }, options: [] }] }); } catch (e) { threw = /그림 파일이 없습니다/.test(e.message); }
ck("없는 그림 파일은 멈춤", threw);
console.log("\n" + (fail ? "✘ " : "✔ ") + pass + "/" + (pass + fail) + " 통과\n");
process.exit(fail ? 1 : 0);
