"""학습 페이지 PDF 뽑기(print_pdf.py) 시험. 표준 라이브러리만. 크롬이 없으면 뽑기 시험은 건너뛴다.

  python3 -m unittest skills/learning-material/tests/test_print_pdf.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "print_pdf.py"
spec = importlib.util.spec_from_file_location("print_pdf", SCRIPT)
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)

# 가짜 학습 페이지(예시 부품 · 가상발전 · 공사 9011). 어두운 판, 접힌 칸, 화면 전용 단추, 넓은 그림, 명령 줄.
PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>예시 학습</title>
<style>
:root{--bg:#fff;--fg:#111}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#000;--fg:#eee}}
body{background:var(--bg);color:var(--fg);font-family:sans-serif}
.scroll{overflow-x:auto}.scroll svg{min-width:1800px}
</style></head><body>
<h1>공사 9011 따라가기</h1>
<p>가상발전에 들어가는 예시 부품 하나를 처음부터 끝까지 봅니다.</p>
<details><summary>더 보기</summary><p id="inside">접혀 있던 설명: 예시 부품의 도면 번호를 읽는 법</p></details>
<button class="copy">복사</button>
<pre class="cmd">python3 make.py all</pre>
<div class="scroll"><svg viewBox="0 0 1800 200" width="1800" height="200"><rect width="1800" height="200" fill="#ddd"/>
<text x="20" y="100" font-size="40">넓은 순서 그림</text></svg></div>
<figure><img src="그림.png" alt="그림"><figcaption>① 상대 경로 그림</figcaption></figure>
</body></html>"""


def fake_pdf(pages, compress=False):
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % (3 + i) for i in range(pages)), pages)]
    page_objs = ["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>" for _ in range(pages)]
    out = b"%PDF-1.7\n"
    if compress:
        body = zlib.compress(" ".join(page_objs).encode())
        out += b"1 0 obj " + objs[0].encode() + b" endobj\n"
        out += b"9 0 obj << /Type /ObjStm /Length %d /Filter /FlateDecode >>\nstream\n" % len(body) + body + b"\nendstream\nendobj\n"
    else:
        for i, o in enumerate(objs + page_objs, 1):
            out += b"%d 0 obj " % i + o.encode() + b" endobj\n"
    return out + b"%%EOF\n"


class Wrap(unittest.TestCase):
    def setUp(self):
        hide, wide, keep = pp.lists({}, type("A", (), {"hide": ".extra", "wide": None, "keep": None})())
        self.css = pp.print_css(hide, wide, keep)
        self.out = pp.wrap(PAGE, "/tmp/학습 폴더", self.css)

    def test_source_untouched_and_base_added(self):
        self.assertNotIn("data-print-wrap", PAGE)
        self.assertRegex(self.out, r'<base href="file:///(private/)?tmp/%ED%95%99')
        self.assertLess(self.out.index("<base"), self.out.index("<title>"), "머리 맨 앞에")

    def test_details_opened(self):
        self.assertIn("<details open>", self.out)
        self.assertIn("d.open=true", self.out)

    def test_light_forced(self):
        self.assertIn("color-scheme:light!important", self.css)
        self.assertIn("setAttribute('data-theme','light')", self.out)

    def test_hide_wide_keep_rules(self):
        self.assertIn("button", self.css)
        self.assertIn(".cmd", self.css)
        self.assertIn(".extra", self.css, "--hide 는 기본 목록에 더한다")
        self.assertIn(".scroll svg{min-width:0!important;width:100%!important", self.css)
        self.assertIn(".scroll{overflow:visible!important}", self.css)
        self.assertIn("break-inside:avoid", self.css)

    def test_dark_html_attribute_flipped(self):
        out = pp.wrap('<html data-theme="dark"><head></head><body>x</body></html>', "/tmp", "")
        self.assertIn('data-theme="light"', out)

    def test_headless_fragment(self):
        out = pp.wrap("<title>예시</title><p>본문</p>", "/tmp", "")
        self.assertTrue(out.startswith("<!doctype html>"))


class Config(unittest.TestCase):
    def test_config_adds_and_can_drop_defaults(self):
        A = type("A", (), {"hide": None, "wide": ".big svg", "keep": None})()
        hide, wide, keep = pp.lists({"hide": [".nav"], "default_hide": False, "keep": [".step"]}, A)
        self.assertEqual(hide, [".nav"])
        self.assertEqual(wide, pp.DEFAULT_WIDE + [".big svg"])
        self.assertIn(".step", keep)
        css = pp.print_css(hide, wide, keep, page="A3 landscape", margin="8mm", extra=".x{color:red}")
        self.assertIn("@page{size:A3 landscape;margin:8mm}", css)
        self.assertIn(".x{color:red}", css)


class Pages(unittest.TestCase):
    def test_count_plain(self):
        self.assertEqual(pp.count_pages(fake_pdf(3)), 3)

    def test_count_compressed_object_stream(self):
        self.assertEqual(pp.count_pages(fake_pdf(5, compress=True)), 5)

    def test_count_garbage_is_zero(self):
        self.assertEqual(pp.count_pages(b"not a pdf"), 0)

    def test_pages_cli(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "a.pdf")
            Path(p).write_bytes(fake_pdf(2))
            r = subprocess.run([sys.executable, str(SCRIPT), "--pages", p], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertIn("2쪽", r.stdout)


@unittest.skipUnless(pp.find_chrome(), "크롬이 없어 실제 뽑기는 건너뜀")
class RealPrint(unittest.TestCase):
    def test_print_counts_and_limits(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "학습 페이지.html"
            src.write_text(PAGE, encoding="utf-8")
            cfg = Path(t) / "print.json"
            cfg.write_text(json.dumps({"hide": [".copy"], "page": "A4"}), encoding="utf-8")
            out = Path(t) / "나감" / "학습.pdf"
            kept = Path(t) / "감싼.html"
            r = subprocess.run([sys.executable, str(SCRIPT), str(src), str(out), "--config", str(cfg),
                                "--keep-html", str(kept), "--max-pages", "3"],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(out.is_file())
            n = pp.count_pages(out.read_bytes())
            self.assertGreaterEqual(n, 1)
            self.assertIn("%d쪽" % n, r.stdout)
            self.assertEqual(src.read_text(encoding="utf-8"), PAGE, "원본은 그대로")
            self.assertIn("<details open>", kept.read_text(encoding="utf-8"))
            r = subprocess.run([sys.executable, str(SCRIPT), str(src), str(out), "--expect-pages", str(n + 5)],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 1, "쪽수가 다르면 끝 코드 1")


if __name__ == "__main__":
    unittest.main()
