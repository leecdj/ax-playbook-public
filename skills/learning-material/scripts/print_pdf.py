#!/usr/bin/env python3
"""학습 페이지(HTML 한 장)를 종이 · PDF로 뽑는다. 표준 라이브러리만, 크롬은 머리 없이.

  python3 print_pdf.py <페이지.html> <나갈.pdf> [--config 설정.json] [--hide css,css] [--wide css,css]
                       [--keep css,css] [--page A4] [--margin 12mm] [--expect-pages N | --max-pages N]
                       [--keep-html 감싼.html] [--chrome 경로] [--timeout 240]
  python3 print_pdf.py --pages <나갈.pdf>      쪽수만 센다

하는 일:
  1. 머리 감싸기: 원본을 고치지 않고 사본을 만들어 인쇄용 모양을 끼운다.
     - 밝은 색으로 고정(어두운 판 무시), 접힌 칸(<details>) 펴기
     - 화면 전용 단추 · 명령 줄 숨기기(--hide, 기본: 단추 · 입력 칸 · 질문 칸 · 폴더 띠 · .cmd · .no-print)
     - 넓은 그림을 쪽 너비로 줄이기(--wide, 기본: .scroll svg 에 min-width:0;width:100%)
     - 쪽 사이에서 끊기지 않게(--keep, 기본: figure · svg · pre · .pic · tr · .card 에 break-inside:avoid)
     - 그림 · 링크 경로가 원본 자리 기준으로 열리게 <base> 를 단다
  2. 크롬 --headless --print-to-pdf 로 뽑는다(머리글 · 바닥글 없음).
  3. 쪽수를 세어 한 줄로 알린다. --expect-pages · --max-pages 를 벗어나면 끝 코드 1.

설정 파일(JSON, 고를 것만): {"hide": [...], "wide": [...], "keep": [...], "page": "A4", "margin": "12mm",
  "extra_css": "...", "default_hide": true}.  --hide · --wide · --keep 은 기본 목록에 더한다.
  기본 목록을 빼려면 설정에 "default_hide": false (wide · keep 도 같은 꼴: "default_wide", "default_keep").
페이지 내용은 찍지 않는다. 결과는 한 줄(경로, 쪽수, 크기).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

DEFAULT_HIDE = ["button", "input", "textarea", "select", ".ask", ".axf", ".zoom", ".cmd", ".no-print",
                "[data-print=hide]", ".screen-only"]
DEFAULT_WIDE = [".scroll svg"]
DEFAULT_KEEP = ["figure", "svg", "pre", ".pic", "tr", ".card"]
CHROMES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/Applications/Chromium.app/Contents/MacOS/Chromium",
           "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
MARK = "data-print-wrap"


def find_chrome(given=None):
    for c in [given, os.environ.get("CHROME")] + CHROMES:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    return None


def print_css(hide, wide, keep, page="A4", margin="12mm", extra=""):
    """인쇄용 모양(화면에도 걸리게 — 크롬은 인쇄 때 print 매체로 그리지만, 밝은 색 고정은 둘 다에)."""
    rules = [
        ":root{color-scheme:light!important}",
        "@page{size:%s;margin:%s}" % (page, margin),
        "html,body{background:#fff!important}",
        "*{-webkit-print-color-adjust:exact;print-color-adjust:exact}",
    ]
    if hide:
        rules.append("%s{display:none!important}" % ",".join(hide))
    if wide:
        sel = ",".join(wide)
        rules.append("%s{min-width:0!important;width:100%%!important;max-width:100%%!important;height:auto!important}" % sel)
        parents = ",".join(s.rsplit(" ", 1)[0] for s in wide if " " in s)
        if parents:
            rules.append("%s{overflow:visible!important}" % parents)
    if keep:
        rules.append("%s{break-inside:avoid;page-break-inside:avoid}" % ",".join(keep))
    rules.append("img{max-width:100%!important;height:auto}")
    rules.append("h1,h2,h3{break-after:avoid;page-break-after:avoid}")
    if extra:
        rules.append(extra)
    return "\n".join(rules)


OPEN_JS = ("document.documentElement.setAttribute('data-theme','light');"
           "document.querySelectorAll('details').forEach(function(d){d.open=true});")


def wrap(html, src_dir, css):
    """원본 글자에 인쇄용 머리를 끼운 사본 글자. 원본은 그대로 둔다."""
    base = Path(src_dir).resolve().as_uri() + "/"
    head = ('<meta charset="utf-8"><base href="%s"><style %s>\n%s\n</style><script %s>%s'
            'document.addEventListener("DOMContentLoaded",function(){%s});</script>'
            % (base, MARK, css, MARK, OPEN_JS, OPEN_JS))
    # 접힌 칸은 글자에서도 편다(스크립트가 돌지 않아도 펴지게)
    html = re.sub(r"<details(?![^>]*\sopen)(\s|>)", r"<details open\1", html, flags=re.I)
    # 어두운 판을 고르는 data-theme 을 밝은 판으로
    html = re.sub(r'(<html[^>]*\sdata-theme=)["\']dark["\']', r'\1"light"', html, count=1, flags=re.I)
    m = re.search(r"<head[^>]*>", html, re.I)
    if m:
        return html[:m.end()] + head + html[m.end():]
    m = re.search(r"<html[^>]*>", html, re.I)
    if m:
        return html[:m.end()] + "<head>" + head + "</head>" + html[m.end():]
    return "<!doctype html><meta charset=\"utf-8\">" + head + html   # 아티팩트처럼 머리 없이 <title> 로 시작하는 쪽


def count_pages(pdf_bytes):
    """PDF 쪽수. 쪽 사전(/Type /Page)을 세고, 압축된 객체 묶음 안도 풀어서 본다. 못 세면 0."""
    pat = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")
    n = len(pat.findall(pdf_bytes))
    if n:
        return n
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.S):
        try:
            n += len(pat.findall(zlib.decompress(m.group(1))))
        except zlib.error:
            continue
    if n:
        return n
    counts = [int(x) for x in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", pdf_bytes, re.S)]
    return max(counts) if counts else 0


def load_config(path):
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def lists(cfg, a):
    def pick(key, default, extra):
        base = list(default) if cfg.get("default_" + key, True) else []
        return base + list(cfg.get(key, [])) + [s.strip() for s in (extra or "").split(",") if s.strip()]
    return pick("hide", DEFAULT_HIDE, a.hide), pick("wide", DEFAULT_WIDE, a.wide), pick("keep", DEFAULT_KEEP, a.keep)


def render(chrome, html_path, pdf_path, timeout=240):
    prof = tempfile.mkdtemp(prefix="print-pdf-")
    try:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--user-data-dir=" + prof, "--no-pdf-header-footer", "--virtual-time-budget=8000",
               "--run-all-compositor-stages-before-draw", "--print-to-pdf=" + str(pdf_path),
               Path(html_path).resolve().as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if not os.path.isfile(pdf_path) or os.path.getsize(pdf_path) == 0:
            raise RuntimeError("크롬이 PDF 를 만들지 못했습니다(끝 코드 %s)" % r.returncode)
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="학습 페이지를 PDF 로(머리 감싸기 → 크롬 인쇄 → 쪽수)")
    ap.add_argument("src", nargs="?", help="HTML 파일")
    ap.add_argument("out", nargs="?", help="나갈 PDF")
    ap.add_argument("--config", help="설정 JSON(hide · wide · keep · page · margin · extra_css)")
    ap.add_argument("--hide", help="더 숨길 CSS 고르개(쉼표로)")
    ap.add_argument("--wide", help="쪽 너비로 줄일 넓은 그림 고르개(쉼표로)")
    ap.add_argument("--keep", help="쪽 사이에서 끊기지 않게 할 고르개(쉼표로)")
    ap.add_argument("--page", help="종이 크기(기본 A4)")
    ap.add_argument("--margin", help="여백(기본 12mm)")
    ap.add_argument("--expect-pages", type=int, help="쪽수가 이것과 다르면 끝 코드 1")
    ap.add_argument("--max-pages", type=int, help="쪽수가 이것보다 많으면 끝 코드 1")
    ap.add_argument("--keep-html", help="감싼 HTML 사본을 여기 남긴다(눈으로 볼 때)")
    ap.add_argument("--chrome", help="크롬 실행 파일(없으면 CHROME 환경 변수 · 흔한 자리)")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--pages", metavar="PDF", help="뽑지 않고 이 PDF 의 쪽수만 센다")
    a = ap.parse_args(argv)

    if a.pages:
        n = count_pages(Path(a.pages).read_bytes())
        print("%s  %d쪽" % (a.pages, n))
        return 0 if n else 1
    if not (a.src and a.out):
        ap.error("<페이지.html> <나갈.pdf> 둘 다")
    src = Path(a.src)
    if not src.is_file():
        print("페이지가 없습니다: %s" % src, file=sys.stderr)
        return 2
    cfg = load_config(a.config)
    hide, wide, keep = lists(cfg, a)
    css = print_css(hide, wide, keep, a.page or cfg.get("page", "A4"), a.margin or cfg.get("margin", "12mm"),
                    cfg.get("extra_css", ""))
    wrapped = wrap(src.read_text(encoding="utf-8"), src.parent, css)
    chrome = find_chrome(a.chrome)
    if not chrome:
        print("크롬을 찾지 못했습니다. --chrome <경로> 나 CHROME 환경 변수를 주세요.", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="print-wrap-")
    try:
        tmp_html = Path(a.keep_html) if a.keep_html else Path(tmpdir) / "page.html"
        tmp_html.write_text(wrapped, encoding="utf-8")
        if out.exists():
            out.unlink()
        render(chrome, tmp_html, out, a.timeout)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    n = count_pages(out.read_bytes())
    print("%s  %d쪽  %dKB" % (out, n, out.stat().st_size // 1024))
    if a.expect_pages is not None and n != a.expect_pages:
        print("쪽수가 다릅니다: %d쪽(바란 것 %d쪽)" % (n, a.expect_pages), file=sys.stderr)
        return 1
    if a.max_pages is not None and n > a.max_pages:
        print("쪽수가 많습니다: %d쪽(많아야 %d쪽)" % (n, a.max_pages), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
