#!/usr/bin/env node
// 정보 맵: 인터뷰/정보맵.json 을 한 장짜리 HTML 로 그린다. "무엇을 알고 무엇을 모르는지" 한눈에. Node 표준 라이브러리만 쓴다.
//   node tools/정보맵.js [--맵 인터뷰/정보맵.json] --출력 <파일.html>
// 순서: 요약(영역 수·충분/부분/비어있음, 사람 N명 중 대화 중) → 다음에 물을 것(사람별 1개) → 사람 표 → 영역 카드.
// 다음에 물을 것: gaps 의 ask 가 그 사람인 것 중 priority 가 가장 작은 것(없으면 먼저 나온 것). ask_text 가 있으면 그 말 그대로.
// 전화·계좌 모양 숫자는 그리기 직전에 가린다. 종료: 0 그림 · 2 쓰는 법이 틀림·파일을 못 읽음/못 씀.
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');

function 인자(argv) {
  const o = { 맵: '인터뷰/정보맵.json', 출력: null };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--맵' || k === '--출력') { o[k.slice(2)] = argv[++i]; continue; }
    if (k === '-h' || k === '--help') { o.help = true; continue; }
    o.틀림 = k;
  }
  return o;
}

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// 전화(0으로 시작 2~3-3~4-4)·계좌 모양(숫자-숫자-숫자 10자리 이상) 가리기.
function 가림(s) {
  return String(s ?? '')
    .replace(/\b0\d{1,2}-\d{3,4}-\d{4}\b/g, m => m.slice(0, 3) + '-****-' + m.slice(-4))
    .replace(/\b\d{2,6}-\d{2,6}-\d{2,8}\b/g, m => (m.replace(/-/g, '').length >= 10 ? m.split('-')[0] + '-****' : m));
}
const h = s => esc(가림(s));
const 이름들 = ask => (Array.isArray(ask) ? ask : String(ask ?? '').split(/[,·/]\s*/)).map(s => s.trim()).filter(Boolean);

const 상태색 = { 충분: 'ok', 부분: 'part', 비어있음: 'empty' };
const 사람색 = { 대화중: 'ok', 연락처만: 'part', 소개필요: 'empty' };

function 그리기(m) {
  const topics = m.topics || [];
  const people = m.people || [];
  const 셈 = { 충분: 0, 부분: 0, 비어있음: 0 };
  for (const t of topics) if (t.status in 셈) 셈[t.status]++;
  const 대화중 = people.filter(p => p.status === '대화중').length;
  const 연락처 = people.filter(p => p.status === '연락처만').length;
  const 총사람 = Math.max(10, people.length);
  const 모름수 = topics.reduce((a, t) => a + (t.gaps || []).length, 0);
  const 엇갈림수 = topics.reduce((a, t) => a + (t.conflicts || []).length, 0);
  const 앎수 = topics.reduce((a, t) => a + (t.known || []).length, 0);

  // 사람별 다음 질문
  const 다음 = [];
  for (const p of people) {
    let best = null;
    for (const t of topics) for (const g of t.gaps || []) {
      if (!이름들(g.ask).includes(p.name)) continue;
      const pr = Number.isFinite(g.priority) ? g.priority : 99;
      if (!best || pr < best.pr) best = { pr, g, t };
    }
    if (best) 다음.push({ p, ...best });
  }
  // 사람별로 걸린 모르는 것 수
  const 걸린수 = {};
  for (const t of topics) for (const g of t.gaps || []) for (const n of 이름들(g.ask)) 걸린수[n] = (걸린수[n] || 0) + 1;

  const 비어 = topics.filter(t => t.status === '비어있음');
  const 막대 = ['충분', '부분', '비어있음'].map(k => topics.length ? `<span class="seg ${상태색[k]}" style="flex:${셈[k] || 0}" title="${k} ${셈[k]}"></span>` : '').join('');

  const 요약 = `
<section class="summary">
  <div class="stats">
    <div class="stat"><b>${topics.length}</b><span>영역</span></div>
    <div class="stat ok"><b>${셈.충분}</b><span>충분</span></div>
    <div class="stat part"><b>${셈.부분}</b><span>부분</span></div>
    <div class="stat empty"><b>${셈.비어있음}</b><span>비어있음</span></div>
    <div class="stat"><b>${대화중}<small>/${총사람}</small></b><span>대화 중 (연락처만 ${연락처})</span></div>
  </div>
  <div class="bar" aria-hidden="true">${막대}</div>
  <p class="line">아는 것 ${앎수} · 모르는 것 ${모름수} · 엇갈림 ${엇갈림수}${비어.length ? ` · <b>비어있음:</b> ${비어.map(t => h(t.name)).join(', ')}` : ''}</p>
</section>`;

  const 다음절 = `
<section>
  <h2>다음에 물을 것 <small>사람별 1개</small></h2>
  ${다음.length ? `<ol class="next">${다음.map(d => `
    <li><div class="who"><b>${h(d.p.name)}</b> <span class="badge ${사람색[d.p.status] || ''}">${h(d.p.status)}</span> <span class="muted">${h(d.t.name)}</span></div>
      <p class="say">${h(d.g.ask_text || d.g.question)}</p>
      ${d.g.ask_text ? `<p class="muted why">알려는 것: ${h(d.g.question)}</p>` : ''}
      <p class="muted len">${[...(d.g.ask_text || d.g.question)].length}자</p></li>`).join('')}</ol>` : '<p class="muted">아직 없음</p>'}
</section>`;

  const 사람표 = `
<section>
  <h2>사람 <small>${people.length}/${총사람}</small></h2>
  <div class="tablewrap"><table class="people">
    <thead><tr><th>이름</th><th>상태</th><th>역할</th><th>아는 영역</th><th>소개</th><th>채널</th><th>물을 것</th></tr></thead>
    <tbody>${people.map(p => `<tr>
      <td data-k="이름"><b>${h(p.name)}</b></td>
      <td data-k="상태"><span class="badge ${사람색[p.status] || ''}">${h(p.status)}</span></td>
      <td data-k="역할">${h(p.role)}</td>
      <td data-k="아는 영역">${h(p.knows)}</td>
      <td data-k="소개">${h(p.via || '—')}</td>
      <td data-k="채널"><code>${h(p.channel || '—')}</code></td>
      <td data-k="물을 것">${걸린수[p.name] || 0}</td></tr>`).join('')}</tbody>
  </table></div>
</section>`;

  const 순서 = { 비어있음: 0, 부분: 1, 충분: 2 };
  const 카드들 = [...topics].sort((a, b) => (순서[a.status] ?? 3) - (순서[b.status] ?? 3)).map(t => {
    const 물을 = [...new Set((t.gaps || []).flatMap(g => 이름들(g.ask)))];
    return `
  <article class="card ${상태색[t.status] || ''}" id="t-${h(t.id)}">
    <header><h3>${h(t.name)}</h3><span class="badge ${상태색[t.status] || ''}">${h(t.status)}</span></header>
    <p class="tags">${(t.judge_types || []).map(j => `<span class="tag">${h(j)}</span>`).join('')}${(t.tcs || []).map(c => `<span class="tag tc">${h(c)}</span>`).join('')}</p>
    ${(t.known || []).length ? `<details${t.status === '충분' ? '' : ' open'}><summary>아는 것 ${t.known.length}</summary><ul class="known">${t.known.map(k => `<li>${h(k.fact)} <cite>${h(k.source)}</cite></li>`).join('')}</ul></details>` : '<p class="muted">아는 것 없음</p>'}
    ${(t.gaps || []).length ? `<h4>모르는 것</h4><ul class="gaps">${t.gaps.map(g => `<li>${h(g.question)} <span class="ask">→ ${h(이름들(g.ask).join(', '))}</span></li>`).join('')}</ul>` : ''}
    ${(t.conflicts || []).length ? `<h4>엇갈림</h4><ul class="conf">${t.conflicts.map(c => `<li><span>${h(c.a)}</span><span class="vs">↔</span><span>${h(c.b)}</span>${c.note ? `<em>${h(c.note)}</em>` : ''}</li>`).join('')}</ul>` : ''}
    ${물을.length ? `<p class="askline">물을 사람: ${물을.map(h).join(', ')}</p>` : ''}
  </article>`;
  }).join('');

  const 영역절 = `
<section>
  <h2>영역 <small>비어있음 → 부분 → 충분</small></h2>
  <div class="cards">${카드들}</div>
</section>`;

  return `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>정보 맵</title>
<style>${CSS}</style>
</head>
<body>
<main>
  <header class="top"><h1>정보 맵</h1><p class="muted">${h(m.updated || '')} 기준 · 무엇을 알고 무엇을 모르나</p></header>
  ${요약}
  ${다음절}
  ${사람표}
  ${영역절}
  ${m.sources_note ? `<footer class="muted">${h(m.sources_note)}</footer>` : ''}
</main>
</body>
</html>
`;
}

const 밝음 = '--bg:#f7f6f2;--card:#ffffff;--ink:#1d1d1b;--muted:#6b6a65;--line:#e3e1da;--ok:#1f7a4d;--ok-bg:#e3f3ea;--part:#9a6200;--part-bg:#fbf0d9;--empty:#b3261e;--empty-bg:#fbe4e2;--accent:#2f5bd3;--tag:#efede7;';
const 어둠 = '--bg:#141413;--card:#1e1e1c;--ink:#ecebe6;--muted:#a09f99;--line:#33322f;--ok:#6fd3a0;--ok-bg:#183326;--part:#f0c060;--part-bg:#3a2e14;--empty:#ff8f86;--empty-bg:#3d1c1a;--accent:#8aa8ff;--tag:#2a2a27;';
const CSS = `:root{${밝음}color-scheme:light dark}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){${어둠}}}
:root[data-theme="dark"]{${어둠}}
*{box-sizing:border-box}
html,body{margin:0;overflow-x:hidden}
body{background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1100px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:24px;margin:0}
h2{font-size:18px;margin:28px 0 10px}
h2 small,h1 small{font-weight:400;color:var(--muted);font-size:13px;margin-left:6px}
h3{font-size:16px;margin:0}
h4{font-size:13px;margin:10px 0 4px;color:var(--muted);font-weight:600}
.muted{color:var(--muted)}
.top p{margin:4px 0 0;font-size:13px}
.summary{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-top:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px}
.stat{display:flex;flex-direction:column;padding:8px 10px;border-radius:8px;background:var(--tag)}
.stat b{font-size:22px;font-variant-numeric:tabular-nums}
.stat b small{font-size:13px;color:var(--muted);font-weight:400}
.stat span{font-size:12px;color:var(--muted)}
.stat.ok{background:var(--ok-bg)}.stat.ok b{color:var(--ok)}
.stat.part{background:var(--part-bg)}.stat.part b{color:var(--part)}
.stat.empty{background:var(--empty-bg)}.stat.empty b{color:var(--empty)}
.bar{display:flex;height:8px;border-radius:4px;overflow:hidden;margin:12px 0 6px;background:var(--tag)}
.seg.ok{background:var(--ok)}.seg.part{background:var(--part)}.seg.empty{background:var(--empty)}
.line{margin:6px 0 0;font-size:13px}
.badge{display:inline-block;font-size:12px;padding:1px 8px;border-radius:999px;background:var(--tag);color:var(--muted);white-space:nowrap}
.badge.ok{background:var(--ok-bg);color:var(--ok)}.badge.part{background:var(--part-bg);color:var(--part)}.badge.empty{background:var(--empty-bg);color:var(--empty)}
.next{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.next li{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;padding:10px 12px}
.next .who{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.next .say{margin:6px 0 4px}
.next .why,.next .len{margin:0;font-size:12px}
.tablewrap{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600;background:var(--tag)}
tr:last-child td{border-bottom:0}
code{font:12px ui-monospace,SFMono-Regular,Menlo,monospace}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--line);border-radius:12px;padding:12px 14px;min-width:0}
.card.ok{border-top-color:var(--ok)}.card.part{border-top-color:var(--part)}.card.empty{border-top-color:var(--empty)}
.card header{display:flex;justify-content:space-between;gap:8px;align-items:center}
.tags{margin:6px 0;display:flex;flex-wrap:wrap;gap:4px}
.tag{font-size:11px;padding:1px 6px;border-radius:4px;background:var(--tag);color:var(--muted)}
.tag.tc{color:var(--accent)}
details summary{cursor:pointer;font-size:13px;color:var(--muted);font-weight:600;margin-top:6px}
ul{margin:4px 0;padding-left:18px}
li{margin:3px 0;font-size:14px}
cite{font-style:normal;font-size:11px;color:var(--muted);white-space:normal}
.gaps li::marker{color:var(--empty)}
.ask{color:var(--accent);font-size:12px;white-space:nowrap}
.conf{list-style:none;padding:0}
.conf li{display:flex;flex-direction:column;gap:2px;padding:6px 8px;border-radius:6px;background:var(--part-bg);font-size:13px}
.conf .vs{color:var(--part);font-weight:700}
.conf em{font-style:normal;color:var(--muted);font-size:12px}
.askline{margin:8px 0 0;font-size:12px;color:var(--muted)}
footer{margin-top:28px;font-size:12px}
@media (max-width:640px){
  .tablewrap{border:0;background:none}
  table.people thead{display:none}
  table.people,table.people tbody,table.people tr,table.people td{display:block;width:100%}
  table.people tr{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:8px;padding:6px 0}
  table.people td{border:0;padding:3px 12px;display:flex;gap:8px}
  table.people td::before{content:attr(data-k);flex:0 0 64px;font-size:12px;color:var(--muted)}
  .next,.cards{grid-template-columns:1fr}
}`;

function main() {
  const o = 인자(process.argv.slice(2));
  if (o.help || o.틀림 || !o.출력) {
    console.error('쓰는 법: node tools/정보맵.js [--맵 인터뷰/정보맵.json] --출력 <파일.html>' + (o.틀림 ? `\n모르는 인자: ${o.틀림}` : ''));
    process.exit(o.help ? 0 : 2);
  }
  const 맵파일 = path.isAbsolute(o.맵) ? o.맵 : path.join(ROOT, o.맵);
  let m;
  try { m = JSON.parse(fs.readFileSync(맵파일, 'utf8')); } catch (e) { console.error(`맵을 못 읽음: ${맵파일} — ${e.message}`); process.exit(2); }
  const html = 그리기(m);
  try { fs.mkdirSync(path.dirname(path.resolve(o.출력)), { recursive: true }); fs.writeFileSync(o.출력, html); } catch (e) { console.error(`못 씀: ${o.출력} — ${e.message}`); process.exit(2); }
  const s = { 충분: 0, 부분: 0, 비어있음: 0 };
  for (const t of m.topics || []) if (t.status in s) s[t.status]++;
  console.log(`정보 맵: 영역 ${(m.topics || []).length} (충분 ${s.충분} · 부분 ${s.부분} · 비어있음 ${s.비어있음}) → ${o.출력}`);
}

if (require.main === module) main();
module.exports = { 그리기, 가림 };
