#!/usr/bin/env python3
"""claude.ai 에 올린 페이지들 맨 아래에 같은 폴더 링크 띠를 끼운다(결정판 · 현황판 · 학습 페이지를 오가게). 표준 라이브러리만.

  python3 nav.py <html 경로> --key <key>    아무 HTML 에나(claude.ai 에서 내려받은 사본에도)
  python3 nav.py --all [--skip key,key]      목록의 strip=true 이고 파일이 있는 것 전부
  python3 nav.py --check [--skip key,key]    파일마다 띠가 정확히 하나이고 지금 목록과 같은지
  python3 nav.py <html 경로> --key <key> --check   파일 하나만 확인
  python3 nav.py <html 경로> --remove          그 파일에서 띠를 뺀다(끼우기 전 글자로 돌아간다)
  어느 명령에나: [--root 고객 폴더] [--list 목록.json]

목록(pages.json) 자리: --list, 없으면 <고객 폴더>/.claude/decision-board.json 의 "pages", 없으면 artifact/pages.json.
  {"folder": "띠 머리 글", "home": "decision", "home_label": "← 결정판", "never": ["손대지 않을 파일 이름"],
   "pages": [{"key", "title", "url": "https://claude.ai/artifact/…", "group", "file": "고객 폴더 기준 경로 또는 빈 글",
              "strip": true|false, "why"?, "hold"?: "까닭", "online_only"?: "까닭", "width"?: 320~2000, "pad"?: 0~64}]}
띠는 <!-- ax-folder:start --> 와 <!-- ax-folder:end --> 사이에 있다. 있으면 그 사이만 바꾸고, 없으면 파일 맨 끝
(끝에 </body> 가 있으면 그 앞)에 붙인다. 몇 번 돌려도 결과가 같다. home 페이지가 아닌 쪽에는 오른쪽 아래에
「← 결정판」 단추가 늘 떠 있다. online_only 는 claude.ai 에서 받은 사본에만 끼운다.
고객 원본 자리(.claude/protected-paths.txt)와 never 의 파일은 열지도 고치지도 않는다.
파일 내용은 찍지 않는다. 결과는 한 줄씩(경로, 끼움 / 바꿈 / 그대로 / 뺌).
"""
import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from board import find_root, load_config  # noqa: E402

START, END = "<!-- ax-folder:start -->", "<!-- ax-folder:end -->"
NAV_OPEN = '<nav class="axf"'
TAIL = re.compile(r"</body\s*>\s*(?:</html\s*>\s*)?\Z", re.I)
URL = re.compile(r"https://claude\.ai/artifact/[A-Za-z0-9-]+\Z")

# 클래스는 전부 axf 로 시작하고 색은 .axf 안의 자체 변수만 쓴다. 페이지가 nav · a 에 건 모양이 새지 않게 값을 하나씩 다시 적는다.
_DARK = "--axf-fg:#E6EAEE;--axf-muted:#9BA6B2;--axf-line:rgba(230,234,238,.2);--axf-link:#8CC4E8;--axf-hover:rgba(230,234,238,.08);--axf-cur:rgba(230,234,238,.13);--axf-bg-on:#1F2933"
CSS = "\n".join([
    ".axf{--axf-fg:#1F2933;--axf-muted:#5F6B76;--axf-line:rgba(31,41,51,.18);--axf-link:#1F5F8B;--axf-hover:rgba(31,41,51,.06);--axf-cur:rgba(31,41,51,.09);--axf-bg-on:#FFFFFF;"
    "position:static;z-index:auto;display:block;box-sizing:border-box;width:auto;max-width:var(--axf-w,1100px);margin:32px auto 0;padding-block:18px 28px;"
    "padding-inline:max(var(--axf-pad,16px),env(safe-area-inset-left,0px)) max(var(--axf-pad,16px),env(safe-area-inset-right,0px));"
    "border:0;border-top:1px solid var(--axf-line);background:transparent;box-shadow:none;color:var(--axf-fg);"
    "font-size:14px;font-weight:400;line-height:1.5;letter-spacing:0;text-align:start;word-break:keep-all;overflow-wrap:anywhere}",
    '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .axf{%s}}' % _DARK,
    ':root[data-theme="dark"] .axf{%s}' % _DARK,
    ".axf .axf-h{display:block;margin:0 0 8px;padding:0;color:var(--axf-muted);font-size:12.5px;font-weight:700;letter-spacing:.02em}",
    ".axf .axf-g{display:grid;grid-template-columns:7.5em minmax(0,1fr);column-gap:12px;align-items:start;margin:0;padding:0;border:0;background:none}",
    ".axf .axf-gn{display:flex;align-items:center;min-height:36px;margin:0;padding:0;color:var(--axf-muted);font-size:13px;font-weight:600}",
    ".axf .axf-l{display:flex;flex-wrap:wrap;gap:0 2px;min-width:0;margin:0 0 0 -10px;padding:0}",
    ".axf .axf-a{display:inline-flex;align-items:center;box-sizing:border-box;min-height:36px;margin:0;padding:0 10px;border:0;border-radius:8px;"
    "background:transparent;color:var(--axf-link);font-size:14px;font-weight:400;line-height:1.3;text-decoration:none;white-space:normal}",
    ".axf a.axf-a:hover{background:var(--axf-hover);color:var(--axf-link);text-decoration:underline}",
    ".axf a.axf-a:focus-visible{outline:2px solid var(--axf-link);outline-offset:-2px}",
    ".axf .axf-cur{background:var(--axf-cur);color:var(--axf-fg);font-weight:700}",
    "@media (max-width:560px){.axf .axf-g{grid-template-columns:minmax(0,1fr);margin-top:6px}.axf .axf-gn{min-height:0;padding-top:4px}}",
    ".axf .axf-back{position:fixed;right:calc(14px + env(safe-area-inset-right,0px));bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:2147483000;"
    "display:inline-flex;align-items:center;box-sizing:border-box;min-height:40px;margin:0;padding:0 16px;border:0;border-radius:999px;"
    "background:var(--axf-fg);color:var(--axf-bg-on);font-size:14px;font-weight:600;line-height:1;text-decoration:none;box-shadow:0 2px 10px rgba(0,0,0,.22)}",
    ".axf a.axf-back:hover{text-decoration:underline}",
    ".axf a.axf-back:focus-visible{outline:2px solid var(--axf-link);outline-offset:2px}",
    "@media print{.axf{display:none}}",
])


def list_path(root, given=None):
    if given:
        return os.path.abspath(given)
    p = load_config(root).get("pages") or "artifact/pages.json"
    return p if os.path.isabs(p) else os.path.join(root, p)


def load(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    seen = set()
    for p in cfg.get("pages", []):
        for k in ("key", "title", "url", "group", "file", "strip"):
            if k not in p:
                sys.exit(f"목록: {p.get('key', '?')} 에 {k} 가 없습니다")
        if p["key"] in seen:
            sys.exit(f"목록: key 가 겹칩니다: {p['key']}")
        seen.add(p["key"])
        if not URL.match(p["url"]):
            sys.exit(f"목록: {p['key']} 의 주소가 claude.ai/artifact 꼴이 아닙니다")
        for k in ("hold", "online_only"):
            if k in p and not (isinstance(p[k], str) and p[k].strip()):
                sys.exit(f"목록: {p['key']} 의 {k} 는 까닭을 적은 글")
        for k, lo, hi in (("width", 320, 2000), ("pad", 0, 64)):
            if k in p and not (isinstance(p[k], int) and lo <= p[k] <= hi):
                sys.exit(f"목록: {p['key']} 의 {k} 는 {lo}~{hi} 사이 정수")
    return cfg


def render(cfg, key):
    """key 페이지에 들어갈 띠(표시 주석 포함). 같은 목록 · 같은 key 면 늘 같은 글자."""
    esc = html.escape
    groups = {}
    for p in cfg["pages"]:
        groups.setdefault(p["group"], []).append(p)
    me = next((p for p in cfg["pages"] if p["key"] == key), {})
    fit = ";".join(f"--axf-{v}:{me[k]}px" for k, v in (("width", "w"), ("pad", "pad")) if k in me)
    out = [START, NAV_OPEN + (f' style="{fit}"' if fit else "") + ' aria-label="다른 페이지">', "<style>", CSS, "</style>",
           f'<div class="axf-h">{esc(cfg.get("folder", "폴더"))}</div>']
    hk = cfg.get("home", "decision")
    home = next((p for p in cfg["pages"] if p["key"] == hk), None)
    if home and key != hk:
        out.insert(4, f'<a class="axf-back" href="{esc(home["url"], quote=True)}" target="_blank" rel="noopener">{esc(cfg.get("home_label", "← 결정판"))}</a>')
    for g, items in groups.items():
        out.append(f'<div class="axf-g"><div class="axf-gn">{esc(g)}</div><div class="axf-l">')
        for p in items:
            if p["key"] == key:
                out.append(f'<span class="axf-a axf-cur" aria-current="page">{esc(p["title"])}</span>')
            else:
                out.append(f'<a class="axf-a" href="{esc(p["url"], quote=True)}" target="_blank" rel="noopener">{esc(p["title"])}</a>')
        out.append("</div></div>")
    out += ["</nav>", END]
    return "\n".join(out)


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _span(text):
    """띠 자리 (시작, 끝). 없으면 None. 표시 주석이나 띠가 어긋나 있으면 ValueError."""
    ns, ne, nn = text.count(START), text.count(END), text.count(NAV_OPEN)
    if ns == 0 and ne == 0:
        if nn:
            raise ValueError("표시 주석 밖에 띠가 있음")
        return None
    if ns != 1 or ne != 1 or text.index(START) > text.index(END):
        raise ValueError("표시 주석이 어긋남(시작 %d · 끝 %d)" % (ns, ne))
    s, e = text.index(START), text.index(END) + len(END)
    if nn != text[s:e].count(NAV_OPEN):
        raise ValueError("표시 주석 밖에 띠가 있음")
    return s, e


def protected(path, root):
    real = os.path.realpath(path)
    f = os.path.join(root, ".claude", "protected-paths.txt")
    roots = []
    if os.path.isfile(f):
        with open(f, encoding="utf-8") as fh:
            roots = [l.strip() for l in fh if l.strip() and not l.lstrip().startswith("#") and not re.search(r"<[^<>]*>", l)]
    for r in roots:
        r = os.path.realpath(os.path.expanduser(r)).rstrip("/")
        if real == r or real.startswith(r + "/"):
            return True
    return False


def apply(path, key, cfg):
    """→ '끼움' | '바꿈' | '그대로'."""
    text = _read(path)
    block = render(cfg, key)
    span = _span(text)
    if span:
        new = text[:span[0]] + block + text[span[1]:]
    else:
        m = TAIL.search(text)
        head, tail = (text[:m.start()], text[m.start():]) if m else (text, "")
        new = head + block + "\n" + tail if (not head or head.endswith("\n")) else head + "\n" + block + tail
    if new == text:
        return "그대로"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return "바꿈" if span else "끼움"


def remove(path):
    """띠를 뺀다 → '뺌' | '없음'. apply 가 더한 줄바꿈 하나도 같이 뺀다."""
    text = _read(path)
    span = _span(text)
    if not span:
        return "없음"
    s, e = span
    if text.startswith("\n", e):
        e += 1
    elif s and text[s - 1] == "\n":
        s -= 1
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text[:s] + text[e:])
    return "뺌"


def check(path, key, cfg):
    """→ (말, 통과 여부)."""
    text = _read(path)
    try:
        span = _span(text)
    except ValueError as e:
        return str(e), False
    if not span:
        return "없음", False
    return ("맞음", True) if text[span[0]:span[1]] == render(cfg, key) else ("다름(목록이 바뀜. nav.py 를 다시 돌릴 것)", False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="폴더 링크 띠 끼우기")
    ap.add_argument("path", nargs="?", help="HTML 파일 하나(--key 와 함께)")
    ap.add_argument("--key", help="그 파일이 목록의 어느 페이지인지")
    ap.add_argument("--all", action="store_true", help="strip=true 이고 파일이 있는 것 전부")
    ap.add_argument("--check", action="store_true", help="고치지 않고 확인만")
    ap.add_argument("--skip", default="", help="건너뛸 key 들(쉼표로)")
    ap.add_argument("--remove", action="store_true", help="그 파일에서 띠를 뺀다(파일 하나일 때만)")
    ap.add_argument("--force", action="store_true", help="strip=false 인 key 로도, online_only 쪽의 로컬 파일에도 끼움(파일 하나일 때만)")
    ap.add_argument("--root", help="고객 폴더(없으면 위로 올라가며 찾음)")
    ap.add_argument("--list", help="목록 JSON(기본: 설정의 pages, 없으면 artifact/pages.json)")
    A = ap.parse_args(argv)
    root = os.path.abspath(A.root) if A.root else find_root()
    lp = list_path(root, A.list)
    if not os.path.isfile(lp):
        sys.exit("목록이 없습니다: " + os.path.relpath(lp, root))
    cfg = load(lp)
    never = set(cfg.get("never", []))
    by = {p["key"]: p for p in cfg["pages"]}
    skip = {k.strip() for k in A.skip.split(",") if k.strip()}
    if skip - set(by):
        sys.exit("목록에 없는 key: " + ", ".join(sorted(skip - set(by))))

    def show(path):
        a = os.path.abspath(path)
        return os.path.relpath(a, root) if a.startswith(root + os.sep) else path

    def guard(path):
        if os.path.basename(path) in never:
            return "손대지 않는 파일"
        if protected(path, root):
            return "고객 원본 경로(읽기만)"
        if not os.path.isfile(path):
            return "파일 없음"
        return None

    if A.remove and (not A.path or A.all or A.check):
        ap.error("--remove 는 파일 하나와만")
    if A.path:
        why = guard(A.path)
        if why:
            sys.exit(f"{show(A.path)}  {why}")
        if A.remove:
            try:
                print(f"{show(A.path)}  {remove(A.path)}")
            except ValueError as e:
                sys.exit(f"{show(A.path)}  {e}. 손대지 않았습니다")
            return 0
        if A.all or not A.key:
            ap.error("파일 하나는 --key 와 함께, --all 없이")
        if A.key not in by:
            sys.exit(f"목록에 없는 key: {A.key}")
        if A.check:
            word, ok = check(A.path, A.key, cfg)
            print(f"{show(A.path)}  {word}")
            return 0 if ok else 1
        me = by[A.key]
        if not me["strip"] and not A.force:
            sys.exit(f"{show(A.path)}  {A.key} 는 strip=false 라 끼우지 않습니다({me.get('why', '링크 대상만')}). 그래도 끼우려면 --force")
        if me.get("online_only") and me["file"] and not A.force and os.path.realpath(A.path) == os.path.realpath(os.path.join(root, me["file"])):
            sys.exit(f"{show(A.path)}  claude.ai 사본에만 끼우는 쪽입니다({me['online_only']}). 받은 사본의 경로를 주세요")
        try:
            print(f"{show(A.path)}  {apply(A.path, A.key, cfg)}")
        except ValueError as e:
            sys.exit(f"{show(A.path)}  {e}. 손대지 않았습니다")
        return 0

    if not (A.all or A.check):
        ap.error("<html 경로> --key <key>, --all, --check 가운데 하나")
    bad = 0
    for p in cfg["pages"]:
        if not p["strip"] or not p["file"]:
            continue
        path = os.path.join(root, p["file"])
        if p["key"] in skip:
            print(f"{p['file']}  건너뜀(--skip)")
            continue
        why = guard(path)
        if why:
            print(f"{p['file']}  {why}")
            bad += 1
            continue
        if A.check:
            word, ok = check(path, p["key"], cfg)
            if p.get("online_only"):
                word, ok = ("claude.ai 사본에만(로컬에는 띠 없음): " + p["online_only"], True) if word == "없음" else ("로컬에 띠가 있음. claude.ai 사본에만 두는 쪽(nav.py <파일> --remove)", False)
            elif p.get("hold") and word == "없음":
                word, ok = "미룸: " + p["hold"], True
            print(f"{p['file']}  {word}")
            bad += not ok
            continue
        if p.get("online_only"):
            print(f"{p['file']}  건너뜀(claude.ai 사본에만): {p['online_only']}")
            continue
        if p.get("hold"):
            print(f"{p['file']}  미룸: {p['hold']}")
            continue
        try:
            print(f"{p['file']}  {apply(path, p['key'], cfg)}")
        except ValueError as e:
            print(f"{p['file']}  {e}. 손대지 않았습니다")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
