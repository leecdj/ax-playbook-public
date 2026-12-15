#!/usr/bin/env python3
"""결정판 그림용 시안 HTML 틀. 가짜 자료로 화면 겉모양을 떠서, shot.mjs 로 찍어 카드 그림으로 쓴다. 표준 라이브러리만.

  python3 mock.py [나갈 폴더]          예시 결정 D001 의 시안 셋(d001_now · d001_a · d001_b)을 쓴다
  python3 mock.py --check <폴더>       시안에 금지어가 없는지 · .mock 이 있는지 본다(--terms 금지어.txt)

결정마다 이 파일을 본떠 `시안_d012.py` 처럼 하나 만든다:
  from mock import page, panel, table, btn, mk, hl, note, write
  write(OUT, "d012_now", page(panel("진행 중 공사", table(...))))
그다음 `node shot.mjs <시안 폴더> <그림 폴더> --sel .mock --max-kb 150` 로 한꺼번에 찍는다.

규칙:
  - 값은 모두 지어낸 가짜다: 공사 9011~9019, 예시 부품, 가상발전 같은 이름. 고객 이름 · 사람 · 금액 · 실제 품명을 쓰지 않는다.
  - 한 장에 바뀌는 칸만. 표는 서너 줄, 칸은 대여섯 개까지(결정판에서 글자가 읽히게).
  - 바뀌는 자리에는 빨간 번호 mk(1) 이나 빨간 테두리 hl(...) 을 달고, 카드 caption 에 ①② 뜻을 적는다.
  - 새로 생기는 단추는 btn(..., "new")(빨간 점선), 지금 있는 것은 그대로.
"""
import html
import os
import re
import sys

CSS = """
body{margin:0;background:#f4f5f7;font-family:-apple-system,'Apple SD Gothic Neo','Noto Sans KR',sans-serif;color:#1f2430;word-break:keep-all}
.mock{width:var(--w,900px);padding:16px 18px;box-sizing:border-box;display:flex;flex-direction:column;gap:12px}
.pn{background:#fff;border:1px solid #c6cbd6;border-radius:8px;overflow:hidden}
.pn h3{margin:0;padding:10px 14px;font-size:17px;font-weight:700;background:#eef2f7;border-bottom:1px solid #d5dbe5}
.pn h3 small{font-size:13.5px;font-weight:400;color:#4a5260;margin-left:6px}
.pb{padding:12px 14px;display:flex;flex-direction:column;gap:8px}
.tb{width:100%;border-collapse:collapse;font-size:14.5px}
.tb th{background:#f7f8fb;color:#4a5260;font-weight:700;text-align:left;padding:7px 9px;border-bottom:1px solid #d5dbe5;font-size:13.5px}
.tb td{padding:8px 9px;border-bottom:1px solid #e6e9ef;vertical-align:top}
.tb td.n{font-weight:700;color:#1d4f86;white-space:nowrap}
.tb td small{display:block;color:#6b7180;font-size:12.5px}
.pb>.btn{align-self:flex-start}
.btn{display:inline-block;border:1px solid #c6cbd6;border-radius:6px;padding:4px 10px;font-size:13px;font-weight:700;background:#fff;color:#1f2430;white-space:nowrap}
.btn.p{background:#1f5fbf;border-color:#1f5fbf;color:#fff}
.btn.new{border:2px dashed #c0392b;color:#c0392b}
.tag{display:inline-block;border:1px solid #c6cbd6;border-radius:999px;padding:1px 8px;font-size:12.5px;color:#4a5260;background:#fff;white-space:nowrap}
.tag.on{border-color:#1f5fbf;color:#1f5fbf;font-weight:700}
.mk{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:#c0392b;color:#fff;font-size:13px;font-weight:700;vertical-align:middle;margin-left:4px;box-shadow:0 0 0 2px #fff}
.hl{outline:3px solid #c0392b;outline-offset:2px;border-radius:4px}
.note{display:flex;flex-direction:column;gap:6px;font-size:15px}
.note div{display:flex;gap:8px;align-items:flex-start}
.note .mk{flex:none;margin:0}
.muted{color:#6b7180}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def page(body, width=900, title="시안"):
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head>'
            '<body><div class="mock" style="--w:%dpx">%s</div></body></html>' % (esc(title), CSS, width, body))


def panel(title, body, small=""):
    return '<div class="pn"><h3>%s%s</h3><div class="pb">%s</div></div>' % (
        esc(title), "<small>%s</small>" % esc(small) if small else "", body)


def table(head, rows, num_col=0):
    """head: 칸 이름들, rows: 줄마다 칸 글(HTML 그대로 넣으려면 ("html", 글))."""
    def cell(v, k):
        raw = v[1] if isinstance(v, tuple) and v[0] == "html" else esc(v)
        return '<td%s>%s</td>' % (' class="n"' if k == num_col else "", raw)
    return '<table class="tb"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        "".join("<th>%s</th>" % esc(h) for h in head),
        "".join("<tr>%s</tr>" % "".join(cell(v, k) for k, v in enumerate(r)) for r in rows))


def btn(text, kind=""):
    return '<span class="btn%s">%s</span>' % (" " + kind if kind else "", esc(text))


def mk(n):
    return '<span class="mk">%s</span>' % esc(n)


def hl(inner):
    return '<span class="hl">%s</span>' % inner


def note(*lines):
    """(번호, 글) 짝들 → 그림 아래 번호 설명."""
    return '<div class="note">%s</div>' % "".join("<div>%s<span>%s</span></div>" % (mk(n), esc(t)) for n, t in lines)


def write(out_dir, name, text):
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, name + ".html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


# ── 예시 결정 D001: 진행 중 공사 표에 「다음 할 일」 칸을 둘까(값은 모두 가짜) ──

ROWS = [("9011", "가상발전 1호기 예시 부품 교체", "도면 승인"),
        ("9012", "가상발전 2호기 밸브 예시 부품", "자재 발주"),
        ("9013", "예시 화력 보일러 예시 부품", "제작"),
        ("9014", "가상발전 3호기 펌프 예시 부품", "검사")]
NEXT = {"9011": "승인 도면 받기", "9012": "발주서 보내기", "9013": "검사 날짜 잡기", "9014": "성적서 붙이기"}


def d001_now():
    rows = [(n, ("html", "<b>%s</b><small>예시 발주처</small>" % esc(t)), s) for n, t, s in ROWS]
    return page(panel("진행 중 공사", table(["공사", "이름", "단계"], rows), small="4건"), width=760)


def d001_a():
    rows = [(n, ("html", "<b>%s</b>" % esc(t)), s, ("html", hl(esc(NEXT[n])) + (mk(1) if n == "9011" else "")))
            for n, t, s in ROWS]
    return page(panel("진행 중 공사", table(["공사", "이름", "단계", "다음 할 일"], rows), small="4건"), width=760)


def d001_b():
    rows = [(n, ("html", "<b>%s</b>" % esc(t)), s) for n, t, s in ROWS[:2]]
    side = panel("공사 9011", note((1, "다음 할 일: 승인 도면 받기"), (2, "누가: 설계 담당(역할)")) + btn("끝냄", "new"))
    return page('<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">%s%s</div>'
                % (panel("진행 중 공사", table(["공사", "이름", "단계"], rows)), side), width=900)


EXAMPLE = {"d001_now": d001_now, "d001_a": d001_a, "d001_b": d001_b}


def check(folder, terms_path=None):
    """시안 폴더 점검: .mock 이 있는지, 금지어가 없는지. → 문제 목록."""
    terms = []
    if terms_path and os.path.isfile(terms_path):
        with open(terms_path, encoding="utf-8") as f:
            terms = [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
    bad = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".html"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            t = f.read()
        if 'class="mock"' not in t:
            bad.append("%s: .mock 이 없음(shot.mjs --sel .mock 이 못 찍음)" % name)
        text = re.sub(r"<[^>]+>", " ", t)
        for term in terms:
            rx = re.compile(term[3:]) if term.startswith("re:") else re.compile(re.escape(term), re.I)
            if rx.search(text):
                bad.append("%s: 금지어가 있음(%d번째 줄)" % (name, terms.index(term) + 1))
    return bad


def main(argv):
    if argv and argv[0] == "--check":
        folder = argv[1] if len(argv) > 1 else "시안"
        terms = argv[argv.index("--terms") + 1] if "--terms" in argv else None
        bad = check(folder, terms)
        for b in bad:
            print("문제: " + b)
        print("시안 점검: 문제 %d" % len(bad))
        return 1 if bad else 0
    out = argv[0] if argv else os.path.join(os.getcwd(), "시안")
    for name, fn in EXAMPLE.items():
        print(write(out, name, fn()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
