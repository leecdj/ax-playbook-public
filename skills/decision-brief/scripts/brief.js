#!/usr/bin/env node
"use strict";
// 결정 브리프 생성기.  node brief.js <spec.json> <out.html>
//
// 스펙(JSON) 하나를 컨설팅식 결정 페이지(HTML 한 장)로 바꿉니다.
// 결정마다: 질문 → 왜 지금 → 선택지(한 줄·예시·결과 4축·위험·되돌림) → 추천과 이유 → 결정하면 일어나는 일.
// 선택 버튼은 아티팩트 db(decisions/<id>)에 저장되고, db 가 없으면 복사용 문장으로 떨어집니다.
// 외부 자원 0. Artifact 도구가 <!doctype> 과 head 를 붙이므로 <title> 과 <style> 로 시작합니다.
//
// 그림 칸(있으면 그림 먼저 보이는 카드, 없으면 예전 모양 그대로):
//   결정.picture  · 선택지.picture  = { src | svg | items:[{src|svg, label}], alt, caption }
//     src  : 그림 파일 경로(스펙 파일 폴더 또는 spec.base 기준) — data URI 로 페이지에 넣는다. 한 장 150KB 안팎으로 줄여 둘 것
//     svg  : 인라인 SVG 글(data URI 로 넣는다)        items : 나란히 놓을 그림 여럿(label 은 그림 위 이름표)
//   선택지.line        : 카드 첫눈에 보이는 한 줄(없으면 summary)
//   선택지.reason_line : 추천 띠에 보이는 까닭 한 줄(없으면 reason)
//   나머지(예시 장면 · 효과 4축 · 위험 · 왜 지금 · 결정하면 일어나는 일 · 틀렸으면 보일 신호)는 접어 둔다.
// 질문하기: 결정마다 아래에 묻기 칸(spec.ask === false 또는 결정.ask === false 면 뺌). 보내기는 comments.sendToClaude 로
//   "결정판 Dn 질문: …" 을 그 카드 자리에 댓글로 남기고 Claude 세션에 보낸다. 답은 그 댓글 타래에 달린다.

const fs = require("node:fs");
const path = require("node:path");

const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const dots = (n, max) => { n = Math.max(0, Math.min(max || 3, Number(n) || 0)); return "●".repeat(n) + "○".repeat((max || 3) - n); };

// 결과 4축. 값은 0~3 숫자(점으로 그림) + 짧은 설명.  방향: 시간은 적을수록, 효과는 많을수록 좋음 — 그래서 라벨에 적어둠.
const 축 = [
  { key: "time", label: "시간", hint: "● 많을수록 오래 걸림" },
  { key: "score", label: "점수에 미치는 힘", hint: "● 많을수록 큼" },
  { key: "risk", label: "위험", hint: "● 많을수록 위험" },
  { key: "undo", label: "되돌리기", hint: "● 많을수록 쉬움" },
];

const CSS = `
:root{--bg:#F3F5F7;--surface:#fff;--fg:#1B2431;--muted:#5C6773;--line:#D9DFE5;--accent:#1F6F8B;--accent-soft:#E1EFF4;--ok:#2E7D4F;--ok-soft:#E3F2E8;--warn:#9A6A12;--warn-soft:#FBF0D6;--bad:#B3362E;--bad-soft:#F9E3E0;
--body:"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0F1620;--surface:#171F2B;--fg:#E6EBF0;--muted:#9AA7B4;--line:#2A3542;--accent:#6FB6D0;--accent-soft:#15303B;--ok:#6CC08B;--ok-soft:#163123;--warn:#E0B65A;--warn-soft:#3A2E12;--bad:#F08A80;--bad-soft:#3F1F1C;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0F1620;--surface:#171F2B;--fg:#E6EBF0;--muted:#9AA7B4;--line:#2A3542;--accent:#6FB6D0;--accent-soft:#15303B;--ok:#6CC08B;--ok-soft:#163123;--warn:#E0B65A;--warn-soft:#3A2E12;--bad:#F08A80;--bad-soft:#3F1F1C;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--body);font-size:15.5px;line-height:1.65;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:28px 64px}
.wrap{max-width:920px;margin:0 auto;display:flex;flex-direction:column;gap:28px}
h1{font-size:27px;margin:0;line-height:1.3;text-wrap:balance}h2{font-size:20px;margin:0;line-height:1.35}h3{font-size:16px;margin:0}
p{margin:0}.muted{color:var(--muted)}
.intro{font-size:16px;max-width:66ch}
.bar{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px;display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:14px}
.bar b{font-family:var(--mono)}
.bar .chip{font-family:var(--mono);font-size:12.5px;padding:2px 9px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.bar .chip.on{background:var(--ok-soft);color:var(--ok);border-color:var(--ok)}
.legend{font-size:12.5px;color:var(--muted);display:flex;gap:12px;flex-wrap:wrap}
.d{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:18px 20px;display:flex;flex-direction:column;gap:14px}
.d .head{display:flex;flex-direction:column;gap:6px}
.d .id{font-family:var(--mono);font-size:13px;color:var(--accent);font-weight:700}
.why{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;font-size:14.5px;background:var(--bg);border-radius:10px;padding:10px 14px}
.why dt{color:var(--muted);font-family:var(--mono);font-size:12.5px;white-space:nowrap}.why dd{margin:0}
.opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.opt{border:1px solid var(--line);border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:10px;background:var(--bg);min-width:0;position:relative}
.opt.rec{border-color:var(--ok);box-shadow:0 0 0 2px var(--ok-soft)}
.opt.chosen{border-color:var(--accent);box-shadow:0 0 0 2px var(--accent-soft);background:var(--accent-soft)}
.opt .lab{display:flex;justify-content:space-between;gap:8px;align-items:baseline}
.opt .lab b{font-size:16px}
.opt .rec-tag{font-family:var(--mono);font-size:11px;color:var(--ok);font-weight:700;white-space:nowrap}
.opt .sum{font-size:14px}
.ex{border-left:3px solid var(--accent);padding:6px 10px;font-size:13.5px;background:var(--surface);border-radius:0 8px 8px 0}
.ex .k{font-family:var(--mono);font-size:11px;color:var(--accent);display:block;margin-bottom:2px}
.fx{display:grid;grid-template-columns:auto auto 1fr;gap:3px 8px;font-size:12.5px;align-items:baseline}
.fx .k{color:var(--muted)}.fx .v{font-family:var(--mono);letter-spacing:1px;color:var(--accent)}
.fx.risk .v{color:var(--bad)}
.risk{font-size:13px;color:var(--bad)}
.reason{font-size:13px;color:var(--ok)}
.choose{margin-top:auto;font:inherit;font-size:14px;font-weight:600;padding:9px 12px;border-radius:8px;border:1px solid var(--accent);background:var(--surface);color:var(--accent);cursor:pointer}
.choose:hover{background:var(--accent);color:var(--surface)}
.opt.chosen .choose{background:var(--accent);color:var(--surface)}
.choose:disabled{opacity:.5;cursor:default}
.after{font-size:14px;display:flex;flex-direction:column;gap:4px}
.after ol{margin:0;padding-left:1.3em}
.after li{margin:2px 0}
.summary{background:var(--surface);border:1px solid var(--accent);border-radius:14px;padding:16px 18px;display:flex;flex-direction:column;gap:10px}
.summary pre{margin:0;font-family:var(--mono);font-size:14px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px 12px;white-space:pre-wrap}
.summary .st{font-size:13px;color:var(--muted)}
.chosen-line{font-size:14px}
`;

// 그림 카드 · 질문하기 · 크게 보기. 결정판(add.py)이 이 블록만 따로 옮겨 붙이도록 data-brief="v2" 로 감싼다.
const CSS_V2 = `
.story{background:var(--accent-soft);border-left:4px solid var(--accent);border-radius:10px;padding:12px 16px;display:flex;flex-direction:column;gap:6px;font-size:16px;line-height:1.7}
.story .k,.flow .k{font-size:12.5px;font-weight:700;letter-spacing:.04em;color:var(--accent)}
.flow{display:flex;flex-direction:column;gap:4px;font-size:14.5px;line-height:1.6}
.flow ol{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:3px}
.pic{margin:0;display:flex;flex-direction:column;gap:6px;min-width:0}
.pic .pics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:10px}
.pic .pi{display:flex;flex-direction:column;gap:4px;min-width:0;margin:0}
.pic .pl{font-size:13.5px;font-weight:700;color:var(--fg)}
.pic img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:8px;background:#fff;cursor:zoom-in}
.pic figcaption{font-size:14px;color:var(--muted);line-height:1.55}
.pic-main figcaption{font-size:14.5px;color:var(--fg)}
.zhint{font-size:12px;color:var(--muted)}
.recbar{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;background:var(--ok-soft);border:1px solid var(--ok);border-radius:10px;padding:10px 14px;font-size:15px}
.recbar b{color:var(--ok);font-size:15.5px;white-space:nowrap}
.opts.vopts{display:flex;flex-direction:column;gap:12px}
.vopts .opt{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);grid-template-areas:"pic lab" "pic line" "pic more" "pic btn";grid-template-rows:auto auto 1fr auto;gap:8px 16px;align-items:start}
.vopts .opt.nopic{grid-template-columns:minmax(0,1fr);grid-template-areas:"lab" "line" "more" "btn"}
.vopts .opt>.lab{grid-area:lab}.vopts .opt>.pic{grid-area:pic}.vopts .opt>.line{grid-area:line}.vopts .opt>.more{grid-area:more}.vopts .opt>.choose{grid-area:btn;margin-top:0}
.vopts .opt .lab b{font-size:17px}
.vopts .line{font-size:15.5px;margin:0}
details.more{font-size:14px;min-width:0}
details.more>summary{cursor:pointer;color:var(--accent);font-weight:600;font-size:14px;padding:4px 0;list-style-position:inside}
details.more[open]>summary{margin-bottom:8px}
details.more>div{display:flex;flex-direction:column;gap:10px}
.dmore{border-top:1px solid var(--line);padding-top:10px}
.ask{border-top:1px dashed var(--line);padding-top:12px;display:flex;flex-direction:column;gap:6px}
.ask label{font-weight:700;font-size:15px}
.ask-row{display:flex;gap:8px;align-items:stretch}
.ask textarea{flex:1;min-width:0;font:inherit;font-size:15.5px;line-height:1.5;padding:9px 11px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--fg);resize:vertical;min-height:48px}
.ask textarea:focus-visible{outline:2px solid var(--accent);outline-offset:0}
.ask-send{font:inherit;font-size:15px;font-weight:700;padding:0 18px;min-height:48px;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:var(--surface);cursor:pointer;white-space:nowrap}
.ask-send:disabled{opacity:.55;cursor:default}
.ask-st{font-size:14px;color:var(--accent);min-height:1.2em;margin:0}
.ask-st.bad{color:var(--bad)}
.ask-off{font-size:14px;color:var(--muted);margin:0}
.ask.off .ask-row,.ask.off .ask-st{display:none}
.zoom{position:fixed;inset:0;z-index:2147482000;background:rgba(10,14,20,.9);overflow:auto;padding:64px 16px 24px;overscroll-behavior:contain}
.zoom img{display:block;max-width:none;height:auto;margin:0 auto;background:#fff;border-radius:6px}
.zoom button{position:fixed;top:12px;right:max(12px,env(safe-area-inset-right,0px));font:inherit;font-size:15px;font-weight:700;padding:8px 18px;min-height:44px;border-radius:999px;border:0;background:#fff;color:#1B2431;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.3)}
.zoom p{color:#E6EBF0;font-size:15px;max-width:900px;margin:12px auto 0}
@media (max-width:640px){.vopts .opt{grid-template-columns:minmax(0,1fr);grid-template-areas:"lab" "pic" "line" "more" "btn";grid-template-rows:none}.ask-row{flex-direction:column}.ask-send{min-height:46px}}
`;

// 그림 하나 → <img> 의 src(data URI). 경로는 base 기준. 파일이 없으면 멈춘다(그림 없이 조용히 나가지 않게).
const MIME = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml" };
const WARN_BYTES = 200 * 1024;
function dataURI(p, base) {
  if (p.svg) return "data:image/svg+xml;base64," + Buffer.from(String(p.svg), "utf8").toString("base64");
  const src = String(p.src || "");
  if (src.startsWith("data:")) return src;
  const file = path.resolve(base || ".", src);
  const mime = MIME[path.extname(file).toLowerCase()];
  if (!mime) throw new Error("그림 꼴을 모릅니다(png · jpg · gif · webp · svg): " + src);
  if (!fs.existsSync(file)) throw new Error("그림 파일이 없습니다: " + file);
  const buf = fs.readFileSync(file);
  if (buf.length > WARN_BYTES) console.error("그림이 큽니다(" + Math.round(buf.length / 1024) + "KB, 150KB 안팎으로 줄이세요): " + src);
  return "data:" + mime + ";base64," + buf.toString("base64");
}
function pictureHTML(p, base, cls) {
  if (!p) return "";
  const items = Array.isArray(p.items) && p.items.length ? p.items : [p];
  const one = (it) => `<img src="${dataURI(it, base)}" alt="${esc(it.alt || p.alt || it.label || "")}" decoding="async">`;
  const body = items.length > 1 || items[0].label
    ? `<div class="pics">${items.map((it) => `<figure class="pi">${it.label ? `<span class="pl">${esc(it.label)}</span>` : ""}${one(it)}</figure>`).join("")}</div>`
    : one(items[0]);
  return `<figure class="pic${cls ? " " + cls : ""}">${body}${p.caption ? `<figcaption>${esc(p.caption)}</figcaption>` : ""}</figure>`;
}
const hasPictures = (d) => !!(d.picture || (d.options || []).some((o) => o.picture));

function askHTML(d, spec) {
  if ((spec && spec.ask === false) || d.ask === false) return "";
  const id = esc(d.id);
  return `<div class="ask" data-d="${id}"><label for="ask-${id}">이 결정에서 모르는 것 묻기</label><div class="ask-row"><textarea id="ask-${id}" rows="2" maxlength="1200" placeholder="${esc(d.ask_hint || "예: 이 말이 무슨 뜻인가요? 고르면 무엇이 달라지나요?")}"></textarea><button type="button" class="ask-send" data-d="${id}">보내기</button></div><p class="ask-st" role="status" aria-live="polite"></p><p class="ask-off">질문 칸을 여는 중입니다.</p></div>`;
}

function fxHTML(o) {
  return 축.map((a) => {
    const v = o.effects && o.effects[a.key] != null ? o.effects[a.key] : null;
    const val = v && typeof v === "object" ? v : { n: v, text: "" };
    if (val.n == null && !val.text) return "";
    return `<span class="k">${esc(a.label)}</span><span class="v">${esc(dots(val.n))}</span><span>${esc(val.text || "")}</span>`;
  }).join("");
}

// 쉽게 말하면(카드) · 이걸 고르면 이렇게 흘러갑니다(선택지). 접지 않고 보인다(11-13 사용자: 중고등학생에게 설명하듯).
function storyHTML(d) {
  const t = Array.isArray(d.story) ? d.story : (d.story ? [d.story] : []);
  if (!t.length) return "";
  return `<div class="story"><span class="k">쉽게 말하면</span>${t.map((x) => `<p>${esc(x)}</p>`).join("")}</div>`;
}
function flowHTML(o) {
  const t = Array.isArray(o.story) ? o.story : (o.story ? [o.story] : []);
  if (!t.length) return "";
  return `<div class="flow"><span class="k">이걸 고르면 이렇게 흘러갑니다</span><ol>${t.map((x) => `<li>${esc(x)}</li>`).join("")}</ol></div>`;
}

// 그림 카드의 선택지: 이름 → 그림 → 한 줄 → (접힘) 자세히 → 이걸로 결정.  첫 두 줄은 add.py 가 읽으므로 예전 모양과 같게 둔다.
function optionVisualHTML(d, o, base) {
  const fx = fxHTML(o);
  const more = [
    o.line && o.summary && o.summary !== o.line ? `<p class="sum">${esc(o.summary)}</p>` : "",
    o.example ? `<div class="ex"><span class="k">이렇게 됩니다</span>${esc(o.example)}</div>` : "",
    fx ? `<div class="fx">${fx}</div>` : "",
    o.risk ? `<p class="risk">위험: ${esc(o.risk)}</p>` : "",
    o.reason ? `<p class="reason">추천 이유: ${esc(o.reason)}</p>` : "",
  ].join("");
  return `<div class="opt${o.recommended ? " rec" : ""}${o.picture ? "" : " nopic"}" data-d="${esc(d.id)}" data-o="${esc(o.key)}">
    <div class="lab"><b>${esc(o.key)}. ${esc(o.label)}</b>${o.recommended ? '<span class="rec-tag">추천</span>' : ""}</div>
    ${pictureHTML(o.picture, base)}
    <p class="line">${esc(o.line || o.summary || "")}</p>
    ${flowHTML(o)}
    ${more ? `<details class="more"><summary>자세히: 장면 · 효과 · 위험</summary><div>${more}</div></details>` : ""}
    <button type="button" class="choose" data-d="${esc(d.id)}" data-o="${esc(o.key)}" data-label="${esc(o.label)}">이걸로 결정</button>
  </div>`;
}

function decisionVisualHTML(d, spec, base) {
  const rec = (d.options || []).find((o) => o.recommended);
  const recLine = rec ? (rec.reason_line || rec.reason || "") : "";
  const why = [
    d.why ? `<dt>왜 지금</dt><dd>${esc(d.why)}</dd>` : "",
    d.deadline ? `<dt>기한</dt><dd>${esc(d.deadline)}</dd>` : "",
    d.constraint ? `<dt>제약</dt><dd>${esc(d.constraint)}</dd>` : "",
  ].join("");
  const more = [
    d.context ? `<p class="muted">${esc(d.context)}</p>` : "",
    why ? `<dl class="why">${why}</dl>` : "",
    d.after && d.after.length ? `<div class="after"><h3>결정하면 바로 일어나는 일</h3><ol>${d.after.map((a) => `<li>${esc(a)}</li>`).join("")}</ol></div>` : "",
    d.disproof ? `<div class="after"><h3>틀렸으면 보일 신호</h3><p>${esc(d.disproof.signal || "")}${d.disproof.check ? ` <span class="muted">가장 싼 확인: ${esc(d.disproof.check)}</span>` : ""}</p></div>` : "",
  ].join("");
  return `<section class="d" id="${esc(d.id)}">
    <div class="head"><span class="id">${esc(d.id)}</span><h2>${esc(d.question)}</h2></div>
    ${storyHTML(d)}
    ${pictureHTML(d.picture, base, "pic-main")}
    ${rec ? `<p class="recbar"><b>추천 ${esc(rec.key)}. ${esc(rec.label)}</b><span>${esc(recLine)}</span></p>` : ""}
    <div class="opts vopts">${(d.options || []).map((o) => optionVisualHTML(d, o, base)).join("")}</div>
    ${more ? `<details class="more dmore"><summary>왜 지금 · 고르면 일어나는 일 · 틀렸으면 보일 신호</summary><div>${more}</div></details>` : ""}
    ${askHTML(d, spec)}
  </section>`;
}

function optionHTML(d, o) {
  const fx = fxHTML(o);
  return `<div class="opt${o.recommended ? " rec" : ""}" data-d="${esc(d.id)}" data-o="${esc(o.key)}">
    <div class="lab"><b>${esc(o.key)}. ${esc(o.label)}</b>${o.recommended ? '<span class="rec-tag">추천</span>' : ""}</div>
    <p class="sum">${esc(o.summary || "")}</p>
    ${flowHTML(o)}
    ${o.example ? `<div class="ex"><span class="k">이렇게 됩니다</span>${esc(o.example)}</div>` : ""}
    ${fx ? `<div class="fx">${fx}</div>` : ""}
    ${o.risk ? `<p class="risk">위험: ${esc(o.risk)}</p>` : ""}
    ${o.reason ? `<p class="reason">추천 이유: ${esc(o.reason)}</p>` : ""}
    <button type="button" class="choose" data-d="${esc(d.id)}" data-o="${esc(o.key)}" data-label="${esc(o.label)}">이걸로 결정</button>
  </div>`;
}

function decisionHTML(d, spec, base) {
  if (hasPictures(d)) return decisionVisualHTML(d, spec, base);
  const why = [
    d.why ? `<dt>왜 지금</dt><dd>${esc(d.why)}</dd>` : "",
    d.deadline ? `<dt>기한</dt><dd>${esc(d.deadline)}</dd>` : "",
    d.constraint ? `<dt>제약</dt><dd>${esc(d.constraint)}</dd>` : "",
  ].join("");
  return `<section class="d" id="${esc(d.id)}">
    <div class="head"><span class="id">${esc(d.id)}</span><h2>${esc(d.question)}</h2>${d.context ? `<p class="muted">${esc(d.context)}</p>` : ""}</div>
    ${storyHTML(d)}
    ${why ? `<dl class="why">${why}</dl>` : ""}
    <div class="opts">${(d.options || []).map((o) => optionHTML(d, o)).join("")}</div>
    ${d.after && d.after.length ? `<div class="after"><h3>결정하면 바로 일어나는 일</h3><ol>${d.after.map((a) => `<li>${esc(a)}</li>`).join("")}</ol></div>` : ""}
    ${d.disproof ? `<div class="after"><h3>틀렸으면 보일 신호</h3><p>${esc(d.disproof.signal || "")}${d.disproof.check ? ` <span class="muted">가장 싼 확인: ${esc(d.disproof.check)}</span>` : ""}</p></div>` : ""}
    ${askHTML(d, spec)}
  </section>`;
}

// 질문하기 · 그림 크게 보기 · 접힌 글. 결정판에도 이 블록이 그대로 옮겨 간다(add.py). 다른 스크립트에 기대지 않는다.
const JS_V2 = `
(function(){
  var boxes = [].slice.call(document.querySelectorAll(".ask[data-d]"));
  var cm = null, threads = {};
  var CHAT = "채팅에 '결정판 Dn 질문: …'처럼 적어 주시면 답합니다.";
  function chat(id){ return CHAT.replace("Dn", id); }
  function off(msg){ boxes.forEach(function(b){ b.classList.add("off"); var o = b.querySelector(".ask-off"); o.hidden = false; o.textContent = typeof msg === "function" ? msg(b.dataset.d) : msg; }); }
  function on(){ boxes.forEach(function(b){ b.classList.remove("off"); b.querySelector(".ask-off").hidden = true; }); }
  function why(s){
    if (s === "writers_only") return function(id){ return "이 계정에서는 여기서 바로 물을 수 없습니다(편집 권한이 있는 계정만). " + chat(id); };
    if (s === "no_session") return function(id){ return "지금은 질문을 받을 세션이 꺼져 있습니다. 카드를 다시 열면 다시 봅니다. " + chat(id); };
    return function(id){ return "이 창에서는 여기서 바로 물을 수 없습니다. " + chat(id); };
  }
  async function check(){
    if (!cm) return;
    var s = "off";
    try { s = await cm.canSendToClaude(); } catch (e) { s = "off"; }
    if (s === "available") on(); else off(why(s));
  }
  if (boxes.length) {
    if (!(window.claude && window.claude.use)) off(why("off"));
    else window.claude.use("comments").then(function(c){
      if (!c || typeof c.sendToClaude !== "function" || typeof c.anchorFor !== "function") { off(why("off")); return; }
      cm = c; check();
      document.addEventListener("toggle", function(ev){ if (ev.target && ev.target.open && ev.target.querySelector && ev.target.querySelector(".ask")) check(); }, true);
    }, function(){ off(why("off")); });
  }
  function clean(t){ return String(t || "").replace(/\\r\\n?/g, "\\n").replace(/[\\u0000-\\u0008\\u000B\\u000C\\u000E-\\u001F\\u007F]/g, "").trim(); }
  var SAY = {
    consent_required: "댓글 허락 창에서 허락하셔야 보내집니다. 질문은 칸에 남겨 두었습니다.",
    forbidden: "이 보기에서는 페이지에서 댓글을 쓸 수 없게 되어 있습니다.",
    claude_unavailable: "지금은 저에게 바로 가지 않습니다(받을 세션 없음). 질문은 칸에 남겨 두었습니다.",
    rate_limited: "조금 빨리 보내셨습니다. 잠시 뒤 다시 눌러 주세요.",
    invalid: "질문이 너무 길거나 읽을 수 없는 글자가 있습니다. 줄여서 다시 보내 주세요.",
    not_found: "앞 질문 타래를 찾지 못했습니다. 한 번 더 누르면 새 타래로 보냅니다."
  };
  document.addEventListener("click", async function(ev){
    var b = ev.target.closest && ev.target.closest(".ask-send");
    if (!b) return;
    var box = b.closest(".ask"), id = box.dataset.d, ta = box.querySelector("textarea"), st = box.querySelector(".ask-st");
    var q = clean(ta.value);
    st.className = "ask-st";
    if (!q) { st.textContent = "물어볼 것을 칸에 적어 주세요."; ta.focus(); return; }
    if (!cm) { st.className = "ask-st bad"; st.textContent = "이 창에서는 보낼 수 없습니다. " + chat(id); return; }
    var text = "결정판 " + id + " 질문: " + q;
    b.disabled = true; st.textContent = "보내는 중입니다.";
    try {
      var target = threads[id] ? { threadId: threads[id], text: text } : { anchor: await cm.anchorFor(box), text: text };
      var r = await cm.sendToClaude(target);
      if (r && r.threadId) threads[id] = r.threadId;
      ta.value = "";
      st.textContent = "보냈습니다. 답은 이 카드의 댓글에 달립니다.";
    } catch (e) {
      var code = (e && e.code) || "upstream_error";
      if (code === "not_found") delete threads[id];
      st.className = "ask-st bad";
      st.textContent = (SAY[code] || ("보내지 못했습니다(" + code + "). 질문은 칸에 남겨 두었습니다. 한 번 더 눌러 보시고, 또 안 되면 " + chat(id)));
      if (code === "forbidden" || code === "not_granted" || code === "capability_disabled" || code === "capability_removed") off(function(x){ return SAY.forbidden + " " + chat(x); });
      else if (code === "claude_unavailable") st.textContent += " " + chat(id);
    } finally { b.disabled = false; }
  });
  document.addEventListener("keydown", function(ev){
    if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey) && ev.target.matches && ev.target.matches(".ask textarea")) { ev.preventDefault(); var s = ev.target.closest(".ask").querySelector(".ask-send"); if (s && !s.disabled) s.click(); }
    if (ev.key === "Escape") { var z = document.querySelector(".zoom"); if (z) z.remove(); }
  });
  // 그림을 누르면 크게(어르신 기준: 그림 속 글자를 읽을 수 있게)
  document.addEventListener("click", function(ev){
    var img = ev.target.closest && ev.target.closest(".pic img");
    var z = document.querySelector(".zoom");
    if (z && (ev.target === z || (ev.target.closest && ev.target.closest(".zoom button")))) { z.remove(); return; }
    if (!img || z) return;
    z = document.createElement("div"); z.className = "zoom"; z.setAttribute("role", "dialog"); z.setAttribute("aria-label", "그림 크게 보기");
    var close = document.createElement("button"); close.type = "button"; close.textContent = "닫기";
    var big = document.createElement("img"); big.src = img.src; big.alt = img.alt;
    var nat = img.naturalWidth || 800; big.style.width = Math.round(Math.min(nat, Math.max(window.innerWidth - 32, nat / 2))) + "px";   // 화면 폭보다 작게 줄이지 않는다(휴대폰은 옆으로 밀어 봄)
    z.appendChild(close); z.appendChild(big);
    var cap = img.closest(".pic").querySelector("figcaption"); if (cap) { var p = document.createElement("p"); p.textContent = cap.textContent; z.appendChild(p); }
    document.body.appendChild(z); close.focus();
  });
})();
`;

function render(spec, opts) {
  const ds = spec.decisions || [];
  const base = spec.base || (opts && opts.base) || process.cwd();
  const chips = ds.map((d) => `<span class="chip" id="chip-${esc(d.id)}">${esc(d.id)}</span>`).join("");
  return `<title>${esc(spec.title || "결정 브리프")}</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>${CSS}</style>
<style data-brief="v2">${CSS_V2}</style>
<div class="wrap">
<header style="display:flex;flex-direction:column;gap:8px">
  <h1>${esc(spec.title || "결정 브리프")}</h1>
  ${spec.intro ? `<p class="intro muted">${esc(spec.intro)}</p>` : ""}
  <div class="legend"><span>초록 테두리 = 추천</span><span>● 점은 상대 크기 (3점 만점)</span><span>버튼을 누르면 선택이 저장됩니다</span></div>
</header>
<div class="bar"><span>결정 <b id="count">0</b> / ${ds.length}</span>${chips}<span id="dbstate" class="muted" style="margin-left:auto;font-size:12.5px"></span></div>
${ds.map((d) => decisionHTML(d, spec, base)).join("")}
<section class="summary">
  <h3>결정 요약</h3>
  <div id="chosen" class="chosen-line muted">아직 고른 것이 없습니다.</div>
  <pre id="copy">${esc(ds.map((d) => d.id + "-?").join(", "))}</pre>
  <p class="st">${esc(spec.handoff || "버튼을 누르면 그 결정이 Claude 에게 바로 가고, Claude 는 받는 대로 움직입니다. 위 상태 줄이 '바로 가지 않음'이면 채팅의 같은 버튼을 누르세요.")}</p>
</section>
</div>
<script>
(function(){
  var DS = ${JSON.stringify(ds.map((d) => ({ id: d.id, options: (d.options || []).map((o) => ({ key: o.key, label: o.label })) })))};
  var state = {};
  var db = null, user = null, cm = null, canSend = "off";
  function paint(){
    var n = 0, parts = [], copy = [];
    DS.forEach(function(d){
      var c = state[d.id];
      var chip = document.getElementById("chip-" + d.id);
      if (chip) chip.className = "chip" + (c ? " on" : "");
      document.querySelectorAll('.opt[data-d="' + d.id + '"]').forEach(function(el){ el.classList.toggle("chosen", !!c && el.dataset.o === c.choice); });
      if (c) { n++; parts.push(d.id + " → " + c.choice + ". " + (c.label || "")); copy.push(d.id + "-" + c.choice); } else copy.push(d.id + "-?");
    });
    document.getElementById("count").textContent = n;
    document.getElementById("chosen").textContent = parts.length ? parts.join("  ·  ") : "아직 고른 것이 없습니다.";
    document.getElementById("chosen").className = "chosen-line" + (parts.length ? "" : " muted");
    document.getElementById("copy").textContent = copy.join(", ");
  }
  function local(){ try { return JSON.parse(localStorage.getItem("decisions") || "{}"); } catch (e) { return {}; } }
  function saveLocal(){ try { localStorage.setItem("decisions", JSON.stringify(state)); } catch (e) {} }
  state = local(); paint();
  document.querySelectorAll(".choose").forEach(function(b){
    b.addEventListener("click", async function(){
      var id = b.dataset.d, choice = b.dataset.o, label = b.dataset.label;
      state[id] = { choice: choice, label: label, at: new Date().toISOString() };
      paint(); saveLocal();
      b.disabled = true;
      var said = [];
      // 누르는 즉시 Claude 에게 갑니다 ("골랐어" 를 따로 말할 필요 없음). 사람의 클릭에 가장 가깝게 먼저 보냅니다.
      if (cm) {
        try { canSend = await cm.canSendToClaude(); } catch (e) { canSend = "off"; }
        if (canSend === "available") {
          try {
            var anchor = await cm.anchorFor(b.closest(".opt") || b);
            await cm.sendToClaude({ anchor: anchor, text: "결정판 " + id + " → " + choice + ". " + label });
            said.push("Claude 에게 보냄");
          } catch (e) { said.push("Claude 에게 못 보냄 — 채팅에 " + id + "-" + choice); }
        }
      }
      if (db) {
        try { await db.doc("decisions/" + id).set(state[id]); said.push("저장됨"); }
        catch (e) { said.push("저장 실패 — 아래 요약을 복사해 보내주세요"); }
      }
      b.textContent = said.join(" · ") || "골랐음";
      setTimeout(function(){ b.disabled = false; b.textContent = "이걸로 결정"; }, 2500);
    });
  });
  var st = document.getElementById("dbstate");
  if (window.claude && window.claude.use) {
    Promise.all([window.claude.use("db"), window.claude.use("user"), window.claude.use("comments")]).then(async function(r){
      db = r[0]; user = r[1]; cm = r[2];
      if (cm) { try { canSend = await cm.canSendToClaude(); } catch (e) { canSend = "off"; } }
      var live = canSend === "available" ? "누르면 Claude 에게 바로 갑니다" : "Claude 에게 바로 가지 않음 — 채팅의 같은 버튼을 누르세요";
      if (!db) { st.textContent = live + " · 저장 안 됨"; return; }
      st.textContent = live + " · 선택은 저장됩니다";
      db.collection("decisions").onSnapshot(function(snap){
        snap.docs.forEach(function(doc){ if (doc.exists) state[doc.id] = doc.data(); });
        paint(); saveLocal();
      }, function(){ st.textContent = "저장 연결 끊김 — 요약을 복사해 보내주세요"; });
    });
  } else { st.textContent = "미리보기 — 선택은 이 브라우저에만 남습니다"; }
})();
</script>
<script data-brief="v2">${JS_V2}</script>`;
}

if (require.main === module) {
  const [specPath, outPath] = process.argv.slice(2);
  if (!specPath) { console.error("사용법: node brief.js <spec.json> [out.html]"); process.exit(2); }
  const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
  const html = render(spec, { base: path.dirname(path.resolve(specPath)) });
  if (outPath) { fs.writeFileSync(outPath, html); console.log(outPath + " (" + html.length + " bytes, 결정 " + (spec.decisions || []).length + "개)"); }
  else process.stdout.write(html);
}
module.exports = { render, CSS_V2, JS_V2 };
