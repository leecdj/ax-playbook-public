"""받아쓰기 글 읽기와 인용 찾기 — meeting.py 가 부른다. 표준 라이브러리만 쓴다.

받아쓰기 앱마다 글 모양이 다르다. 여기서는 모두 「조각」 목록(시각 · 줄 · 화자 · 글)으로 바꾼다.
  - srt · vtt: 「00:01:23,000 --> 00:01:25,000」 줄 아래 글
  - txt · md: 줄 앞 시각(「[00:01:23]」 「00:01:23.000 --> …」), 「화자 1 00:05」 머리 줄(그 아래 글에 같은 시각),
    「화자 1 (00:12): 글」, 「화자 1: 글」. 시각이 없으면 줄 번호로만 찾는다.

인용 찾기는 띄어쓰기 · 문장부호 · 대소문자를 무시하고 글자와 숫자만 견준다(한글을 지우지 않는다).
인용 안의 「…」 은 줄인 곳, 「[역할]」 은 이름을 가린 곳이다. 그 사이 조각들은 원문에 차례로 있어야 한다.
"""
import re
import unicodedata

TS = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
_TS_END = r"(?=[\s\])\-]|$)"
CUE_RE = re.compile(r"^\s*(?P<a>%s)\s*-->\s*(?P<b>%s)" % (TS, TS))
SPK = r"[^\d\s:\[\]()][^:\[\]()]{0,18}?"
HEAD_RE = re.compile(r"^(?P<spk>%s(?:\s?\d{1,2})?)\s+[\[(]?(?P<ts>%s)[\])]?\s*$" % (SPK, TS))
LEAD_RE = re.compile(r"^[\[(]?(?P<ts>%s)%s(?:\s*-->\s*%s)?[\])]?\s*[-:]?\s*(?P<rest>.*)$" % (TS, _TS_END, TS))
SPK_TS_RE = re.compile(r"^(?P<spk>%s(?:\s?\d{1,2})?)\s*[\[(](?P<ts>%s)[\])]\s*:?\s*(?P<rest>.+)$" % (SPK, TS))
SPK_RE = re.compile(r"^\[?(?P<spk>[^:\[\]()]{1,20}?)\]?\s*:\s+(?P<rest>.+)$")
VOICE_RE = re.compile(r"^<v(?:\.[^ >]*)?\s+(?P<spk>[^>]+)>")
TAG_RE = re.compile(r"<[^>]+>")
MD_RE = re.compile(r"^(?:#+\s+|[-*]\s+|>\s+)")

NEG_RE = re.compile(r"(?:^|[\s,.])(?:안|못)(?=\s|$)|안\s?(?:돼|되|해|했|하|가|와|봐|써|쓰|맞|드려|줘|주)|않|없|아니|말고|마세요|마십시오|모르|\bnot\b|\bnever\b|\bno\b|n't",
                    re.IGNORECASE)
TAIL_NEG_RE = re.compile(r"^\S{0,3}\s*(?:않|못|없|아니|말[고아]|안\s)")
CUT_RE = re.compile(r"…|\.\.\.|\[[^\]]*\]")
MIN_PIECE = 4      # 조각 하나에 글자 넷보다 적으면 확인할 수 없다
MAX_GAP = 400      # 줄인 곳(…)이 건너뛸 수 있는 글자 수


class Segment:
    __slots__ = ("start", "line", "speaker", "text")

    def __init__(self, start, line, speaker, text):
        self.start, self.line, self.speaker, self.text = start, line, speaker, text

    def __repr__(self):
        return "Segment(%r, %r, %r, %r)" % (self.start, self.line, self.speaker, self.text)


def nfc(s):
    return unicodedata.normalize("NFC", s)


def seconds(ts):
    """「01:02:03,5」 「02:03」 → 초. 시 · 분 · 초 가운데 앞이 빠지면 분:초로 본다."""
    ts = ts.replace(",", ".")
    parts = ts.split(":")
    sec = float(parts[-1])
    mins = int(parts[-2]) if len(parts) >= 2 else 0
    hours = int(parts[-3]) if len(parts) >= 3 else 0
    return hours * 3600 + mins * 60 + sec


def clock(sec):
    sec = int(round(sec))
    return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)


def read_text(path):
    """원문을 읽기만 한다(바꾸지 않는다). UTF-8 이 아니면 CP949 로 읽어 본다."""
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return nfc(data.decode(enc))
        except UnicodeDecodeError:
            continue
    raise ValueError("글자 꼴을 읽을 수 없습니다(UTF-8 · CP949 아님)")


def _speaker_prefix(text):
    m = SPK_RE.match(text)
    if m and len(m.group("spk").split()) <= 3 and not re.search(r"[.?!,]", m.group("spk")):
        return m.group("spk").strip(), m.group("rest").strip()
    return None, text


def parse_cues(lines):
    segs, i, n = [], 0, len(lines)
    while i < n:
        m = CUE_RE.match(lines[i])
        if not m:
            i += 1
            continue
        start = seconds(m.group("a"))
        i += 1
        while i < n and lines[i].strip():
            raw = lines[i].strip()
            spk = None
            v = VOICE_RE.match(raw)
            if v:
                spk = v.group("spk").strip()
            text = TAG_RE.sub("", raw).strip()
            if not spk:
                spk, text = _speaker_prefix(text)
            if text:
                segs.append(Segment(start, i + 1, spk, text))
            i += 1
    return segs


def parse_lines(lines):
    segs, cur_t, cur_spk = [], None, None
    for no, raw in enumerate(lines, 1):
        line = MD_RE.sub("", raw.strip()).replace("**", "").strip()
        if not line:
            continue
        m = HEAD_RE.match(line)
        if m:
            cur_t, cur_spk = seconds(m.group("ts")), m.group("spk").strip()
            continue
        m = SPK_TS_RE.match(line)
        if m:
            cur_t, cur_spk = seconds(m.group("ts")), m.group("spk").strip()
            segs.append(Segment(cur_t, no, cur_spk, m.group("rest").strip()))
            continue
        m = LEAD_RE.match(line)
        if m:
            cur_t = seconds(m.group("ts"))
            rest = m.group("rest").strip()
            if not rest:
                continue
            spk, rest = _speaker_prefix(rest)
            if spk:
                cur_spk = spk
            segs.append(Segment(cur_t, no, cur_spk, rest))
            continue
        spk, rest = _speaker_prefix(line)
        if spk:
            cur_spk = spk
        segs.append(Segment(cur_t, no, cur_spk, rest))
    return segs


def parse(path):
    text = read_text(path)
    lines = text.splitlines()
    if path.lower().endswith((".srt", ".vtt")) or any(CUE_RE.match(l) for l in lines[:40]):
        segs = parse_cues(lines)
        if segs:
            return segs
    return parse_lines(lines)


def has_times(segs):
    return any(s.start is not None for s in segs)


def norm(s):
    return "".join(c for c in nfc(s).casefold() if c.isalnum())


class Index:
    """조각을 이어 붙인 글. 견줄 글(글자 · 숫자만)의 자리마다 원래 글 자리와 조각 번호를 안다."""

    def __init__(self, segs):
        self.segs = segs
        raw, flat, raw_of, seg_of = [], [], [], []
        pos = 0
        for k, s in enumerate(segs):
            t = s.text + "\n"
            for j, ch in enumerate(t):
                for c in ch.casefold():
                    if c.isalnum():
                        flat.append(c)
                        raw_of.append(pos + j)
                        seg_of.append(k)
            raw.append(t)
            pos += len(t)
        self.raw = "".join(raw)
        self.flat = "".join(flat)
        self.raw_of = raw_of
        self.seg_of = seg_of


def pieces(quote):
    """인용을 줄인 곳(…) · 가린 곳([…]) 에서 끊는다. (견줄 조각 목록, 줄인 곳이 있었나)"""
    parts = CUT_RE.split(nfc(quote))
    out = [norm(p) for p in parts]
    return [p for p in out if p], len(parts) > 1


def _find_all(hay, needle):
    i = hay.find(needle)
    while i >= 0:
        yield i
        i = hay.find(needle, i + 1)


def find_quote(idx, quote):
    """인용이 원문에 있는 자리를 모두 찾는다.

    돌려주는 것: (자리 목록, 문제 목록). 자리는 {"seg": 조각, "spans": [(시작, 끝), …]}.
    문제는 원문에서 찾았어도 내보내면 안 되는 까닭(짧은 조각, 줄인 곳이 부정을 뺌)이다.
    """
    frags, _ = pieces(quote)
    if not frags:
        return [], ["빈 인용"]
    short = [f for f in frags if len(f) < MIN_PIECE]
    if short:
        return [], ["조각이 너무 짧아 확인할 수 없음(글자 %d개 미만)" % MIN_PIECE]
    hits = []
    for p in _find_all(idx.flat, frags[0]):
        spans, at, ok = [(p, p + len(frags[0]))], p + len(frags[0]), True
        for f in frags[1:]:
            q = idx.flat.find(f, at)
            if q < 0 or q - at > MAX_GAP:
                ok = False
                break
            spans.append((q, q + len(f)))
            at = q + len(f)
        if ok:
            hits.append({"seg": idx.segs[idx.seg_of[p]], "spans": spans})
    problems = []
    if hits:
        cut_neg = [h for h in hits if _drops_negation(idx, h["spans"])]
        if cut_neg and len(cut_neg) == len(hits):
            problems.append("줄이거나 자른 곳이 부정(안 · 않 · 못 · 없 …)을 뺌")
    return hits, problems


def _drops_negation(idx, spans):
    for (a, b), (c, d) in zip(spans, spans[1:]):
        gap = idx.raw[idx.raw_of[b - 1] + 1: idx.raw_of[c]]
        if NEG_RE.search(gap):
            return True
    end = idx.raw_of[spans[-1][1] - 1] + 1
    tail = re.split(r"[.?!\n]", idx.raw[end:end + 8])[0]
    return bool(TAIL_NEG_RE.search(tail))
