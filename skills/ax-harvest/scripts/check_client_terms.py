#!/usr/bin/env python3
"""고객 말 검사 — 회사 저장소에 고객 이름 · 사람 · 업체 · 건 번호 · 원본 경로가 들어갔는지 본다.

금지어 파일은 고객 폴더에 있다(낱말 자체가 고객 자료라 회사 저장소에 두지 않는다).

  # 커밋하기 전: main 뒤로 작업 폴더에 더해진 것 전부(가지의 커밋 + 커밋 전 줄 + 새 파일)
  python3 check_client_terms.py --terms <고객 폴더>/docs/회사자산/금지어.txt \\
      --protected <고객 폴더>/.claude/protected-paths.txt --repo <회사 저장소 워크트리> --worktree main

  # 병합하기 전: 가지에서 커밋한 줄만
  python3 check_client_terms.py --terms … --repo <회사 저장소> --diff main..HEAD

  # 파일 통째로 · 저장소 전체(고객 폴더를 닫기 전)
  python3 check_client_terms.py --terms … --repo <회사 저장소> docs/어느.md
  python3 check_client_terms.py --terms … --repo <회사 저장소> --all

끝 코드: 0 깨끗함 · 1 고객 말이 있음 · 2 검사할 수 없음(금지어가 비었거나 파일이 없음).
금액은 막지 않고 경고로만 보인다(회사 가격표처럼 써도 되는 금액이 있어서). 사람이 본다.
표준 라이브러리만 쓴다.
"""
import argparse
import os
import re
import subprocess
import sys
import unicodedata

AMOUNT_RE = re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:억|천만|백만|만)?\s*원")
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def nfc(s):
    return unicodedata.normalize("NFC", s)


def _lines(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                yield line


def load_terms(path, protected=None):
    """금지어 목록. `re:` 로 시작하면 정규식, 아니면 글자 그대로(대소문자 무시)."""
    terms = []
    for raw in _lines(path):
        if raw.startswith("re:"):
            terms.append({"raw": raw, "rx": re.compile(nfc(raw[3:]))})
        else:
            terms.append({"raw": raw, "rx": re.compile(re.escape(nfc(raw)), re.IGNORECASE)})
    if protected and os.path.exists(protected):
        for raw in _lines(protected):
            forms = {raw, os.path.expanduser(raw)}
            for f in sorted(forms):
                terms.append({"raw": f, "rx": re.compile(re.escape(nfc(f)))})
    return terms


def _match(text, terms):
    t = nfc(text)
    return [term["raw"] for term in terms if term["rx"].search(t)]


def added_lines(repo, base, head):
    """diff 에서 더해진 줄만: (파일, 줄 번호, 글). head 가 None 이면 작업 폴더(커밋 전 포함)와 base 를 견준다."""
    rng = f"{base}..{head}" if head else base
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=false", "diff", "-U0", rng],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git diff 실패")
    path, no = None, 0
    for line in r.stdout.splitlines():
        if line.startswith("+++ "):
            path = None if line.endswith("/dev/null") else line[6:]
        elif line.startswith("@@"):
            m = HUNK_RE.match(line)
            no = int(m.group(1)) if m else 0
        elif line.startswith("+") and not line.startswith("+++") and path:
            yield path, no, line[1:]
            no += 1


def scan_diff(repo, base, head, terms):
    hits = []
    for path, no, text in added_lines(repo, base, head):
        for raw in _match(text, terms) + _match(path, terms):
            hits.append({"file": path, "line": no, "term": raw, "text": text.strip()[:80]})
    return hits


def scan_files(repo, paths, terms):
    hits = []
    for rel in paths:
        full = os.path.join(repo, rel)
        try:
            with open(full, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for raw in _match(rel, terms):
            hits.append({"file": rel, "line": 0, "term": raw, "text": "(파일 이름)"})
        for i, text in enumerate(lines, 1):
            for raw in _match(text, terms):
                hits.append({"file": rel, "line": i, "term": raw, "text": text.strip()[:80]})
    return hits


def untracked_files(repo):
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard"],
                       capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if l]


def scan_log(repo, base, terms):
    """base 뒤 커밋 글과 지금 브랜치 이름. 고객 말은 파일 밖에도 남는다."""
    hits = []
    run = lambda *a: subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True).stdout
    for line in run("log", "--format=%h %B", f"{base}..HEAD").splitlines():
        for raw in _match(line, terms):
            hits.append({"file": "(커밋 글)", "line": 0, "term": raw, "text": line.strip()[:80]})
    branch = run("rev-parse", "--abbrev-ref", "HEAD").strip()
    for raw in _match(branch, terms):
        hits.append({"file": "(브랜치 이름)", "line": 0, "term": raw, "text": branch})
    return hits


def scan_worktree(repo, base, terms):
    """base 뒤로 작업 폴더에 더해진 것 전부: 가지의 커밋, 아직 커밋 안 한 줄, 새 파일, 커밋 글, 브랜치 이름."""
    hits = scan_diff(repo, base, None, terms)
    return hits + scan_files(repo, untracked_files(repo), terms) + scan_log(repo, base, terms)


def tracked_files(repo):
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=false", "ls-files"], capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if l]


def amount_warnings(repo, base, head):
    return [{"file": p, "line": n, "text": t.strip()[:80]}
            for p, n, t in added_lines(repo, base, head) if AMOUNT_RE.search(t)]


def main(argv=None):
    ap = argparse.ArgumentParser(description="회사 저장소에 고객 말이 들어갔는지 본다.")
    ap.add_argument("--terms", required=True, help="고객 폴더의 금지어 파일")
    ap.add_argument("--protected", help="고객 폴더의 protected-paths.txt(원본 경로도 금지어로)")
    ap.add_argument("--repo", default=".", help="검사할 저장소(회사 저장소)")
    ap.add_argument("--diff", help="더한 줄만 볼 범위. 예: main..HEAD")
    ap.add_argument("--worktree", nargs="?", const="HEAD", metavar="BASE",
                    help="BASE(기본 HEAD) 뒤로 작업 폴더에 더해진 것 전부: 커밋 전 줄과 새 파일까지. 예: --worktree main")
    ap.add_argument("--all", action="store_true", help="저장소의 모든 파일")
    ap.add_argument("files", nargs="*", help="통째로 볼 파일(저장소 기준 경로)")
    a = ap.parse_args(argv)

    if not os.path.exists(a.terms):
        print(f"금지어 파일이 없습니다: {a.terms}", file=sys.stderr)
        return 2
    terms = load_terms(a.terms, a.protected)
    if not terms:
        print("금지어가 비어 있어 검사할 수 없습니다. 고객 이름부터 적으세요.", file=sys.stderr)
        return 2

    repo = os.path.abspath(a.repo)
    hits, warns = [], []
    try:
        if a.diff:
            base, _, head = a.diff.partition("..")
            hits += scan_diff(repo, base, head or "HEAD", terms)
            hits += scan_log(repo, base, terms)
            warns += amount_warnings(repo, base, head or "HEAD")
        if a.worktree:
            hits += scan_worktree(repo, a.worktree, terms)
            warns += amount_warnings(repo, a.worktree, None)
        if a.all:
            hits += scan_files(repo, tracked_files(repo), terms)
        if a.files:
            hits += scan_files(repo, a.files, terms)
    except RuntimeError as e:
        print(f"검사할 수 없습니다: {e}", file=sys.stderr)
        return 2
    if not (a.diff or a.worktree or a.all or a.files):
        print("--worktree, --diff, --all, 파일 중 하나를 주세요.", file=sys.stderr)
        return 2

    for w in warns:
        print(f"경고(금액, 사람이 볼 것) {w['file']}:{w['line']}: {w['text']}")
    for h in hits:
        print(f"{h['file']}:{h['line']}: 「{h['term']}」 → {h['text']}")
    if hits:
        print(f"\n고객 말 {len(hits)}곳. 고친 뒤 다시 돌리세요.")
        return 1
    print(f"고객 말 없음(금지어 {len(terms)}개로 봄" + (f", 금액 경고 {len(warns)}곳)" if warns else ")"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
