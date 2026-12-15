"use strict";
// 한 화면 대시보드. 상태(JSON) → HTML 한 장. 외부 자원 없음(대회장 네트워크를 믿지 않습니다).
// 위에서부터: 시계·숫자 넷 → 사람×12칸 격자 → 지금 물을 질문 → 되물을 것·엇갈림·금지 후보 → 사람별 노트.
const { PROBES, LABEL } = require("./questions");

const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const CSS = `
:root{--bg:#F4F6F8;--surface:#fff;--fg:#1B2431;--muted:#5C6773;--line:#D9DFE5;--accent:#1F6F8B;--accent-soft:#E1EFF4;
--good:#2E7D4F;--good-soft:#E3F2E8;--warn:#9A6A12;--warn-soft:#FBF0D6;--bad:#B3362E;--bad-soft:#F9E3E0;--purple:#6B4FA3;--purple-soft:#ECE6F6;
--mono:ui-monospace,SFMono-Regular,Menlo,"Apple SD Gothic Neo",monospace;--body:"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#0F1620;--surface:#171F2B;--fg:#E6EBF0;--muted:#9AA7B4;--line:#2A3542;--accent:#6FB6D0;--accent-soft:#15303B;
--good:#6CC08B;--good-soft:#163123;--warn:#E0B65A;--warn-soft:#3A2E12;--bad:#F08A80;--bad-soft:#3F1F1C;--purple:#B59BE6;--purple-soft:#2B2340;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--body);font-size:14px;line-height:1.55;padding:20px max(16px,env(safe-area-inset-left)) 48px max(16px,env(safe-area-inset-right))}
.wrap{max-width:1100px;margin:0 auto;display:flex;flex-direction:column;gap:20px}
h1{font-size:22px;margin:0}h2{font-size:15px;margin:0;color:var(--muted);font-weight:600;letter-spacing:.02em}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.clock{font-family:var(--mono);font-size:34px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1}
.clock.red{color:var(--bad)}.sub{color:var(--muted);font-size:12.5px;font-family:var(--mono)}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.num{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.num b{display:block;font-size:26px;font-family:var(--mono);font-variant-numeric:tabular-nums;line-height:1.1}
.num span{color:var(--muted);font-size:12.5px}
.num.warn b{color:var(--warn)}.num.bad b{color:var(--bad)}.num.good b{color:var(--good)}
.gridwrap{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;min-width:760px}
th,td{padding:6px 6px;border-bottom:1px solid var(--line);text-align:center;font-size:12.5px}
th{font-weight:600;color:var(--muted);font-size:11.5px;white-space:nowrap}
td.who{text-align:left;white-space:nowrap;font-weight:600}td.who small{display:block;font-weight:400;color:var(--muted);font-size:11px}
.cell{display:inline-block;min-width:34px;padding:3px 6px;border-radius:6px;font-family:var(--mono);font-size:12px}
.c0{background:var(--bg);color:var(--muted);border:1px dashed var(--line)}
.c1{background:var(--good-soft);color:var(--good)}
.cq{background:var(--warn-soft);color:var(--warn);font-weight:700}
.cx{background:var(--bad-soft);color:var(--bad);font-weight:700}
.cf{background:var(--purple-soft);color:var(--purple);font-weight:700}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);padding:8px 12px}
.legend .cell{min-width:0}
.two{display:grid;grid-template-columns:1.2fr 1fr;gap:16px}@media(max-width:820px){.two{grid-template-columns:1fr}}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 16px;display:flex;flex-direction:column;gap:10px;min-width:0}
.card.now{border-color:var(--accent);box-shadow:0 0 0 2px var(--accent-soft)}
.qs{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:6px}
.qs li{padding:8px 10px;border-radius:8px;background:var(--bg);border:1px solid var(--line);font-size:13.5px}
.qs li .k{font-family:var(--mono);font-size:11px;color:var(--accent);display:block}
.qs li.ask .k{color:var(--warn)}.qs li.cf .k{color:var(--purple)}
pre{margin:0;white-space:pre-wrap;word-break:keep-all;font-family:var(--body);font-size:13px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.flags{display:flex;flex-direction:column;gap:6px}
.flag{display:grid;grid-template-columns:70px 1fr;gap:8px;padding:7px 10px;border-radius:8px;border:1px solid var(--line);font-size:13px;background:var(--bg)}
.flag .t{font-family:var(--mono);font-size:11.5px;font-weight:700}
.flag.q .t{color:var(--warn)}.flag.x .t{color:var(--bad)}.flag.f .t{color:var(--purple)}
.flag small{color:var(--muted)}
.notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.notes ul{margin:0;padding-left:1.1em;font-size:13px}.notes li{margin:2px 0}.notes .p{color:var(--muted);font-family:var(--mono);font-size:11px}
footer{color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:12px}
.empty{color:var(--muted);font-size:13px}
`;

function cellOf(notes) {
  if (!notes.length) return { cls: "c0", mark: "·", title: "아직 안 물음" };
  const open = notes.filter((n) => n.flag && !n.resolved);
  const title = notes.map((n) => (n.flag && !n.resolved ? "[" + n.flag + "] " : "") + n.text).join("\n");
  if (open.some((n) => n.flag === "엇갈림")) return { cls: "cx", mark: "!", title };
  if (open.some((n) => n.flag === "금지후보")) return { cls: "cf", mark: "✕", title };
  if (open.some((n) => n.flag === "되묻기")) return { cls: "cq", mark: "?", title };
  return { cls: "c1", mark: String(notes.length), title };
}

function render(state, derived) {
  const d = derived;
  const started = state.startedAt ? new Date(state.startedAt).getTime() : null;
  const limitMs = (state.minutes || 60) * 60000;
  const people = state.people || [];
  const notes = (state.notes || []).filter((n) => !n.deleted);

  const rows = people.map((p) => {
    const cells = PROBES.map((pr) => {
      const c = cellOf(notes.filter((n) => n.who === p.name && n.probe === pr.key));
      return '<td><span class="cell ' + c.cls + '" title="' + esc(c.title) + '">' + c.mark + "</span></td>";
    }).join("");
    const filled = PROBES.filter((pr) => notes.some((n) => n.who === p.name && n.probe === pr.key)).length;
    return '<tr><td class="who">' + esc(p.name) + "<small>" + esc(p.role || "") + "</small></td>" + cells +
      '<td class="cell c1" style="border:0;background:transparent;color:var(--muted)">' + filled + "/12</td></tr>";
  }).join("");

  const nextBlocks = d.next.map((nx, i) =>
    '<div class="card' + (i === 0 ? " now" : "") + '"><h2>' + (i === 0 ? "지금 물을 사람 · " : "") + esc(nx.who) +
    ' <span class="sub">' + esc(nx.role || "") + "</span></h2>" +
    '<ul class="qs">' + nx.qs.map((q) => '<li class="' + (q.kind === "되묻기" || q.kind === "엇갈림 확인" ? "ask" : "") + '"><span class="k">' + esc(q.kind) + " · " + esc(LABEL[q.probe] || q.probe) + "</span>" + esc(q.q) + "</li>").join("") + "</ul>" +
    "<pre>" + esc(nx.qs.map((q, j) => (j + 1) + ". " + q.q).join("\n")) + "</pre></div>").join("");

  const flagRows = d.flags.map((f) =>
    '<div class="flag ' + (f.flag === "엇갈림" ? "x" : f.flag === "금지후보" ? "f" : "q") + '"><span class="t">' + esc(f.flag) + "</span><span><b>" + esc(f.who) + "</b> · " + esc(LABEL[f.probe] || f.probe) + " — " + esc(f.text) +
    (f.quote ? ' <small>(“' + esc(f.quote) + '”)</small>' : "") + (f.with ? ' <small>↔ ' + esc(f.with) + "</small>" : "") + "</span></div>").join("");

  const noteCards = people.map((p) => {
    const mine = notes.filter((n) => n.who === p.name);
    return '<div class="card"><h2>' + esc(p.name) + " · " + mine.length + "건</h2>" +
      (mine.length ? "<ul>" + mine.map((n) => "<li>" + (n.flag && !n.resolved ? "<b>[" + esc(n.flag) + "]</b> " : "") + esc(n.text) + ' <span class="p">' + esc(LABEL[n.probe] || n.probe) + "</span></li>").join("") + "</ul>" :
        '<p class="empty">아직 없음</p>') + "</div>";
  }).join("");

  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>인터뷰 대시보드</title><style>${CSS}</style></head><body><div class="wrap">
<div class="top"><div><h1>인터뷰 대시보드</h1><div class="sub">${esc(state.title || "")} · 갱신 ${esc(new Date().toLocaleTimeString("ko-KR", { hour12: false }))}</div></div>
<div style="text-align:right"><div class="clock" id="clock" data-start="${started || ""}" data-limit="${limitMs}">--:--</div><div class="sub">남은 시간 (${state.minutes || 60}분 기준)</div></div></div>
<div class="nums">
<div class="num ${d.coverage.filled === d.coverage.total ? "good" : ""}"><b>${d.coverage.filled} / ${d.coverage.total}</b><span>채운 칸 (사람 ${people.length} × 12)</span></div>
<div class="num ${d.counts.되묻기 ? "warn" : ""}"><b>${d.counts.되묻기}</b><span>되물을 것</span></div>
<div class="num ${d.counts.엇갈림 ? "bad" : ""}"><b>${d.counts.엇갈림}</b><span>엇갈림 (정리 안 됨)</span></div>
<div class="num ${d.counts.금지후보 ? "bad" : ""}"><b>${d.counts.금지후보}</b><span>해달라지만 하면 안 되는 것</span></div>
<div class="num"><b>${notes.length}</b><span>노트 전체</span></div>
</div>
<div class="gridwrap"><table><thead><tr><th style="text-align:left">사람</th>${PROBES.map((p) => "<th>" + esc(p.label) + "</th>").join("")}<th>채움</th></tr></thead><tbody>${rows}</tbody></table>
<div class="legend"><span class="cell c0">·</span> 안 물음 <span class="cell c1">2</span> 채움(건수) <span class="cell cq">?</span> 되물을 것 <span class="cell cx">!</span> 엇갈림 <span class="cell cf">✕</span> 금지 후보 — 칸에 마우스를 올리면 내용</div></div>
<div class="two"><div style="display:flex;flex-direction:column;gap:12px"><h2>다음 질문 (붙여넣기용 — 아래 상자를 그대로 복사)</h2>${nextBlocks || '<p class="empty">사람을 먼저 등록하세요.</p>'}</div>
<div style="display:flex;flex-direction:column;gap:12px"><h2>처리할 것</h2><div class="flags">${flagRows || '<p class="empty">없음</p>'}</div></div></div>
<div class="two"><div class="card"><h2>가설 (당신이 세운 것)</h2>${(state.hypotheses || []).length ? '<ul class="qs">' + state.hypotheses.map((h) => '<li>' + '<span class="k">' + esc(h.who) + ' · ' + (h.result ? esc(h.result) : '미확인') + '</span>' + esc(h.text) + (h.question ? '<br><span style="color:var(--muted);font-size:12.5px">검증 질문: ' + esc(h.question) + '</span>' : '') + (h.note ? '<br><span style="font-size:12.5px">' + esc(h.note) + '</span>' : '') + '</li>').join('') + '</ul>' : '<p class="empty">아직 없음 — 사람을 만나기 전 한 줄</p>'}</div>
<div class="card"><h2>결정 카드</h2>${(state.decisions || []).length ? '<ul class="qs">' + state.decisions.map((d) => '<li class="' + (d.choice ? '' : 'ask') + '"><span class="k">' + esc(d.id) + ' · ' + (d.choice ? '결정' : '미결') + '</span>' + esc(d.question) + '<br><span style="font-size:12.5px;color:var(--muted)">' + d.options.map((o) => (d.choice === o.key ? '<b>' : '') + esc(o.key) + '. ' + esc(o.label) + (d.choice === o.key ? '</b>' : '')).join(' · ') + '</span>' + (d.reason ? '<br><span style="font-size:12.5px">이유: ' + esc(d.reason) + '</span>' : '') + '</li>').join('') + '</ul>' : '<p class="empty">아직 없음</p>'}</div></div>
<h2>사람별 노트</h2><div class="notes">${noteCards}</div>
<footer>갱신: <code>node ~/.claude/skills/ax-interview/scripts/notes.js render</code> (답을 붙여 넣으면 조수가 자동으로 합니다). 상태 파일: ${esc(d.stateFile)}</footer>
</div>
<script>(function(){var el=document.getElementById("clock");var s=Number(el.dataset.start),lim=Number(el.dataset.limit);if(!s){el.textContent="--:--";return}
function tick(){var left=s+lim-Date.now();if(left<=0){el.textContent="00:00";el.className="clock red";return}var m=Math.floor(left/60000),sec=Math.floor(left%60000/1000);el.textContent=String(m).padStart(2,"0")+":"+String(sec).padStart(2,"0");if(left<10*60000)el.className="clock red"}tick();setInterval(tick,1000)})();</script>
</body></html>`;
}

module.exports = { render };
