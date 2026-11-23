"""docsum.py: a rule-based summary of a document. NO AI writes anything here.

Every sentence in the result is copied word for word from the file. The program only scores sentences (how many of the
document's main words they hold, where they sit, whether they use words such as "this study" or "we found") and picks
the best few. It also pulls out the abstract, the author's own keywords, the section headings and the conclusion if the
file has them. Everything stays in memory.
"""
import re
from collections import Counter

MAX_SENT = 6

_STOP = set("""a about above after again all also am an and any are as at be because been before being below between both but by can could did do does
doing down during each few for from further had has have having he her here hers him his how i if in into is it its itself just me more most my no nor not
now of off on once only or other our ours out over own same she should so some such than that the their theirs them then there these they this those
through to too under until up very was we were what when where which while who whom why will with would you your et al fig figure table also may might
one two three however therefore thus using used use based shown show shows study studies paper research results result data""".split())

_HEADS = ("abstract", "introduction", "background", "review of related literature", "related literature", "literature review", "methodology", "methods",
          "materials and methods", "research design", "results", "findings", "results and discussion", "discussion", "conclusion", "conclusions",
          "summary", "recommendations", "limitations", "references", "bibliography", "acknowledgements", "acknowledgments")
_HEAD_RE = re.compile(r"^\s*(?:(?:\d{1,2}|[IVX]{1,4})[.)]?\s+)?(" + "|".join(re.escape(h) for h in sorted(_HEADS, key=len, reverse=True)) + r")\s*[:.]?\s*$", re.I)
_CUE = re.compile(r"\b(this (?:study|paper|research|article|review|report)|we (?:found|show|propose|conclude|examine|investigate)|the (?:aim|purpose|objective|goal)s?|"
                  r"results? (?:show|indicate|reveal|suggest|demonstrate)|findings? (?:show|indicate|reveal|suggest)|(?:in )?conclusion|concluded?|"
                  r"(?:significant|major|main|key|important)ly?|recommend\w*|highlight\w*)\b", re.I)
_ABBR = re.compile(r"\b(?:et al|e\.g|i\.e|etc|fig|figs|vs|no|nos|dr|mr|mrs|ms|prof|approx|cf|ca|vol|pp|p|sp|spp|inc|ltd|st)\.$", re.I)


def repair_spaces(pages):
    """Some PDFs come out as 'us e', 'tha t', 'l ight'. Join two pieces when the joined word is common in this same document
    and at least one piece is rare on its own. Uses only the document's own words (no dictionary, no AI)."""
    vocab = Counter(w.lower() for p in pages for w in re.findall(r"(?<![A-Za-z])[A-Za-z]{1,}(?![A-Za-z])", p))
    def fix_line(line):
        toks = line.split(" ")
        for _ in range(3):
            out, i, changed = [], 0, False
            while i < len(toks):
                a = toks[i]
                if i + 1 < len(toks) and a.isalpha() and toks[i + 1][:1].isalpha():
                    b = toks[i + 1]
                    core = re.match(r"[A-Za-z]+", b)
                    bw = core.group(0) if core else ""
                    comb = (a + bw).lower()
                    if bw and (len(comb) >= 4 or (len(comb) == 3 and min(len(a), len(bw)) == 1 and a.lower() not in ('a', 'i'))) and vocab[comb] >= 2 and (vocab[a.lower()] <= 0.4 * vocab[comb] or vocab[bw.lower()] <= 0.4 * vocab[comb]):
                        out.append(a + b); i += 2; changed = True
                        continue
                out.append(a); i += 1
            toks = out
            if not changed:
                break
        return " ".join(toks)
    return ["\n".join(fix_line(l) for l in p.split("\n")) for p in pages]


def _norm_line(l):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", l.strip().lower()))


def _clean_pages(pages):
    """Drop headers/footers that repeat on many pages, join hard-wrapped lines into paragraphs. Pages are joined with \\f."""
    if len(pages) >= 4:
        seen = Counter()
        for p in pages:
            for l in set(_norm_line(x) for x in p.split("\n") if 3 <= len(x.strip()) <= 120):
                seen[l] += 1
        junk = {l for l, c in seen.items() if c >= max(3, len(pages) // 3)}
    else:
        junk = set()
    out = []
    for p in pages:
        lines = [l.rstrip() for l in p.split("\n")]
        lines = [l for l in lines if _norm_line(l) not in junk]
        par, buf = [], []
        for l in lines:
            s = l.strip()
            if not s:
                if buf:
                    par.append(" ".join(buf)); buf = []
                continue
            if _HEAD_RE.match(s) and len(s) < 60:                     # keep headings on their own line
                if buf:
                    par.append(" ".join(buf)); buf = []
                par.append(s); continue
            if buf and buf[-1].endswith("-") and s[:1].islower():
                buf[-1] = buf[-1][:-1] + s
            else:
                buf.append(s)
        if buf:
            par.append(" ".join(buf))
        out.append("\n".join(par))
    return "\f".join(out)


def _cut_references(full):
    m = None
    for mm in re.finditer(r"(?im)^\s*(?:references|bibliography|works cited|literature cited)\s*:?\s*$", full):
        if mm.start() > len(full) * 0.35:
            m = mm
    return full[:m.start()] if m else full


def _abstract(full):
    m = re.search(r"(?im)^\s*abstract\s*[:.\-—]?\s*(.*)$", full[:12000])
    if not m:
        return ""
    rest = (m.group(1) + "\n" + full[m.end():m.end() + 3500]).strip()
    stop = re.search(r"(?im)^\s*(?:key ?words?|index terms|introduction|1[.)]?\s+introduction|i\.\s+introduction)\b", rest)
    if stop:
        rest = rest[:stop.start()]
    inline = re.search(r"\*\s*Corresponding|Corresponding [Aa]uthor|\bKey ?words?\s*:|\bIndex terms\b|\bReceived\s*:|Article published|\*\s*E-?mail", rest[150:])
    if inline:
        rest = rest[:150 + inline.start()]
    rest = re.sub(r"\s+", " ", rest.replace("\f", " ")).strip()
    return rest[:2200] if len(rest) > 80 else ""


def _keywords_line(full):
    m = re.search(r"(?im)^\s*(?:key ?words?|index terms)\s*[:\-—]\s*(.+)$", full[:15000])
    if not m:
        return []
    line = re.split(r"Article published|\bReceived\b|http", m.group(1))[0]
    parts = [re.sub(r"\s+", " ", p).strip(" .;") for p in re.split(r"[;,·•|]", line)]
    return [p for p in parts if 2 < len(p) < 40 and not re.search(r"\d", p)][:10]


def _sections(full):
    seen, out = set(), []
    for l in full.replace("\f", "\n").split("\n"):
        m = _HEAD_RE.match(l.strip()) if len(l.strip()) < 60 else None
        if m:
            k = m.group(1).lower()
            if k not in seen and k not in ("references", "bibliography", "acknowledgements", "acknowledgments"):
                seen.add(k); out.append(m.group(1).title())
    return out


def _section_text(full, names, limit=900):
    pat = re.compile(r"(?im)^\s*(?:(?:\d{1,2}|[IVX]{1,4})[.)]?\s+)?(?:" + "|".join(names) + r")\s*[:.]?\s*$")
    ms = list(pat.finditer(full))
    if not ms:
        return ""
    m = ms[-1]
    seg = full[m.end():m.end() + 4000]
    nxt = re.search(r"(?im)^\s*(?:(?:\d{1,2}|[IVX]{1,4})[.)]?\s+)?(?:" + "|".join(re.escape(h) for h in _HEADS) + r")\s*[:.]?\s*$", seg)
    if nxt:
        seg = seg[:nxt.start()]
    seg = re.sub(r"\s+", " ", seg.replace("\f", " ")).strip()
    return seg[:limit].rsplit(" ", 1)[0] + ("…" if len(seg) > limit else "") if len(seg) > 80 else ""


def _split_sentences(full):
    """[(start, text)] with start offsets so the page can be worked out."""
    out, start = [], 0
    for m in re.finditer(r"(?<=[.!?])[\"”’)]?\s+(?=[A-Z“\"(\[])|\n", full):
        seg = full[start:m.start() + (1 if full[m.start():m.start() + 1] in ".!?" else 0)]
        if _ABBR.search(full[start:m.start() + 1].strip()) and full[m.start():m.start() + 1] != "\n":
            continue
        out.append((start, seg)); start = m.end()
    out.append((start, full[start:]))
    return out


def _words(s):
    return [re.sub(r"(?<=[a-z]{3})(?:ies|es|s)$", "", w) for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in _STOP]


def _ok_sentence(s):
    s = s.replace("\f", " ").strip()
    n = len(s.split())
    if not 10 <= n <= 55 or len(s) > 420:
        return False
    if re.search(r"https?://|www\.|@|\bdoi\b|©|copyright|all rights reserved|^\s*(fig|figure|table|source)\b", s, re.I):
        return False
    letters = sum(c.isalpha() for c in s)
    if letters / max(1, len(s)) < 0.72 or sum(c.isdigit() for c in s) / max(1, len(s)) > 0.12:
        return False
    if len(re.findall(r"\((?:[^()]*?)(?:19|20)\d{2}[a-z]?\)", s)) >= 3 or s.count(" et al") >= 3:
        return False
    return s[:1].isupper() and s.rstrip()[-1:] in ".!?”\""


def summarise(text, pages=None):
    """text: the whole document. pages: optional list of page texts (PDF). Returns a dict, or None when there is too little text."""
    if not text or len(text.split()) < 120:
        return None
    pgs = repair_spaces(pages if pages else [text])
    full = _cut_references(_clean_pages(pgs))
    words_total = len(text.split())
    abstract, kws_file = _abstract(full), _keywords_line(full)
    conclusion = _section_text(full, ("conclusions?", "summary and conclusions?", "conclusions? and recommendations?"))
    body = full
    freq = Counter(w for s in re.split(r"[\f\n]", body) for w in _words(s))
    top = freq.most_common(1)[0][1] if freq else 1
    main = {w for w, _ in freq.most_common(30)}
    cands = []
    n_chars = max(1, len(body))
    for st, s in _split_sentences(body):
        if not _ok_sentence(s):
            continue
        ws = _words(s)
        if len(ws) < 5:
            continue
        sc = sum(freq[w] for w in set(ws) if w in main) / (len(ws) ** 0.5 * top)
        cites = len(re.findall(r"\((?:[^()]*?)(?:19|20)\d{2}[a-z]?\)", s))
        sc *= 1 + (0.5 if _CUE.search(s) else 0) + (0.15 if st < n_chars * 0.2 else 0) + (0.15 if st > n_chars * 0.8 else 0)
        sc *= 0.6 if cites else 1
        cands.append((sc, st, s.replace("\f", " ").strip(), set(ws), body.count("\f", 0, st) + 1))
    cands.sort(key=lambda c: -c[0])
    chosen = []
    for sc, st, s, ws, pg in cands:
        if len(chosen) >= MAX_SENT:
            break
        if abstract and s[:60] in abstract:
            continue
        if any(len(ws & c[3]) / max(1, len(ws | c[3])) > 0.45 for c in chosen):
            continue
        chosen.append((sc, st, s, ws, pg))
    chosen.sort(key=lambda c: c[1])
    kws = kws_file or [w for w, _ in freq.most_common(24) if len(w) > 4][:8]
    npages = len(pages) if pages else 0
    return {"abstract": abstract, "conclusion": conclusion, "keywords": kws, "keywords_from_file": bool(kws_file),
            "sections": _sections(full)[:12],
            "key_sentences": [{"text": s, "page": pg if pages else 0} for _, _, s, _, pg in chosen],
            "stats": {"words": words_total, "pages": npages, "minutes": max(1, round(words_total / 220))}}
