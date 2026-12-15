#!/usr/bin/env python3
"""copydesk — «워딩만 고치는 책상» 아티팩트를 만든다.

프로젝트 무관 도구다. 스펙 JSON 하나를 받아 자족 HTML 한 장을 낸다.
Artifact 로 퍼블리시하면 사람이 브라우저에서 칸만 고치고 «고친 것만» 복사해 돌려준다.

  python3 build.py <spec.json> <out.html>

## 스펙 형식

{
  "slug":  "008-circus-ca1",              // 제목 아래 작게
  "title": "FILE 008 — 슈퍼마켓 로봇 주방",  // 크게
  "kicker": "워딩 고치기",                  // 눈썹
  "hint":  "칸을 직접 고치세요...",          // 안내 한 줄 (선택)

  // 왜 이 흐름으로 썼나 — 사람이 워딩을 고치려면 «왜 이 순서인지»를 알아야 한다
  "design": [{"label": "흐름", "value": "T2 소개형 · R6 전환형", "why": "한국에서 못 산다"}],
  // 무엇에 근거했나
  "basis":  [{"label": "검색으로 안 나오는 사실", "value": "채소는 아직 사람이 썬다",
              "src": "https://..."}],
  "sources": ["https://...", "..."],

  "rows": [
    {"n": 1, "kind": "hook", "img": "path/to/thumb.png",
     "role": "질문 1 · 이게 뭐야",           // 이 장이 하는 일 (선택)
     "why":  "1장이 만든 기대를 2장이 갚는다",  // 왜 이 자리인가 (선택)
     "fields": [
       {"key": "headline", "value": "...", "max": 24, "min": null,
        "note": "1줄 주어 · 2줄 서술어"}       // note 선택
     ]}
  ]
}

- `img` 는 로컬 경로. 읽어서 base64 로 심는다(외부 요청은 CSP 가 막는다).
  Pillow 가 있으면 폭 420px JPEG 으로 줄여서 심는다. 없으면 원본을 그대로 심는다.
- `max`/`min` 은 글자 수 한계. null 이면 안 센다.

## 돌려받는 형식

사람이 «고친 것만 복사» 를 누르면 이렇게 나온다 — 줄바꿈은 `//` 로 접힌다:

  # 008-circus-ca1 · 3칸
  1.headline: 슈퍼마켓 주방에 선 요리사가//로봇 팔이다
  3.note: 하루 한 시간만 사람 손이 닿는다.
"""
import base64
import io
import json
import mimetypes
import os
import sys


def thumb(path):
    """이미지를 data URI 로. 가능하면 줄여서."""
    if not path or not os.path.exists(path):
        return ""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        w = 420
        im = im.resize((w, round(im.size[1] * w / im.size[0])), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        mime = mimetypes.guess_type(path)[0] or "image/png"
        with open(path, "rb") as f:
            return f"data:{mime};base64," + base64.b64encode(f.read()).decode()


CSS = """
/* 교정지 — 종이 바탕, 교정 잉크로 고친 칸을 표시한다.
   고침=청록 잉크(편집자 파란 펜) · 한계 초과=주홍. 둘은 다른 뜻이라 다른 색이다. */
:root{
  --paper:#F5F6F2; --card:#FFFFFF; --rule:#DCE0D8; --rule-2:#EDEFEA;
  --ink:#171A17; --ink-2:#4C534C; --ink-3:#818880;
  --mark:#14566B; --mark-2:#0E4254; --mark-soft:#E3EFF4;
  --over:#A33A22; --over-soft:#FAEAE5;
  --shade:0 1px 2px rgb(23 26 23 / .04), 0 10px 28px rgb(23 26 23 / .06);
}
@media (prefers-color-scheme:dark){ :root:not([data-theme="light"]){
  --paper:#14171A; --card:#1C2023; --rule:#2E3438; --rule-2:#242A2E;
  --ink:#E9EBE7; --ink-2:#AAB1AD; --ink-3:#7C8481;
  --mark:#74C4DD; --mark-2:#A6DCEC; --mark-soft:#16323D;
  --over:#E68B6E; --over-soft:#3A211A;
  --shade:0 1px 2px rgb(0 0 0 / .34), 0 10px 28px rgb(0 0 0 / .3);
}}
:root[data-theme="dark"]{
  --paper:#14171A; --card:#1C2023; --rule:#2E3438; --rule-2:#242A2E;
  --ink:#E9EBE7; --ink-2:#AAB1AD; --ink-3:#7C8481;
  --mark:#74C4DD; --mark-2:#A6DCEC; --mark-soft:#16323D;
  --over:#E68B6E; --over-soft:#3A211A;
  --shade:0 1px 2px rgb(0 0 0 / .34), 0 10px 28px rgb(0 0 0 / .3);
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
  font-family:Pretendard,"Apple SD Gothic Neo","Noto Sans KR",system-ui,-apple-system,sans-serif;
  font-size:15px;line-height:1.62;-webkit-font-smoothing:antialiased}
.mono{font-family:ui-monospace,SFMono-Regular,"SF Mono",Menlo,monospace}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px 108px}

header{position:sticky;top:0;z-index:30;background:color-mix(in srgb,var(--paper) 90%,transparent);
  backdrop-filter:blur(14px);border-bottom:1px solid var(--rule)}
.bar{max-width:1120px;margin:0 auto;padding:13px 20px;display:flex;align-items:center;
  gap:14px;flex-wrap:wrap}
h1{margin:0;font-size:16.5px;font-weight:700;letter-spacing:-.02em;flex:1;min-width:220px;
  text-wrap:balance}
h1 .kick{display:block;font-weight:600;font-size:11px;color:var(--ink-3);letter-spacing:.14em;
  text-transform:uppercase;margin-bottom:3px}
.tally{font-size:13px;color:var(--ink-2);font-variant-numeric:tabular-nums;white-space:nowrap}
.tally b{color:var(--mark);font-weight:750}
button{font:inherit;font-weight:650;border-radius:8px;border:1px solid transparent;
  padding:8px 15px;cursor:pointer;transition:background .15s,color .15s,border-color .15s}
button:active{transform:translateY(1px)}
button:focus-visible{outline:2px solid var(--mark);outline-offset:2px}
.primary{background:var(--mark);color:#fff}
:root[data-theme="dark"] .primary,
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .primary{color:#0B1A20}}
.primary:hover{background:var(--mark-2)}
.ghost{background:transparent;color:var(--ink-2);border-color:var(--rule)}
.ghost:hover{color:var(--ink);border-color:var(--ink-3)}
.ghost[disabled]{opacity:.4;cursor:default}

/* 한눈에 — 고친 칸만 모아 보여준다. 없으면 접혀 있다. */
#sum{margin:22px 0 0;border:1px solid var(--rule);border-radius:14px;background:var(--card);
  box-shadow:var(--shade);overflow:hidden}
#sum[hidden]{display:none}
#sum .cap{padding:12px 18px;border-bottom:1px solid var(--rule-2);display:flex;
  align-items:baseline;gap:10px}
#sum .cap h2{margin:0;font-size:13px;letter-spacing:.02em}
#sum .cap span{font-size:12px;color:var(--ink-3)}
#sum ol{margin:0;padding:6px 0;list-style:none}
#sum li{padding:9px 18px;display:grid;grid-template-columns:86px 1fr;gap:12px;align-items:start;
  border-top:1px solid var(--rule-2)}
#sum li:first-child{border-top:0}
#sum .slot{font-size:11.5px;color:var(--mark);font-weight:700;padding-top:2px}
#sum .pair{display:flex;flex-direction:column;gap:2px;min-width:0}
#sum .old{font-size:12.5px;color:var(--ink-3);text-decoration:line-through;
  text-decoration-color:var(--ink-3);overflow-wrap:anywhere}
#sum .new{font-size:13.5px;color:var(--ink);overflow-wrap:anywhere}

.hint{margin:18px 0 0;border-left:2px solid var(--mark);padding:2px 0 2px 13px;
  font-size:13px;color:var(--ink-2);max-width:64ch}

/* 왜 이 흐름인가 · 무엇에 근거했나 — 워딩을 고치려면 이걸 먼저 알아야 한다 */
.brief{margin-top:22px;display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media (max-width:800px){ .brief{grid-template-columns:1fr} }
.brief > section{background:var(--card);border:1px solid var(--rule);border-radius:14px;
  box-shadow:var(--shade);overflow:hidden}
.brief h2{margin:0;padding:12px 18px;font-size:12.5px;letter-spacing:.02em;
  border-bottom:1px solid var(--rule-2);display:flex;gap:9px;align-items:baseline}
.brief h2 em{font-style:normal;font-size:11px;color:var(--ink-3);font-weight:500}
.brief dl{margin:0;padding:6px 0}
.brief div.r{padding:9px 18px;border-top:1px solid var(--rule-2);
  display:grid;grid-template-columns:104px 1fr;gap:12px}
.brief div.r:first-child{border-top:0}
.brief dt{font-size:11.5px;color:var(--ink-3);font-weight:700;padding-top:2px}
.brief dd{margin:0;font-size:13.5px;overflow-wrap:anywhere}
.brief dd .why{display:block;font-size:12px;color:var(--ink-3);margin-top:1px}
/* 🔴 근거는 «주소»가 아니라 «원문»이다. 링크를 나열하면 아무도 안 열어 보고,
   그러면 근거가 있는 척만 하는 화면이 된다. 실제 문장을 그대로 보여준다. */
.brief .quote{display:block;margin-top:7px;padding:8px 11px;border-radius:7px;
  background:var(--paper);border:1px solid var(--rule-2);
  border-left:2px solid var(--mark);font-size:12.5px;line-height:1.55;color:var(--ink-2)}
.brief .quote .orig{display:block;font-style:italic;overflow-wrap:anywhere}
.brief .quote .trans{display:block;margin-top:4px;color:var(--ink)}
.brief .by{display:block;margin-top:5px;font-size:11.5px;color:var(--ink-3)}
.brief a{color:var(--ink-3);text-decoration:none;
  border-bottom:1px dotted color-mix(in srgb,var(--ink-3) 55%,transparent);font-size:11.5px}
.brief a:hover{color:var(--mark);border-bottom-color:var(--mark)}
.srcs{padding:4px 0}
.srcs .s{padding:9px 18px;border-top:1px solid var(--rule-2)}
.srcs .s:first-child{border-top:0}
.srcs .nm{font-size:13px;font-weight:650}
.srcs .wt{display:block;font-size:12px;color:var(--ink-3);margin-top:1px}

/* 메모 — 무엇을 왜 바꿨나 · 아직 결정이 필요한 것 */
.memos{margin-top:22px;display:flex;flex-direction:column;gap:14px}
.memo{background:var(--card);border:1px solid var(--rule);border-radius:14px;
  box-shadow:var(--shade);overflow:hidden}
.memo h2{margin:0;padding:12px 18px;font-size:12.5px;letter-spacing:.02em;
  border-bottom:1px solid var(--rule-2);display:flex;gap:9px;align-items:baseline}
.memo h2 em{font-style:normal;font-size:11px;color:var(--ink-3);font-weight:500}
.memo ul{margin:0;padding:10px 18px 14px 34px;display:flex;flex-direction:column;gap:6px}
.memo li{font-size:13.5px;line-height:1.6}
.memo li b{color:var(--mark)}

/* 장 카드 머리 — 이 장이 하는 일 */
.role{padding:11px 19px;border-bottom:1px solid var(--rule-2);display:flex;gap:10px;
  align-items:baseline;flex-wrap:wrap;background:var(--card)}
.role b{font-size:12.5px;font-weight:700}
.role span{font-size:12px;color:var(--ink-3)}

/* 장 */
.card{background:var(--card);border:1px solid var(--rule);border-radius:14px;
  box-shadow:var(--shade);margin-top:18px;overflow:hidden}
.card > .grid{display:grid;grid-template-columns:264px 1fr}
@media (max-width:800px){ .card > .grid{grid-template-columns:1fr} }
.shot{padding:18px;background:var(--paper);border-right:1px solid var(--rule)}
@media (max-width:800px){ .shot{border-right:0;border-bottom:1px solid var(--rule)} }
.shot img{width:100%;height:auto;display:block;border-radius:8px;border:1px solid var(--rule)}
.shot .tag{display:flex;align-items:baseline;gap:9px;margin-bottom:11px}
.shot .n{font-size:21px;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.04em;
  line-height:1}
.shot .kind{font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--ink-3);
  font-weight:700}
.slots{padding:17px 19px;display:flex;flex-direction:column;gap:15px}

.f{display:flex;flex-direction:column;gap:5px}
.f .top{display:flex;align-items:baseline;gap:9px;flex-wrap:wrap}
.f .key{font-size:11.5px;font-weight:700;letter-spacing:.02em;color:var(--ink-3)}
.f .why{font-size:11.5px;color:var(--ink-3)}
/* 🔴 사실 / 관찰 / 해석 — 어디까지가 사실이고 어디부터 우리가 만든 문장인지.
   이걸 안 가르면 «해석»이 «사실»의 신뢰를 빌려 쓴다. */
.tag{font-size:10px;font-weight:750;letter-spacing:.08em;padding:2px 6px;border-radius:4px;
  border:1px solid;white-space:nowrap}
.tag.fact{color:var(--mark);border-color:color-mix(in srgb,var(--mark) 40%,transparent);
  background:var(--mark-soft)}
.tag.obs{color:#6B5A16;border-color:#D8C88A;background:#FBF5E2}
.tag.interp{color:var(--over);border-color:color-mix(in srgb,var(--over) 40%,transparent);
  background:var(--over-soft)}
:root[data-theme="dark"] .tag.obs{color:#E4CE87;border-color:#6A5A24;background:#302911}
@media (prefers-color-scheme:dark){ :root:not([data-theme="light"]) .tag.obs{
  color:#E4CE87;border-color:#6A5A24;background:#302911} }
.src{display:block;font-size:11.5px;color:var(--ink-3);padding-left:2px}
.f .cnt{font-size:11.5px;color:var(--ink-3);margin-left:auto;font-variant-numeric:tabular-nums;
  white-space:nowrap}
.f .undo{margin-left:6px;padding:1px 7px;font-size:11px;font-weight:650;border-radius:6px;
  border:1px solid var(--rule);background:transparent;color:var(--ink-3)}
.f .undo:hover{color:var(--ink);border-color:var(--ink-3)}
.f:not(.edited) .undo{display:none}
.f.edited .key{color:var(--mark)}
/* 🎙 화자 칩 — 대사별 «누가 말하는지» (2026-08-28 사용자 지시 · 스펙 fields[].speaker 선택) */
.f .spk{font-size:11px;font-weight:700;padding:1px 7px;border-radius:999px;
  border:1px solid var(--rule);color:var(--ink-3);white-space:nowrap}
.f.over .cnt{color:var(--over);font-weight:750}
/* 🔴 «대본만» — 고치는 대로 실시간으로 다시 조립되는 통짜 대본 (2026-08-26 사용자 지시:
   «하단에 내가 대본만 복사할 수 있도록, 내가 수정하는 대로 실시간 반영»).
   왜 따로 있나: 위쪽 «근거 + 수정본 복사»는 **고친 칸만** 낸다 — 되박기용이라 그게 맞다.
   그런데 사람이 소리 내어 읽어 보거나 남에게 보여줄 때 필요한 건 «이어 붙은 전문»이다.
   둘은 다른 물건이라 버튼을 나눈다. */
#full{margin:34px 0 0;border:1px solid var(--line);border-radius:10px;overflow:hidden}
#full .cap{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:14px 16px;border-bottom:1px solid var(--line);background:var(--card)}
#full .cap h2{margin:0;font-size:15px}
#full .cap .note{font-size:13px;color:var(--dim);flex:1 1 auto}
#full textarea{border:0;border-radius:0;background:transparent;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:13.5px;line-height:1.75;min-height:240px;resize:vertical;white-space:pre;overflow-x:auto}
#full textarea:focus{outline:none;border:0;background:transparent}
textarea{width:100%;font:inherit;font-size:15px;line-height:1.55;color:var(--ink);
  background:var(--paper);border:1.5px solid var(--rule);border-radius:8px;padding:9px 11px;
  resize:none;overflow:hidden;transition:border-color .15s,background .15s}
textarea:focus{outline:none;border-color:var(--mark);background:var(--card)}
.f.edited textarea{background:var(--mark-soft);border-color:var(--mark)}
.f.over textarea{background:var(--over-soft);border-color:var(--over)}
.was{font-size:12.5px;color:var(--ink-3);padding-left:2px;overflow-wrap:anywhere}
.was s{text-decoration-color:var(--ink-3)}
.orphan{font-size:12.5px;color:var(--over);padding:7px 9px;border-radius:6px;
  background:var(--over-soft);overflow-wrap:anywhere}
.orphan button{margin-left:4px}

footer{position:fixed;left:0;right:0;bottom:0;z-index:30;
  background:color-mix(in srgb,var(--paper) 93%,transparent);backdrop-filter:blur(14px);
  border-top:1px solid var(--rule)}
footer .bar{padding:11px 20px;justify-content:flex-end}
#toast{position:fixed;left:50%;bottom:78px;transform:translateX(-50%) translateY(8px);
  background:var(--ink);color:var(--paper);padding:10px 18px;border-radius:999px;
  font-size:13px;font-weight:650;opacity:0;pointer-events:none;
  transition:opacity .2s,transform .2s;z-index:40}
#toast.on{opacity:1;transform:translateX(-50%) translateY(0)}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = r"""
// 🔴 고친 것은 **항상 저장된다** (2026-08-19). 탭을 떠났다 와도, 새로고침해도 남는다.
//    wonder-words-ai sound_board 방식 — localStorage 에 슬롯별 저장, 열 때 복원.
// 🔴 저장 키에 **내용 지문**을 붙인다 (2026-08-23 실측 버그).
//    예전엔 키가 슬러그 하나였다. 그래서 에이전트가 고친 워딩을 적용해 다시 올려도
//    아래 복원 줄이 **브라우저에 남은 옛 편집으로 덮어써서**, 사용자 화면에는
//    「적용이 안 된 것」처럼 보였다 (사용자: «artifact 에는 적용한 거로 안 보여주던데»).
//    지문이 바뀌면 옛 편집은 자동으로 버려진다 — 내용이 바뀌었으면 그게 맞다.
// 🔴 저장 키는 슬러그 하나다 — 지문(rows 전체의 해시)을 더 안 쓴다 (2026-09-04 실측 사고).
//    지문 방식은 «아무 칸이나 하나 바뀌면 덱 전체의 저장을 버린다» — 에이전트가 한 칸을
//    고쳐 다시 퍼블리시할 때마다 사람이 **다른** 칸에 적어 둔 메모까지 통째로 미아가 됐다
//    (사용자: «내가 적어둔거 많은데 왜 반영안됫어»). 대신 **칸마다** 「이 칸의 원본이
//    그대로인가」를 잰다(아래 forOrig) — 안 바뀐 칸은 안전하게 복원하고, 바뀐 칸은
//    자동으로 덮지 않고 «이전에 적어 둔 것»으로 따로 보여준다(2026-08-23 사고 — 몰래
//    덮으면 에이전트가 고친 게 안 먹힌 것처럼 보인다 — 는 그대로 막는다).
const LS_KEY = 'copydesk:' + (DATA.slug || location.pathname);
let SAVED = {}; try { SAVED = JSON.parse(localStorage.getItem(LS_KEY) || '{}'); } catch(e) {}
function stash(id, v, orig){
  if (v === orig) delete SAVED[id]; else SAVED[id] = {v: v, forOrig: orig};
  try { localStorage.setItem(LS_KEY, JSON.stringify(SAVED)); } catch(e) {}
}

const $ = (s,r)=> (r||document).querySelector(s);
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const app = $('#app');

DATA.rows.forEach(row => {
  const card = document.createElement('section');
  card.className = 'card';
  const shot = row.img
    ? `<div class="shot"><div class="tag"><span class="n">${row.n}</span>
         <span class="kind">${esc(row.kind||'')}</span></div>
       <img src="${row.img}" alt="${row.n}장 미리보기"></div>`
    : `<div class="shot"><div class="tag"><span class="n">${row.n}</span>
         <span class="kind">${esc(row.kind||'')}</span></div></div>`;
  const role = (row.role || row.why)
    ? `<div class="role">${row.role ? `<b>${esc(row.role)}</b>` : ''}
         ${row.why ? `<span>${esc(row.why)}</span>` : ''}</div>` : '';
  card.innerHTML = `${role}<div class="grid">${shot}<div class="slots"></div></div>`;
  const slots = $('.slots', card);

  row.fields.forEach(f => {
    const id = row.n + '.' + f.key;
    const wrap = document.createElement('div');
    wrap.className = 'f';
    wrap.dataset.id = id;
    wrap.dataset.orig = f.value;
    const lim = (f.max||f.min)
      ? `<span class="cnt" data-cnt>0${f.max?' / '+f.max:''}</span>` : '';
    const TAG = {fact:['fact','사실'], observed:['obs','관찰'], interp:['interp','해석']};
    const tg = TAG[f.tag] ? `<span class="tag ${TAG[f.tag][0]}">${TAG[f.tag][1]}</span>` : '';
    if (f.speaker) wrap.dataset.speaker = f.speaker;
    wrap.innerHTML = `
      <div class="top">
        <span class="key mono">${esc(f.key)}</span>
        ${f.speaker ? `<span class="spk">🎙 ${esc(f.speaker)}</span>` : ''}
        ${tg}
        ${f.note ? `<span class="why">${esc(f.note)}</span>` : ''}
        ${lim}
        <button class="undo" type="button" title="이 칸만 되돌리기">되돌리기</button>
      </div>
      <textarea rows="1" spellcheck="false"></textarea>
      ${f.src ? `<span class="src">${esc(f.src)}</span>` : ''}
      <div class="was" hidden></div>
      <div class="orphan" hidden></div>`;
    const ta = $('textarea', wrap);
    ta.value = f.value;
    wrap.__f = f;
    slots.appendChild(wrap);
    // 🔴 고친 것은 **항상 저장된다** (2026-08-19 사용자 지적 — 탭을 떠났다 오면 다 사라졌다).
    //    이 칸의 원본이 저장 당시와 같을 때만 자동 복원한다 — 원본이 그새 바뀌었으면
    //    (에이전트가 이 칸을 다시 썼으면) 몰래 덮지 않고 .orphan 에 남겨 사람이 고른다.
    //    🔴 그리고 **이미 반영된 메모는 버린다** (2026-09-04 사용자 지적 「내가
    //    예전에 적은 게 다 있잖아」). 저장분이 지금 원본과 «같으면» 에이전트가 그
    //    워딩을 실제로 심은 것이다 — 소임을 다했는데 남겨 두면 다음 판에서도
    //    orphan 으로 떠서, 사람은 «반영이 안 됐나»로 읽는다.
    const saved = SAVED[wrap.dataset.id];
    if (saved !== undefined) {
      if (saved.v === f.value) {                      // 반영 완료 — 저장분을 비운다
        delete SAVED[wrap.dataset.id];
        try { localStorage.setItem(LS_KEY, JSON.stringify(SAVED)); } catch(e) {}
      }
      else if (saved.forOrig === f.value) { ta.value = saved.v; }
      else { wrap.__orphan = saved.v; }
    }
    ta.addEventListener('input', () => { stash(wrap.dataset.id, ta.value, wrap.dataset.orig); paint(wrap); });
    $('.undo', wrap).addEventListener('click', () => {
      ta.value = wrap.dataset.orig; stash(wrap.dataset.id, ta.value, wrap.dataset.orig); paint(wrap); ta.focus();
    });
    paint(wrap);
  });
  app.appendChild(card);
});

function grow(ta){ ta.style.height='auto'; ta.style.height = ta.scrollHeight+'px'; }

function paint(wrap){
  const ta = $('textarea', wrap), f = wrap.__f;
  grow(ta);
  const v = ta.value, n = v.replace(/\n/g,'').length;
  const changed = v !== wrap.dataset.orig;
  wrap.classList.toggle('edited', changed);
  const over = (f.max && n > f.max) || (f.min && n < f.min);
  wrap.classList.toggle('over', !!over);
  const cnt = $('[data-cnt]', wrap);
  if (cnt) cnt.textContent = f.max ? `${n} / ${f.max}` : (f.min ? `${n} · 하한 ${f.min}` : n);
  const was = $('.was', wrap);
  was.hidden = !changed;
  if (changed) was.innerHTML = '본래 <s>' + esc(wrap.dataset.orig.replace(/\n/g,' ⏎ ')) + '</s>';
  const orph = $('.orphan', wrap);
  if (wrap.__orphan && !changed) {
    orph.hidden = false;
    orph.innerHTML = '⚠ 이 칸 원본이 바뀐 뒤라 자동 적용 안 함 — 이전에 적어 둔 것: '
      + esc(wrap.__orphan.replace(/\n/g,' ⏎ '))
      + ' <button class="undo" type="button" data-restore>되살리기</button>';
    const btn = $('[data-restore]', orph);
    if (btn) btn.addEventListener('click', () => {
      ta.value = wrap.__orphan; wrap.__orphan = null;
      stash(wrap.dataset.id, ta.value, wrap.dataset.orig); paint(wrap); ta.focus();
    });
  } else {
    orph.hidden = true;
  }
  tally();
}

function edits(){
  return [...document.querySelectorAll('.f')]
    .filter(w => $('textarea', w).value !== w.dataset.orig)
    .map(w => ({id: w.dataset.id, from: w.dataset.orig, to: $('textarea', w).value,
                spk: w.dataset.speaker || ''}));
}

/* 🔴 대본 전문 — 칸을 고칠 때마다 다시 조립한다 (2026-08-26).
   `edits()` 가 «달라진 칸»을 보는 것과 달리 여기는 **전부**를 순서대로 읽는다. */
function fullText(){
  const out = [];
  document.querySelectorAll('#app .card').forEach(card => {
    const n = $('.tag .n', card), kind = $('.tag .kind', card);
    const role = $('.role b', card);
    const head = '[' + (n ? n.textContent.trim() : '') +
                 (kind && kind.textContent.trim() ? ' · ' + kind.textContent.trim() : '') + ']' +
                 (role ? '  ' + role.textContent.trim() : '');
    const lines = [];
    /* 🎙 화자 포함 — «전체 복사에도 화자가 나와야 한다» (2026-08-28 사용자 지시) */
    card.querySelectorAll('.f').forEach(fl => {
      const spk = fl.dataset.speaker || '';
      $('textarea', fl).value.split('\n').forEach(l => {
        if (l.trim()) lines.push((spk ? spk + ': ' : '') + l.trim());
      });
    });
    if (lines.length) out.push(head + '\n' + lines.join('\n'));
  });
  return out.join('\n\n');
}

function renderFull(){
  const box = $('#fullOut');
  if (box) box.value = fullText();
}

async function copyFull(){
  const t = fullText();
  try { await navigator.clipboard.writeText(t); toast('대본 전문을 복사했습니다'); }
  catch(e){
    const ta = document.createElement('textarea');
    ta.value = t; document.body.appendChild(ta); ta.select();
    document.execCommand('copy'); ta.remove(); toast('대본 전문을 복사했습니다');
  }
}

function tally(){
  const e = edits();
  renderFull();
  $('#nEdit').textContent = e.length;
  const over = document.querySelectorAll('.f.over').length;
  $('#overMsg').textContent = over ? `${over}칸이 글자 수 한계를 벗어났습니다` : '';
  $('#reset').disabled = !e.length;
  const sum = $('#sum');
  sum.hidden = !e.length;
  if (e.length){
    $('#sumN').textContent = e.length;
    $('#sumList').innerHTML = e.map(x => `
      <li><span class="slot mono">${esc(x.id)}</span>
        <span class="pair">
          <span class="old">${esc(x.from.replace(/\n/g,' ⏎ '))}</span>
          <span class="new">${esc(x.to.replace(/\n/g,' ⏎ '))}</span>
        </span></li>`).join('');
  }
}

/* 🔴 한 번에 복사 — 왜 이 흐름인지 · 무엇에 근거했는지 · 고친 칸이 한 덩어리로 나온다.
   따로 복사하게 두면 근거 없이 워딩만 돌아다니고, 그러면 다음 사람이 왜 그렇게 썼는지 모른다. */
function sheet(){
  const e = edits();
  const L = [`# ${DATA.slug} — 워딩 검수`];

  if (DATA.design && DATA.design.length){
    L.push('', '## 왜 이 흐름인가');
    DATA.design.forEach(d => L.push(`- ${d.label}: ${d.value}${d.why ? `  — ${d.why}` : ''}`));
  }
  if (DATA.basis && DATA.basis.length){
    L.push('', '## 무엇에 근거했나');
    DATA.basis.forEach(b => {
      L.push(`- ${b.label}: ${b.value}`);
      if (b.quote) L.push(`  원문  ${b.quote}`);
      if (b.trans) L.push(`  뜻    ${b.trans}`);
      if (b.by)    L.push(`  출처  ${b.by}${b.src ? ` · ${b.src}` : ''}`);
    });
  }
  if (DATA.rows.some(r => r.role || r.why)){
    L.push('', '## 장별');
    DATA.rows.forEach(r => {
      if (!r.role && !r.why) return;
      L.push(`- ${r.n} ${r.kind || ''} — ${r.role || ''}${r.why ? ` · ${r.why}` : ''}`.replace(/\s+/g,' '));
    });
  }
  if (DATA.sources && DATA.sources.length){
    L.push('', '## 어디서 왔나');
    DATA.sources.forEach(s => {
      if (typeof s === 'string') { L.push(`- ${s}`); return; }
      L.push(`- ${s.name}${s.what ? ` — ${s.what}` : ''}${s.src ? `  ${s.src}` : ''}`);
    });
  }

  if (DATA.notes && DATA.notes.length){
    DATA.notes.forEach(nb => {
      L.push('', `## ${nb.title}`);
      nb.items.forEach(t => L.push(`- ${t}`));
    });
  }

  L.push('', `## 고친 칸 (${e.length})`);
  /* 🔴 빈 칸은 «(없음)» 으로 내보낸다 (2026-09-04). 그냥 비우면 복사본이
     `5.lead[1]: ` 로 나가 **삭제인지 실수로 지운 건지 구분이 안 된다** —
     받는 쪽이 «못 읽었나» 하고 원래 문장을 그대로 두게 된다.
     스킬 규약이 이미 「지움 = (없음)」이라 그 말로 맞춘다. */
  if (e.length) e.forEach(x => L.push(`${x.id}${x.spk ? ` (${x.spk})` : ''}: ${
    x.to.trim() === '' ? '(없음)' : x.to.replace(/\n/g,'//')}`));
  else L.push('(없음 — 워딩 그대로 간다)');
  return L.join('\n');
}

function toast(msg){
  const t = $('#toast'); t.textContent = msg; t.classList.add('on');
  clearTimeout(t.__h); t.__h = setTimeout(()=>t.classList.remove('on'), 1900);
}

async function copy(){
  const s = sheet(), n = edits().length;
  const msg = n ? `근거와 ${n}칸을 복사했습니다` : '근거를 복사했습니다 (고친 칸 없음)';
  try { await navigator.clipboard.writeText(s); toast(msg); }
  catch {
    const ta = document.createElement('textarea');
    ta.value = s; document.body.appendChild(ta); ta.select();
    document.execCommand('copy'); ta.remove(); toast(msg);
  }
}

document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', copy));
$('#reset').addEventListener('click', () => {
  SAVED = {}; try { localStorage.removeItem(LS_KEY); } catch(e) {}
  if (!edits().length) return;
  document.querySelectorAll('.f').forEach(w => {
    $('textarea', w).value = w.dataset.orig; paint(w);
  });
  toast('전부 되돌렸습니다');
});
document.querySelectorAll('[data-copy-full]').forEach(b => b.addEventListener('click', copyFull));
renderFull();
addEventListener('resize', () => document.querySelectorAll('textarea').forEach(grow));
tally();
"""


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(sys.argv[1]))

    rows = []
    for r in spec["rows"]:
        img = r.get("img") or ""
        if img and not os.path.isabs(img):
            img = os.path.join(base, img)
        rows.append({**r, "img": thumb(img)})
    data = {"slug": spec["slug"], "rows": rows,
            "design": spec.get("design") or [], "basis": spec.get("basis") or [],
            "sources": spec.get("sources") or [], "notes": spec.get("notes") or []}

    def row_html(i):
        out = f'<div class="r"><dt>{i["label"]}</dt><dd>{i["value"]}'
        if i.get("why"):
            out += f'<span class="why">{i["why"]}</span>'
        if i.get("quote") or i.get("trans"):
            out += '<span class="quote">'
            if i.get("quote"):
                out += f'<span class="orig">{i["quote"]}</span>'
            if i.get("trans"):
                out += f'<span class="trans">{i["trans"]}</span>'
            out += "</span>"
        if i.get("by"):
            out += f'<span class="by">— {i["by"]}'
            if i.get("src"):
                out += (f' · <a href="{i["src"]}" target="_blank" rel="noopener">원문</a>')
            out += "</span>"
        return out + "</dd></div>"

    def block(title, sub, items):
        if not items:
            return ""
        return (f'<section><h2>{title} <em>{sub}</em></h2>'
                f'<dl>{"".join(row_html(i) for i in items)}</dl></section>')

    brief = block("왜 이 흐름인가", "설계", spec.get("design") or [])
    brief += block("무엇에 근거했나", "원문", spec.get("basis") or [])
    srcs = spec.get("sources") or []
    if srcs:
        body = ""
        for s in srcs:
            if isinstance(s, str):
                s = {"name": s, "what": ""}
            body += (f'<div class="s"><span class="nm">{s["name"]}</span>'
                     + (f'<span class="wt">{s["what"]}</span>' if s.get("what") else "")
                     + (f'<span class="wt"><a href="{s["src"]}" target="_blank" '
                        f'rel="noopener">원문 열기</a></span>' if s.get("src") else "")
                     + "</div>")
        brief += (f'<section><h2>어디서 왔나 <em>{len(srcs)}곳</em></h2>'
                  f'<div class="srcs">{body}</div></section>')
    brief = f'<div class="brief">{brief}</div>' if brief else ""

    # 메모 — 「무엇을 왜 바꿨나」·「아직 결정이 필요한 것」
    notes = ""
    for nb in spec.get("notes") or []:
        li = "".join(f"<li>{t}</li>" for t in nb["items"])
        notes += (f'<section class="memo"><h2>{nb["title"]}'
                  + (f' <em>{nb["sub"]}</em>' if nb.get("sub") else "")
                  + f'</h2><ul>{li}</ul></section>')
    notes = f'<div class="memos">{notes}</div>' if notes else ""

    hint = spec.get("hint") or (
        "칸을 직접 고치세요. 줄바꿈은 <b>엔터</b>로 넣으면 됩니다 — 복사할 때 <code>//</code> 로 접힙니다. "
        "고친 칸은 파랗게 표시되고 맨 위 <b>고친 칸</b>에 전후가 모입니다. "
        "다 되면 <b>고친 것만 복사</b>를 눌러 그대로 붙여넣어 주세요.")

    html = f"""<title>{spec['title']}</title>
<style>{CSS}</style>

<header><div class="bar">
  <h1><span class="kick">{spec.get('kicker', '워딩 고치기')}</span>{spec['title']}</h1>
  <span class="tally"><b id="nEdit">0</b>칸 고침</span>
  <button class="ghost" id="reset" disabled>전부 되돌리기</button>
  <button class="primary" data-copy>근거 + 수정본 복사</button>
</div></header>

<div class="wrap">
  <p class="hint">{hint}</p>
  {notes}
  {brief}

  <section id="sum" hidden>
    <div class="cap"><h2>고친 칸 <span id="sumN">0</span></h2>
      <span>위가 본래, 아래가 고친 것</span></div>
    <ol id="sumList"></ol>
  </section>

  <div id="app"></div>

  <section id="full">
    <div class="cap">
      <h2>대본 전문</h2>
      <span class="note">고치는 대로 여기가 바뀝니다 — 시청자가 받는 순서 그대로예요</span>
      <button class="ghost" type="button" data-copy-full>대본만 복사</button>
    </div>
    <textarea id="fullOut" readonly spellcheck="false"></textarea>
  </section>
</div>

<footer><div class="bar">
  <span class="tally" id="overMsg"></span>
  <button class="primary" data-copy>근거 + 수정본 복사</button>
</div></footer>
<div id="toast"></div>

<script>const DATA = {json.dumps(data, ensure_ascii=False)};</script>
<script>{JS}</script>
"""
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(html)
    kb = os.path.getsize(sys.argv[2]) / 1024
    print(f"✅ {sys.argv[2]} ({kb:.0f}KB · {len(rows)}장)")


if __name__ == "__main__":
    main()
