#!/usr/bin/env python3
"""결정판: 결정 카드를 탭 한 장(지금 고를 것 · 해야 할 일 · 나중에 고를 것 · 끝난 결정 · 참고)에 모은 페이지.
표준 라이브러리 + node(카드는 옆 폴더의 brief.js 가 그린다). 어느 고객 폴더에서나 돈다.

  python3 board.py init  [--title 제목] [--intro 글] [--todo-groups "이번 주,다음 미팅 전,언제든"] [--force]
  python3 board.py add   <스펙.json> --group "묶음 제목" [--note "어느 목적 · 원칙에서 나왔나"] [--ids D12,D13] [--later]
  python3 board.py add   <스펙.json> --groups '[["제목", ["D12","D13"], "설명", "now"], ["제목2", ["D14"], "무엇이 풀리면", "later"]]'
  python3 board.py close D12 --pick A [--note "덧붙일 말"] [--source 근거] [--date 11-13] [--no-log]
  python3 board.py close D12 --line "| 11-13 | 결정판 D12 → A: … | … |"
  python3 board.py move  D12 --to now|later [--group 제목] [--note 설명]
  python3 board.py regroup '[["제목", ["D12","D13"], "설명", "그림.png 또는 null", "그림 설명"], …]' [--base 폴더]
  python3 board.py term  "낱말" "뜻" ["우리 일에서 어디에 쓰이나"] [--section "AI · 기술"]
  python3 board.py lint  <스펙.json>     카드 스펙 꼴 점검(빠진 칸을 칸 이름으로만 알림). 끝 코드 0 · 1
  python3 board.py check                결정판 모양 점검(게시 전에). 끝 코드 0 · 1
  python3 board.py list                 판마다 결정 번호(글은 찍지 않음)

어느 명령에나: [--root 고객 폴더] [--board 결정판.html] [--log 결정기록.md] [--config 설정.json]
설정은 <고객 폴더>/.claude/decision-board.json(init 이 만든다):
  {"board": "artifact/decision-board.html", "log": "docs/decisions.md", "log_heading": "## 정한 것",
   "log_before": null, "title": "결정판", "todo_groups": [...], "pages": "artifact/pages.json", "shot_deny_ports": []}
  log_before 는 정규식. 주면 기록 줄을 그 줄 앞에 넣는다(없으면 log_heading 아래 표의 끝에).
고객 폴더는 --root, 없으면 지금 폴더에서 위로 올라가며 .claude/decision-board.json 이나 .git 이 있는 곳.
brief.js 는 이 폴더의 ../brief.js, 다른 판을 쓰려면 BRIEF_JS=<경로>.
결정 글은 터미널에 찍지 않는다. 결과는 번호와 개수만.
"""
import argparse
import base64
import datetime
import html as _html
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BRIEF_JS = os.path.normpath(os.path.join(HERE, "..", "brief.js"))
CONFIG_REL = os.path.join(".claude", "decision-board.json")
DEFAULTS = {
    "board": "artifact/decision-board.html",
    "log": "docs/decisions.md",
    "log_heading": "## 정한 것",
    "log_before": None,
    "title": "결정판",
    "intro": "고르면 바로 저에게 옵니다. 모르는 것은 카드 아래 칸에 물어 주세요. 어려운 말은 참고 탭의 용어집에 있습니다.",
    "todo_groups": ["이번 주", "다음 미팅 전", "언제든"],
    "pages": "artifact/pages.json",
    "shot_deny_ports": [],
}
PANELS = ["now", "todo", "later", "done", "ref"]
ID = r"[A-Za-z][A-Za-z0-9_-]*"
PANELS_END = "<!-- panels:end -->"
CARD_END = "</section></details>"
PLACEHOLDER_ROW = re.compile(r"^\|\s*<[^>]*>\s*\|")


class BoardError(Exception):
    pass


def esc(s):
    return _html.escape(str(s or ""), quote=True)


# ── 자리와 설정 ───────────────────────────────────────────────────────

def find_root(start=None):
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, CONFIG_REL)) or os.path.exists(os.path.join(d, ".git")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.abspath(start or os.getcwd())
        d = up


def load_config(root, path=None):
    cfg = dict(DEFAULTS)
    p = path or os.path.join(root, CONFIG_REL)
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


class Ctx:
    def __init__(self, root=None, board=None, log=None, config=None):
        self.root = os.path.abspath(root) if root else find_root()
        self.cfg = load_config(self.root, config)
        self.board = self._abs(board or self.cfg["board"])
        self.log = self._abs(log or self.cfg["log"])

    def _abs(self, p):
        return p if os.path.isabs(p) else os.path.join(self.root, p)

    def rel(self, p):
        return os.path.relpath(p, self.root)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, text):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def run_brief(spec, base):
    """스펙(dict) → brief.js 가 그린 HTML 글. 그림 경로는 base 기준."""
    brief = os.environ.get("BRIEF_JS") or BRIEF_JS
    if not os.path.isfile(brief):
        raise BoardError("brief.js 가 없습니다: %s" % brief)
    spec = dict(spec, base=base)
    with tempfile.TemporaryDirectory(prefix="board-") as t:
        sp, out = os.path.join(t, "spec.json"), os.path.join(t, "out.html")
        write(sp, json.dumps(spec, ensure_ascii=False))
        r = subprocess.run(["node", brief, sp, out], capture_output=True, text=True)
        if r.returncode != 0:
            raise BoardError("brief.js 가 멈췄습니다: " + (r.stderr.strip().splitlines() or ["?"])[-1][:300])
        return read(out)


# ── 결정판 안의 자리 ──────────────────────────────────────────────────

def panel_open(h, name):
    m = re.search(r'<div class="panel" id="p-%s"[^>]*>' % name, h)
    if not m:
        raise BoardError("결정판에 %s 판이 없습니다(board.py init 으로 만든 판인가요?)" % name)
    return m.end()


def panel_close(h, name):
    """판 안쪽의 끝(그 판을 닫는 </div> 자리)."""
    for nxt in PANELS[PANELS.index(name) + 1:]:
        m = re.search(r'<div class="panel" id="p-%s"' % nxt, h)
        if m:
            return h.rindex("</div>", 0, m.start())
    k = h.find(PANELS_END)
    if k < 0:
        raise BoardError("판 끝 표시(%s)가 없습니다" % PANELS_END)
    return h.rindex("</div>", 0, k)


def card_ids(h, name=None):
    seg = h[panel_open(h, name):panel_close(h, name)] if name else h
    return re.findall(r'<details class="dw" id="w-(%s)"' % ID, seg)


def card_span(h, i):
    a = h.find('<details class="dw" id="w-%s"' % i)
    if a < 0:
        raise BoardError("결정판에 %s 카드가 없습니다" % i)
    return a, h.index(CARD_END, a) + len(CARD_END)


def panel_of(h, i):
    a = card_span(h, i)[0]
    for name in PANELS:
        try:
            if panel_open(h, name) <= a < panel_close(h, name):
                return name
        except BoardError:
            continue
    return None


def card_html(section, i):
    """brief.js 의 결정 한 장(section) → 접힌 카드(제목 · 추천 · 고름 표시만 보임)."""
    section = section.replace("점수에 미치는 힘", "효과")
    q = re.search(r"<h2>(.*?)</h2>", section, re.S).group(1)
    r = re.search(r'<div class="opt rec"[^>]*>\s*<div class="lab"><b>(.*?)</b>', section, re.S)
    rec = '<span class="sr">추천 %s</span>' % r.group(1) if r else ""
    return ('<details class="dw" id="w-%s"><summary><span class="sid">%s</span><span class="sq">%s</span>'
            '<span class="sp" data-pick="%s"></span><span class="chev" aria-hidden="true">›</span>%s</summary>%s</details>'
            % (i, i, q, i, rec, section))


def allrec_btn(ids):
    return '<button type="button" class="allrec" data-ids="%s">이 묶음 전부 추천대로</button>' % ",".join(ids)


def group_head(title, note, ids, panel):
    btn = allrec_btn(ids) if panel == "now" and len(ids) > 1 else ""
    return '<div class="gt"><h2 class="gh">%s</h2>%s</div><p class="gn">%s</p>' % (esc(title), btn, esc(note))


def insert_cards(h, panel, title, note, cards):
    """cards: [(id, 카드 글)]. 같은 제목의 묶음이 판에 있으면 그 묶음 끝에, 없으면 판 끝에 새 묶음으로."""
    if not cards:
        return h
    ids = [i for i, _ in cards]
    body = "".join(c for _, c in cards)
    a, b = panel_open(h, panel), panel_close(h, panel)
    if title:
        head = '<div class="gt"><h2 class="gh">%s</h2>' % esc(title)
        k = h.find(head, a, b)
        if k >= 0:
            nxt = h.find('<div class="gt">', k + len(head), b)
            end = nxt if nxt >= 0 else b
            h = h[:end] + body + h[end:]
            return fix_allrec_group(h, k, panel)
        return h[:b] + group_head(title, note, ids, panel) + body + h[b:]
    return h[:b] + body + h[b:]


def fix_allrec_group(h, k, panel):
    """k 자리 묶음 머리의 「전부 추천대로」 단추를 그 묶음의 지금 카드로 다시 맞춘다."""
    m = re.compile(r'<div class="gt"><h2 class="gh">[^<]*</h2>(?:<button[^>]*>[^<]*</button>)?</div>').match(h, k)
    if not m:
        return h
    end = h.find('<div class="gt">', m.end(), panel_close(h, panel))
    end = end if end >= 0 else panel_close(h, panel)
    ids = re.findall(r'<details class="dw" id="w-(%s)"' % ID, h[m.end():end])
    head = re.match(r'<div class="gt"><h2 class="gh">[^<]*</h2>', m.group(0)).group(0)
    new = head + (allrec_btn(ids) if panel == "now" and len(ids) > 1 else "") + "</div>"
    return h[:k] + new + h[m.end():]


def tidy(h):
    """빈 묶음 머리를 지우고, 단추 · 숫자 · 목록을 판에 있는 카드에 맞춘다."""
    h = re.sub(r'<div class="gt"><h2 class="gh">[^<]*</h2>(?:<button[^>]*>[^<]*</button>)?</div><p class="gn">[^<]*</p>'
               r'(?=<div class="gt">|</div><div class="panel"|</div>' + re.escape(PANELS_END) + ")", "", h)
    for panel in ("now", "later"):
        k = panel_open(h, panel)
        while True:
            k = h.find('<div class="gt">', k, panel_close(h, panel))
            if k < 0:
                break
            h = fix_allrec_group(h, k, panel)
            k += 1
    now, later = card_ids(h, "now"), card_ids(h, "later")
    h, n = re.subn(r"var NOW = \[[^\]]*\]", "var NOW = " + json.dumps(now), h)
    if n != 1:
        raise BoardError("결정판 스크립트에 NOW 목록이 없습니다")
    h = re.sub(r'(id="b-now">)\d*(<)', r"\g<1>%d\2" % len(now), h, count=1)
    h = re.sub(r'(data-tab="later"[^>]*>[^<]*<span class="bd"[^>]*>)\d*(<)', r"\g<1>%d\2" % len(later), h, count=1)
    done = h.count('<section class="d" id=', *past_span(h)) if past_span(h) else 0
    h = re.sub(r"<summary>끝난 결정 \d+개 펼치기</summary>", "<summary>끝난 결정 %d개 펼치기</summary>" % done, h, count=1)
    ds = [d["id"] for d in get_ds(h)]
    h = re.sub(r'(<pre id="copy">)[^<]*(</pre>)', lambda m: m.group(1) + esc(", ".join(i + "-?" for i in ds)) + m.group(2), h, count=1)
    return h


def past_span(h):
    m = re.search(r'<details class="past">', h)
    if not m:
        return None
    return m.start(), panel_close(h, "done")


def get_ds(h):
    m = re.search(r"var DS = (\[.*?\]);\n", h, re.S)
    if not m:
        raise BoardError("결정판 스크립트에 DS 목록이 없습니다")
    return json.loads(m.group(1))


def set_ds(h, ds):
    m = re.search(r"var DS = (\[.*?\]);\n", h, re.S)
    return h[:m.start(1)] + json.dumps(ds, ensure_ascii=False) + h[m.end(1):]


def swap_v2(h, new):
    """brief.js 의 그림 카드 · 질문하기 블록(style · script data-brief="v2")을 결정판에 한 벌만, 새 것으로."""
    for tag in ("style", "script"):
        m = re.search(r'<%s data-brief="v2">.*?</%s>' % (tag, tag), new, re.S)
        if not m:
            continue
        blk = m.group(0)
        old = re.search(r'<%s data-brief="v2">.*?</%s>' % (tag, tag), h, re.S)
        if old:
            h = h[:old.start()] + blk + h[old.end():]
        elif tag == "style":
            k = h.index("</style>") + len("</style>")
            h = h[:k] + "\n" + blk + h[k:]
        else:
            k = h.find("<!-- ax-folder:start -->")
            k = k if k >= 0 else len(h)
            h = h[:k] + blk + "\n" + h[k:]
    return h


# ── 명령 ──────────────────────────────────────────────────────────────

BOARD_CSS = """
[hidden]{display:none!important}
.tabs{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--bg);display:flex;gap:2px;overflow-x:auto;border-bottom:1px solid var(--line);margin-bottom:-12px}
.tabs button{background:none;border:0;border-bottom:3px solid transparent;padding:10px 12px;min-height:44px;font:inherit;font-weight:600;color:var(--muted);white-space:nowrap;cursor:pointer}
.tabs button[aria-selected="true"]{color:var(--fg);border-bottom-color:var(--accent)}
.tabs button:focus-visible,.subtabs button:focus-visible,.dw>summary:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.bd{font-size:13px;font-weight:700;color:var(--accent)}
.bd:empty{display:none}
.dbline{font-size:13px}
.panel{display:flex;flex-direction:column;gap:8px;min-width:0}
.gt{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;justify-content:space-between;margin-top:16px}
.gt .gh{margin:0}
.panel>.gt:first-of-type{margin-top:4px}
.gh{font-size:16px;color:var(--fg)}
.gn{color:var(--muted);font-size:14.5px}
.gn:empty{display:none}
.panel>p.empty:has(~ details.dw){display:none}
.allrec{background:var(--surface);border:1px solid var(--ok);color:var(--ok);border-radius:999px;padding:5px 12px;min-height:34px;font:inherit;font-size:13.5px;font-weight:600;cursor:pointer}
.allrec:disabled{opacity:.6;cursor:default}
.dw{background:var(--surface);border:1px solid var(--line);border-radius:10px;min-width:0}
.dw.picked{border-color:var(--ok)}
.dw>summary{list-style:none;cursor:pointer;padding:11px 14px;display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;gap:0 10px;align-items:baseline}
.dw>summary::-webkit-details-marker{display:none}
.sid{font-family:var(--mono);font-size:13px;font-weight:700;color:var(--accent)}
.sq{font-weight:600;line-height:1.45}
.sp{color:var(--ok);font-size:13.5px;font-weight:700;white-space:nowrap}
.chev{color:var(--muted);transition:transform .15s}
.dw[open] .chev{transform:rotate(90deg)}
.sr{grid-column:2/-1;color:var(--muted);font-size:13.5px}
.dw>.d{border:0;border-top:1px solid var(--line);border-radius:0;background:none}
.dw>.d .head .id,.dw>.d .head h2{display:none}
.todo,.gloss{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px;display:flex;flex-direction:column;gap:8px;min-width:0}
.todo h2,.gloss h2{font-size:18px}
.subtabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}
.subtabs button{background:none;border:1px solid var(--line);border-radius:999px;padding:6px 12px;min-height:36px;font:inherit;font-size:14px;color:var(--muted);cursor:pointer}
.subtabs button[aria-selected="true"]{background:var(--accent-soft);border-color:var(--accent);color:var(--fg);font-weight:600}
.trow{display:flex;gap:10px;align-items:flex-start;justify-content:space-between;border-top:1px solid var(--line);padding:8px 0}
.trow.on span{color:var(--muted);text-decoration:line-through}
.tfin{font:inherit;font-size:13.5px;font-weight:600;padding:4px 12px;min-height:34px;border-radius:999px;border:1px solid var(--accent);background:var(--surface);color:var(--accent);cursor:pointer;white-space:nowrap}
.tn{font-size:14px;color:var(--muted)}
.tmsg{font-size:13.5px;color:var(--accent);min-height:1.2em}
.past>summary{cursor:pointer;font-weight:600;padding:8px 0}
details.past{display:flex;flex-direction:column;gap:14px}
.gloss h3{font-size:15px;margin-top:6px}
dl.gl{margin:0;display:flex;flex-direction:column}
dl.gl>div{display:grid;grid-template-columns:minmax(110px,170px) minmax(0,1.2fr) minmax(0,1fr);gap:4px 14px;padding:7px 0;border-top:1px solid var(--line)}
dl.gl dt{font-weight:700}
dl.gl dd{margin:0}
dl.gl dd.our{color:var(--muted)}
@media (max-width:640px){dl.gl>div{grid-template-columns:minmax(0,1fr)}}
@media (prefers-reduced-motion:reduce){.chev{transition:none}}
"""

BOARD_JS = """
(function(){
  var tabs=[].slice.call(document.querySelectorAll(".tabs [data-tab]"));
  function show(t){tabs.forEach(function(b){var on=b.dataset.tab===t;b.setAttribute("aria-selected",String(on));document.getElementById("p-"+b.dataset.tab).hidden=!on});try{localStorage.setItem("tab",t)}catch(e){}}
  tabs.forEach(function(b){b.addEventListener("click",function(){show(b.dataset.tab)})});
  var t="now";try{t=localStorage.getItem("tab")||"now"}catch(e){}
  if(!document.getElementById("p-"+t))t="now";show(t);
  document.addEventListener("click",function(ev){
    var b=ev.target.closest&&ev.target.closest(".allrec");if(!b)return;
    var ids=b.dataset.ids.split(","),k=0;b.disabled=true;b.textContent="보내는 중입니다";
    (function next(){
      if(k>=ids.length){b.textContent="보냈습니다";return}
      var id=ids[k++],sp=document.querySelector('[data-pick="'+id+'"]'),e=document.querySelector('.opt.rec[data-d="'+id+'"] .choose');
      if(e&&sp&&!sp.textContent)e.click();
      setTimeout(next,600);
    })();
  });
})();
(function(){
  var GROUPS=__GROUPS__.concat(["끝남"]),cur=GROUPS[0];try{cur=localStorage.getItem("todotab")||cur}catch(e){}
  var box=document.getElementById("todo-list"),st=document.getElementById("todo-state");
  if(!box||!st)return;
  var msg=document.createElement("p");msg.className="tmsg";msg.setAttribute("role","status");box.parentNode.insertBefore(msg,box);
  if(!(window.claude&&window.claude.use)){st.textContent="이 창에서는 보이지 않습니다. claude.ai에서 열어 주세요.";return}
  var slow=setTimeout(function(){st.textContent="할 일을 아직 못 불러왔습니다."},10000);
  var items=[],sig="",busy={},db=null;
  function inG(x,g){return g==="끝남"?!!x.done:(!x.done&&(GROUPS.indexOf(x.group)>=0?x.group:GROUPS[GROUPS.length-2])===g)}
  function draw(){
    box.textContent="";
    var nav=document.createElement("div");nav.className="subtabs";nav.setAttribute("role","tablist");
    GROUPS.forEach(function(g){
      var b=document.createElement("button");b.type="button";b.setAttribute("role","tab");b.setAttribute("aria-selected",String(g===cur));
      b.dataset.g=g;b.textContent=g+" "+items.filter(function(x){return inG(x,g)}).length;nav.appendChild(b);
    });
    box.appendChild(nav);
    var rows=items.filter(function(x){return inG(x,cur)}).sort(function(a,b){return (a.order||0)-(b.order||0)});
    if(!rows.length){var e0=document.createElement("p");e0.className="muted";e0.textContent="여기는 비어 있습니다.";box.appendChild(e0)}
    rows.forEach(function(x){
      var l=document.createElement("div");l.className="trow"+(x.done?" on":"");
      var s=document.createElement("span");s.textContent=x.text||"";
      if(x.url&&/^https:\\/\\//.test(x.url)){var a=document.createElement("a");a.href=x.url;a.target="_blank";a.rel="noopener";a.textContent=" 열기";s.appendChild(a)}
      if(x.note){var n=document.createElement("div");n.className="tn";n.textContent=x.note;s.appendChild(n)}
      var b=document.createElement("button");b.type="button";b.className="tfin";b.dataset.id=x.id;
      b.textContent=busy[x.id]?"저장 중":(x.done?"되돌리기":"끝냄");b.disabled=!!busy[x.id];
      l.appendChild(s);l.appendChild(b);box.appendChild(l);
    });
  }
  async function finish(id){
    var x=items.filter(function(v){return v.id===id})[0];if(!x||busy[id]||!db)return;
    var y={};Object.keys(x).forEach(function(k){if(k!=="id")y[k]=x[k]});y.done=!x.done;y.at=new Date().toISOString();
    busy[id]=true;msg.textContent="저장 중입니다.";draw();
    var t=setTimeout(function(){if(busy[id]){busy[id]=false;msg.textContent="응답이 없습니다. 다시 눌러 주세요.";draw()}},8000);
    try{await db.doc("todos/"+id).set(y);clearTimeout(t);busy[id]=false;msg.textContent=(y.done?"끝남으로 옮겼습니다: ":"되돌렸습니다: ")+(x.text||"");}
    catch(e){clearTimeout(t);busy[id]=false;msg.textContent="저장되지 않았습니다("+((e&&(e.code||e.message))||"까닭 모름")+"). 다시 눌러 주세요.";}
    draw();
  }
  box.addEventListener("click",function(ev){
    var b=ev.target.closest&&ev.target.closest("button");if(!b||!box.contains(b))return;
    if(b.dataset.g){cur=b.dataset.g;try{localStorage.setItem("todotab",cur)}catch(e){}draw();return}
    if(b.dataset.id){finish(b.dataset.id)}
  });
  window.claude.use("db").then(function(d){
    db=d;
    if(!db){clearTimeout(slow);st.textContent="이 창에서는 보이지 않습니다.";return}
    db.collection("todos").onSnapshot(function(snap){
      clearTimeout(slow);
      var next=snap.docs.map(function(d){var x=Object.assign({},d.data()||{});x.id=d.id;return x}).sort(function(a,b){return a.id<b.id?-1:1});
      var s=JSON.stringify(next);if(s===sig)return;sig=s;items=next;
      var bt=document.getElementById("b-todo");if(bt)bt.textContent=items.filter(function(x){return !x.done}).length;
      st.textContent=items.length?"":"지금 해야 할 일은 없습니다.";st.hidden=!!items.length;
      draw();
    },function(){clearTimeout(slow);st.textContent="할 일을 불러오지 못했습니다."});
  },function(){clearTimeout(slow);st.textContent="할 일을 불러오지 못했습니다."});
})();
"""

PAINT_HOOK = '''
    var NOW = [], left = NOW.filter(function(i){ return !state[i]; }).length, bn = document.getElementById("b-now");
    if (bn) bn.textContent = left;
    document.querySelectorAll("[data-pick]").forEach(function(e){ var c = state[e.dataset.pick]; e.textContent = c ? "고름 " + c.choice : ""; var w = e.closest("details"); if (w) w.classList.toggle("picked", !!c); });'''


def cmd_init(ctx, a):
    if os.path.exists(ctx.board) and not a.force:
        raise BoardError("결정판이 이미 있습니다: %s (새로 만들려면 --force)" % ctx.rel(ctx.board))
    title = a.title or ctx.cfg["title"]
    intro = a.intro or ctx.cfg["intro"]
    groups = [g.strip() for g in a.todo_groups.split(",") if g.strip()] if a.todo_groups else list(ctx.cfg["todo_groups"])
    h = run_brief({"title": title, "intro": intro, "decisions": [],
                   "handoff": "버튼을 누르면 그 결정이 바로 갑니다. 위 상태 줄이 '바로 가지 않음'이면 채팅에 'D12 → A' 처럼 적어 주세요."},
                  ctx.root)
    h = re.sub(r'\s*<div class="legend">.*?</div>', "", h, count=1, flags=re.S)
    summary = re.search(r'<section class="summary">.*?</section>', h, re.S).group(0)
    h = h.replace(summary, "", 1)                     # 요약은 끝난 결정 판 안으로 옮긴다
    bar = re.search(r'<div class="bar">.*?</div>\n', h, re.S)
    tabs = ('<b id="count" hidden>0</b><nav class="tabs" role="tablist" aria-label="결정판 보기">'
            '<button type="button" role="tab" data-tab="now">지금 고를 것 <span class="bd" id="b-now">0</span></button>'
            '<button type="button" role="tab" data-tab="todo">해야 할 일 <span class="bd" id="b-todo"></span></button>'
            '<button type="button" role="tab" data-tab="later">나중에 고를 것 <span class="bd" id="b-later">0</span></button>'
            '<button type="button" role="tab" data-tab="done">끝난 결정</button>'
            '<button type="button" role="tab" data-tab="ref">참고</button></nav>'
            '<p id="dbstate" class="muted dbline"></p>\n')
    panels = ('<div class="panel" id="p-now"><p class="gn">초록 테두리가 추천입니다. 카드를 누르면 그림과 선택지가 펼쳐집니다.</p>'
              '<p class="gn empty">지금 고를 것은 없습니다.</p></div>'
              '<div class="panel" id="p-todo" hidden><section class="todo" id="todo"><h2>해야 할 일</h2>'
              '<p class="muted" id="todo-state">불러오는 중입니다.</p><div id="todo-list"></div></section></div>'
              '<div class="panel" id="p-later" hidden><p class="gn">지금 고르지 않으셔도 되는 결정입니다. 묶음마다 무엇이 풀리면 고르는지 적었습니다.</p></div>'
              '<div class="panel" id="p-done" hidden><details class="past"><summary>끝난 결정 0개 펼치기</summary></details>'
              + summary + '</div>'
              '<div class="panel" id="p-ref" hidden><section class="gloss" id="gloss"><h2>용어집</h2>'
              '<p class="muted">어려운 말의 뜻과 우리 일에서 어디에 쓰이는지입니다.</p></section></div>' + PANELS_END + "\n")
    h = h[:bar.start()] + tabs + panels + h[bar.end():]
    hook = 'document.getElementById("count").textContent = n;'
    if hook not in h:
        raise BoardError("brief.js 의 모양이 바뀌었습니다(count 줄이 없음)")
    h = h.replace(hook, hook + PAINT_HOOK, 1)
    h = h.replace('var st = document.getElementById("dbstate");', 'var st = document.getElementById("dbstate") || {};', 1)
    k = h.index('<style data-brief="v2">')
    h = h[:k] + '<style data-board="v1">' + BOARD_CSS + "</style>\n" + h[k:]
    k = h.index('<script data-brief="v2">')
    h = h[:k] + '<script data-board="v1">' + BOARD_JS.replace("__GROUPS__", json.dumps(groups, ensure_ascii=False)) + "</script>\n" + h[k:]
    write(ctx.board, tidy(h))
    cfg_path = os.path.join(ctx.root, CONFIG_REL)
    if not os.path.isfile(cfg_path):
        write(cfg_path, json.dumps({"board": ctx.rel(ctx.board), "log": ctx.rel(ctx.log), "log_heading": ctx.cfg["log_heading"],
                                    "todo_groups": groups, "shot_deny_ports": ctx.cfg["shot_deny_ports"]},
                                   ensure_ascii=False, indent=2) + "\n")
        print("설정을 만들었습니다: %s" % ctx.rel(cfg_path))
    print("결정판을 만들었습니다: %s" % ctx.rel(ctx.board))


def parse_groups(a, spec_ids):
    if a.groups:
        gs = json.loads(a.groups)
        out = []
        for g in gs:
            title, ids, note = g[0], g[1], (g[2] if len(g) > 2 else "")
            panel = g[3] if len(g) > 3 else "now"
            if panel not in ("now", "later"):
                raise BoardError("묶음의 판은 now 나 later: %s" % panel)
            out.append((title, ids, note, panel))
        return out
    ids = [x.strip() for x in a.ids.split(",") if x.strip()] if a.ids else spec_ids
    return [(a.group or "", ids, a.note or "", "later" if a.later else "now")]


def lint_spec(spec):
    """카드 스펙 꼴: 질문 한 줄 · 결정 그림 · 선택지마다 그림 · 장면 예시 · 위험 · 추천 하나와 까닭 · after · disproof · ask_hint.
    → 빠진 칸 목록(결정 번호와 칸 이름만, 글은 담지 않음)."""
    out = []
    for d in spec.get("decisions", []):
        i = d.get("id", "?")
        q = d.get("question") or ""
        if not q.strip() or "\n" in q:
            out.append("%s: question 은 한 줄" % i)
        elif len(q) > 60:
            out.append("%s: question 이 %d자(한 줄로 줄이기)" % (i, len(q)))
        if not d.get("story"):
            out.append("%s: story(쉽게 말하면: 중고등학생에게 설명하듯 지금 일과 고를 것)" % i)
        if not d.get("picture"):
            out.append("%s: picture(이 결정이 화면에서 바꾸는 것)" % i)
        opts = d.get("options") or []
        if not 2 <= len(opts) <= 3:
            out.append("%s: 선택지는 2~3개(지금 %d)" % (i, len(opts)))
        recs = [o for o in opts if o.get("recommended")]
        if len(recs) != 1:
            out.append("%s: recommended 는 하나(지금 %d)" % (i, len(recs)))
        for o in opts:
            k = "%s %s" % (i, o.get("key", "?"))
            for f, what in (("picture", "고르면 화면이 어떻게 보이나"), ("story", "고르면 실제로 흘러가는 순서"), ("example", "장면 예시"), ("risk", "위험")):
                if not o.get(f):
                    out.append("%s: %s(%s)" % (k, f, what))
            if o.get("recommended") and not (o.get("reason") or o.get("reason_line")):
                out.append("%s: reason(추천 까닭)" % k)
        if not d.get("after"):
            out.append("%s: after(고르면 바로 일어나는 일)" % i)
        dp = d.get("disproof") or {}
        if not (dp.get("signal") and dp.get("check")):
            out.append("%s: disproof(틀렸으면 보일 신호 · 가장 싼 확인)" % i)
        if d.get("ask") is not False and spec.get("ask") is not False and not d.get("ask_hint"):
            out.append("%s: ask_hint(질문 칸 예시)" % i)
    return out


def cmd_lint(ctx, a):
    miss = lint_spec(json.loads(read(a.spec)))
    for m in miss:
        print("빠짐 " + m)
    print("스펙 꼴: 빠진 칸 %d" % len(miss))
    return 1 if miss else 0


def cmd_add(ctx, a):
    spec_path = os.path.abspath(a.spec)
    spec = json.loads(read(spec_path))
    spec_ids = [d["id"] for d in spec.get("decisions", [])]
    groups = parse_groups(a, spec_ids)
    ids = [i for g in groups for i in g[1]]
    miss = [i for i in ids if i not in spec_ids]
    if miss:
        raise BoardError("스펙에 없는 결정: %s" % ", ".join(miss))
    if len(set(ids)) != len(ids):
        raise BoardError("묶음에 같은 결정이 두 번 있습니다")
    for i in ids:
        if not re.fullmatch(ID, i):
            raise BoardError("결정 번호 꼴이 아닙니다: %s" % i)
    sub = dict(spec, decisions=[d for d in spec["decisions"] if d["id"] in ids])
    new = run_brief(sub, os.path.dirname(spec_path))
    h = read(ctx.board)
    h = swap_v2(h, new)

    def section(i):
        return re.search(r'<section class="d" id="%s">.*?</section>' % re.escape(i), new, re.S).group(0)

    redo = [i for i in ids if ('<details class="dw" id="w-%s"' % i) in h]
    for i in redo:                                   # 이미 열린 카드는 그 자리에서 새로 그린다
        s, e = card_span(h, i)
        h = h[:s] + card_html(section(i), i) + h[e:]
    fresh = [i for i in ids if i not in redo]
    for title, gi, note, panel in groups:
        h = insert_cards(h, panel, title, note, [(i, card_html(section(i), i)) for i in gi if i in fresh])
    ds = get_ds(h)
    nd = {x["id"]: x for x in json.loads(re.search(r"var DS = (\[.*?\]);\n", new, re.S).group(1))}
    ds = [nd.pop(x["id"], x) for x in ds] + [nd[i] for i in ids if i in nd]
    h = tidy(set_ds(h, ds))
    write(ctx.board, h)
    miss = lint_spec(sub)
    print("붙임 %s · 다시 그림 %s · 지금 %d · 나중 %d%s" % (",".join(fresh) or "-", ",".join(redo) or "-",
                                                   len(card_ids(h, "now")), len(card_ids(h, "later")),
                                                   " · 스펙 꼴에서 빠진 칸 %d(board.py lint)" % len(miss) if miss else ""))


def log_line(ctx, h, i, a):
    if a.line:
        return a.line.strip()
    if not a.pick:
        raise BoardError("기록 줄이 없습니다: --pick 이나 --line 을 주세요(기록을 안 남기려면 --no-log)")
    d = next((x for x in get_ds(h) if x["id"] == i), None)
    opt = next((o for o in (d or {}).get("options", []) if o["key"] == a.pick), None)
    if not opt:
        raise BoardError("%s 에 %s 선택지가 없습니다" % (i, a.pick))
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ").strip()
    what = "결정판 %s → %s: %s" % (i, a.pick, opt.get("label", ""))
    if a.note:
        what += ". " + a.note
    date = a.date or datetime.date.today().strftime("%m-%d")
    return "| %s | %s | %s |" % (date, cell(what), cell(a.source or "결정판(사용자가 고름)"))


def add_log(path, line, heading, before=None):
    t = read(path) if os.path.isfile(path) else ""
    lines = t.split("\n")
    if before:
        rx = re.compile(before)
        k = next((n for n, l in enumerate(lines) if rx.search(l)), None)
        if k is not None:                            # 없으면 아래(제목 밑 표의 끝)로
            lines.insert(k, line)
            write(path, "\n".join(lines))
            return
    hk = next((n for n, l in enumerate(lines) if l.strip() == heading.strip()), None)
    if hk is None:
        tail = "" if t.endswith("\n") or not t else "\n"
        write(path, t + tail + "\n%s\n\n| 날짜 | 무엇 | 근거 |\n|---|---|---|\n%s\n" % (heading, line))
        return
    n = hk + 1
    while n < len(lines) and not lines[n].startswith("|"):
        if lines[n].startswith("#"):
            break
        n += 1
    if n >= len(lines) or not lines[n].startswith("|"):
        lines[hk + 1:hk + 1] = ["", "| 날짜 | 무엇 | 근거 |", "|---|---|---|", line]
        write(path, "\n".join(lines))
        return
    end = n
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    body = list(range(n + 2, end))                  # 머리 줄과 |---| 다음부터
    if body and all(PLACEHOLDER_ROW.match(lines[k]) for k in body):
        lines[n + 2:end] = [line]                    # 틀의 꺾쇠 줄은 첫 기록으로 바꾼다
    else:
        lines.insert(end, line)
    write(path, "\n".join(lines))


def cmd_close(ctx, a):
    i = a.id
    h = read(ctx.board)
    line = None if a.no_log else log_line(ctx, h, i, a)
    s, e = card_span(h, i)
    w = h[s:e]
    sec = re.search(r'<section class="d" id="%s">.*</section>' % re.escape(i), w, re.S).group(0)
    sec = re.sub(r'\s*<div class="ask" data-d="%s">.*?<p class="ask-off">[^<]*</p></div>' % re.escape(i), "", sec, flags=re.S)
    h = h[:s] + h[e:]
    m = re.search(r"<summary>끝난 결정 \d+개 펼치기</summary>", h)
    if not m:
        raise BoardError("끝난 결정 칸이 없습니다")
    h = h[:m.end()] + sec + h[m.end():]
    h = tidy(h)
    write(ctx.board, h)
    if line:
        add_log(ctx.log, line, ctx.cfg["log_heading"], ctx.cfg.get("log_before"))
    print("닫음 %s · 지금 %d · 나중 %d%s" % (i, len(card_ids(h, "now")), len(card_ids(h, "later")),
                                         "" if a.no_log else " · 기록 한 줄: " + ctx.rel(ctx.log)))


def cmd_move(ctx, a):
    h = read(ctx.board)
    s, e = card_span(h, a.id)
    w = h[s:e]
    h = tidy(h[:s] + h[e:])
    h = tidy(insert_cards(h, a.to, a.group or "", a.note or "", [(a.id, w)]))
    write(ctx.board, h)
    print("옮김 %s → %s · 지금 %d · 나중 %d" % (a.id, a.to, len(card_ids(h, "now")), len(card_ids(h, "later"))))


def cmd_regroup(ctx, a):
    groups = json.loads(a.groups)
    base = os.path.abspath(a.base) if a.base else ctx.root
    h = read(ctx.board)
    p0, p1 = panel_open(h, "now"), panel_close(h, "now")
    seg = h[p0:p1]
    cards = {}
    for i in card_ids(h, "now"):
        s, e = card_span(h, i)
        cards[i] = h[s:e]
    want = [i for g in groups for i in g[1]]
    if sorted(want) != sorted(cards):
        raise BoardError("지금 판의 카드와 묶음이 다릅니다(빠짐 %s · 없는 것 %s)"
                         % (",".join(sorted(set(cards) - set(want))) or "-", ",".join(sorted(set(want) - set(cards))) or "-"))
    lead = "".join(re.findall(r'<p class="gn(?: empty)?">[^<]*</p>', seg.split('<div class="gt">')[0].split("<details")[0]))
    out = [lead]
    for g in groups:
        title, ids, note = g[0], g[1], g[2] if len(g) > 2 else ""
        pic, cap = (g[3] if len(g) > 3 else None), (g[4] if len(g) > 4 else "")
        out.append(group_head(title, note, ids, "now"))
        if pic:
            p = pic if os.path.isabs(pic) else os.path.join(base, pic)
            ext = os.path.splitext(p)[1].lower()
            mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext)
            if not mime or not os.path.isfile(p):
                raise BoardError("묶음 그림이 없거나 꼴을 모릅니다: %s" % pic)
            data = base64.b64encode(open(p, "rb").read()).decode()
            out.append('<figure class="pic pic-main"><img src="data:%s;base64,%s" alt="%s" decoding="async"><figcaption>%s</figcaption></figure>'
                       % (mime, data, esc(cap), esc(cap)))
        out.extend(cards[i] for i in ids)
    h = tidy(h[:p0] + "".join(out) + h[p1:])
    write(ctx.board, h)
    print("다시 놓음: " + " / ".join("%d장" % len(g[1]) for g in groups))


def cmd_term(ctx, a):
    h = read(ctx.board)
    m = re.search(r'<section class="gloss"[^>]*>.*?</section>', h, re.S)
    if not m:
        raise BoardError("용어집 칸이 없습니다")
    g = m.group(0)
    row = "<div><dt>%s</dt><dd>%s</dd>%s</div>" % (esc(a.word), esc(a.meaning), '<dd class="our">%s</dd>' % esc(a.ours) if a.ours else "")
    old = re.search(r"<div><dt>%s</dt>.*?</div>" % re.escape(esc(a.word)), g, re.S)
    if old:
        g = g[:old.start()] + row + g[old.end():]
        word = "고침"
    else:
        sec = esc(a.section)
        hm = re.search(r'<h3>%s</h3><dl class="gl">' % re.escape(sec), g)
        if hm:
            k = g.index("</dl>", hm.end())
            g = g[:k] + row + g[k:]
        else:
            k = g.rindex("</section>")
            g = g[:k] + '<h3>%s</h3><dl class="gl">%s</dl>' % (sec, row) + g[k:]
        word = "더함"
    h = h[:m.start()] + g + h[m.end():]
    write(ctx.board, h)
    print("용어 %s" % word)


def check_board(h):
    """→ (문제 목록, 알림 목록)."""
    bad, info = [], []
    for p in PANELS:
        n = len(re.findall(r'<div class="panel" id="p-%s"' % p, h))
        if n != 1:
            bad.append("%s 판이 %d개" % (p, n))
    if bad:
        return bad, info
    allc = card_ids(h)
    dup = sorted({i for i in allc if allc.count(i) > 1})
    if dup:
        bad.append("같은 카드가 두 번: " + ",".join(dup))
    now, later = card_ids(h, "now"), card_ids(h, "later")
    stray = sorted(set(allc) - set(now) - set(later))
    if stray:
        bad.append("지금 · 나중 판 밖의 카드: " + ",".join(stray))
    m = re.search(r"var NOW = (\[[^\]]*\])", h)
    if not m or json.loads(m.group(1)) != now:
        bad.append("NOW 목록이 지금 판과 다름(board.py 로 고치면 맞춰짐)")
    try:
        ds = [d["id"] for d in get_ds(h)]
    except BoardError as e:
        return bad + [str(e)], info
    if len(set(ds)) != len(ds):
        bad.append("DS 에 같은 결정이 두 번")
    nods = sorted(set(allc) - set(ds))
    if nods:
        bad.append("DS 에 없는 카드(고르기 버튼이 안 칠해짐): " + ",".join(nods))
    for d, o in re.findall(r'<button type="button" class="choose" data-d="(%s)" data-o="([^"]*)"' % ID, h):
        if d not in ds:
            bad.append("DS 에 없는 결정의 버튼: %s" % d)
            break
    for tag in ("style", "script"):
        n = len(re.findall(r'<%s data-brief="v2">' % tag, h))
        if n != 1:
            bad.append('%s data-brief="v2" 가 %d벌' % (tag, n))
    big = [len(x) * 3 // 4 // 1024 for x in re.findall(r"data:image/[a-z+]+;base64,([A-Za-z0-9+/=]+)", h)]
    over = [k for k in big if k > 200]
    if over:
        info.append("200KB 넘는 그림 %d장(가장 큰 것 %dKB). 줄이기를 권함" % (len(over), max(over)))
    size = len(h.encode("utf-8")) // 1024
    if size > 12 * 1024:
        bad.append("결정판이 %dKB 입니다(게시 한도 16MB 가까움)" % size)
    pics = len(re.findall(r'<figure class="pic', h))
    nopic = [i for i in now if '<figure class="pic' not in h[slice(*card_span(h, i))]]
    if nopic:
        info.append("그림 없는 지금 카드 %d장: %s(결정판은 그림 먼저)" % (len(nopic), ",".join(nopic)))
    info.append("지금 %d · 나중 %d · 끝남 %d · 그림 %d장 · %dKB" % (len(now), len(later),
                h.count('<section class="d" id=', *past_span(h)) if past_span(h) else 0, pics, size))
    return bad, info


def cmd_check(ctx, a):
    bad, info = check_board(read(ctx.board))
    for x in info:
        print(x)
    for x in bad:
        print("문제: " + x)
    return 1 if bad else 0


def cmd_list(ctx, a):
    h = read(ctx.board)
    for p in ("now", "later"):
        print("%s: %s" % ({"now": "지금", "later": "나중"}[p], ", ".join(card_ids(h, p)) or "-"))
    done = re.findall(r'<section class="d" id="(%s)">' % ID, h[slice(*past_span(h))]) if past_span(h) else []
    print("끝남: %s" % (", ".join(done) or "-"))


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="고객 폴더(없으면 위로 올라가며 찾음)")
    common.add_argument("--board", help="결정판 HTML(설정 board)")
    common.add_argument("--log", help="결정 기록 md(설정 log)")
    common.add_argument("--config", help="설정 JSON(기본 <고객 폴더>/.claude/decision-board.json)")
    ap = argparse.ArgumentParser(description="결정판 만들기 · 카드 붙이기 · 닫기", parents=[common])
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("init", parents=[common], help="빈 결정판 만들기")
    p.add_argument("--title")
    p.add_argument("--intro")
    p.add_argument("--todo-groups", help="해야 할 일 묶음(쉼표로)")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("add", parents=[common], help="스펙의 결정을 카드로 붙이기(있으면 다시 그림)")
    p.add_argument("spec")
    p.add_argument("--group", help="묶음 제목(같은 제목이 있으면 그 묶음에 이어 붙임)")
    p.add_argument("--note", help="묶음 설명: 어느 목적 · 원칙에서 나온 결정인지, 나중이면 무엇이 풀리면 고르는지")
    p.add_argument("--ids", help="붙일 결정(쉼표로, 없으면 스펙 전부)")
    p.add_argument("--later", action="store_true", help="나중에 고를 것 판에")
    p.add_argument("--groups", help='여러 묶음 JSON: [["제목", ["D1"], "설명", "now"|"later"], …]')
    p = sp.add_parser("close", parents=[common], help="고른 결정을 끝난 결정으로 옮기고 기록에 한 줄")
    p.add_argument("id")
    p.add_argument("--pick", help="고른 선택지(A · B · …). 선택지 이름은 결정판에서 읽는다")
    p.add_argument("--note", help="기록 줄에 덧붙일 말")
    p.add_argument("--source", help="기록 줄의 근거 칸(기본: 결정판(사용자가 고름))")
    p.add_argument("--date", help="기록 날짜(기본 오늘 MM-DD)")
    p.add_argument("--line", help="기록 줄을 통째로(| 날짜 | 무엇 | 근거 |)")
    p.add_argument("--no-log", action="store_true", help="기록 파일은 건드리지 않음")
    p = sp.add_parser("move", parents=[common], help="카드를 지금 ↔ 나중으로")
    p.add_argument("id")
    p.add_argument("--to", required=True, choices=["now", "later"])
    p.add_argument("--group")
    p.add_argument("--note")
    p = sp.add_parser("regroup", parents=[common], help="지금 판의 카드를 묶음과 차례로 다시 놓기")
    p.add_argument("groups", help='[["제목", ["D1","D2"], "설명", "그림 경로 또는 null", "그림 설명"], …]')
    p.add_argument("--base", help="묶음 그림 경로의 기준 폴더(기본 고객 폴더)")
    p = sp.add_parser("term", parents=[common], help="용어집에 낱말 더하기 · 고치기")
    p.add_argument("word")
    p.add_argument("meaning")
    p.add_argument("ours", nargs="?", help="우리 일에서 어디에 쓰이나")
    p.add_argument("--section", default="용어")
    p = sp.add_parser("lint", parents=[common], help="카드 스펙 꼴 점검")
    p.add_argument("spec")
    sp.add_parser("check", parents=[common], help="게시 전 모양 점검")
    sp.add_parser("list", parents=[common], help="판마다 결정 번호")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root, a.board, a.log, a.config)
    if a.cmd not in ("init", "lint") and not os.path.isfile(ctx.board):
        print("결정판이 없습니다: %s (먼저 board.py init)" % ctx.rel(ctx.board), file=sys.stderr)
        return 2
    try:
        return {"init": cmd_init, "add": cmd_add, "close": cmd_close, "move": cmd_move, "regroup": cmd_regroup,
                "term": cmd_term, "lint": cmd_lint, "check": cmd_check, "list": cmd_list}[a.cmd](ctx, a) or 0
    except BoardError as e:
        print("멈춤: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
