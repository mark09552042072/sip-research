"""searchplus.py - rule-based extras for Search Papers. NO AI writes anything here.

  * merge_duplicates : one card per paper even when OpenAlex, Crossref and arXiv list it with different spelling,
                       a subtitle, or as a preprint and a journal version. The best details of every copy are combined.
  * match_label      : Strong / Partial / Weak match with a short reason, worked out from the search words (rules only).
  * kind filters     : "reviews only" and "published journal articles only (no preprints)".
  * is_country       : papers from a country you pick (author institutions there, or the country named in the title/abstract).
  * annotate         : adds the labels to a list of results.
Lives next to engine.py. Everything fails safe: if something goes wrong, search works as before."""
import re
import unicodedata

from searchhelp import query_parts, strong_terms, synonym_terms, STOPWORDS, parse_operators

# ───────────────────────── duplicates ─────────────────────────
_ARTICLES = ("the ", "a ", "an ")
_PLACEHOLDER = {"", "crossref", "arxiv", "openalex", "semantic scholar", "pubmed", "europe pmc"}


def _fold(text):
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def norm_title(title):
    t = re.sub(r"[^a-z0-9]+", " ", _fold(title)).strip()
    for a in _ARTICLES:
        if t.startswith(a):
            t = t[len(a):]
    return t


def _main_title(title):
    """The part before a subtitle ('Title: subtitle' or 'Title - subtitle')."""
    t = re.split(r"\s*[:–—]\s+|\s+-\s+", title or "", maxsplit=1)[0]
    return norm_title(t)


def _doi(p):
    d = (p.get("doi") or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d


def _year(p):
    try:
        return int(p.get("year"))
    except (TypeError, ValueError):
        return None


def _surname(p):
    au = p.get("authors") or []
    if not au:
        return ""
    a = au[0] if isinstance(au[0], str) else (au[0] or {}).get("name", "")
    a = _fold(a).strip()
    if "," in a:
        return a.split(",")[0].strip()
    parts = a.split()
    return parts[-1] if parts else ""


def _src(p):
    s = (p.get("data_source") or "").lower()
    for key, label in (("openalex", "OpenAlex"), ("crossref", "Crossref"), ("arxiv", "arXiv")):
        if key in s:
            return label
    return ""


def is_preprint(p):
    t = (p.get("type") or "").lower()
    return t in ("preprint", "posted-content") or "arxiv" in (p.get("data_source") or "").lower() \
        or (p.get("journal") or "").strip().lower() in ("arxiv",)


def _quality(p):
    """Which copy should be the main one: a journal version beats a preprint; then more complete details; then more citations."""
    journal = (p.get("journal") or "").strip().lower()
    return (0 if is_preprint(p) else 1,
            1 if journal not in _PLACEHOLDER else 0,
            sum(1 for k in ("volume", "issue", "pages", "doi") if p.get(k)),
            p.get("citations") or 0)


def merge_duplicates(papers):
    papers = [p for p in papers if (p.get("title") or "").strip()]
    n = len(papers)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_doi, by_title, by_main = {}, {}, {}
    for i, p in enumerate(papers):
        d = _doi(p)
        if d and not d.startswith("http"):
            if d in by_doi: union(by_doi[d], i)
            else: by_doi[d] = i
        nt = norm_title(p["title"])
        if len(nt) >= 12:
            for j in by_title.get(nt, []):
                yi, yj = _year(p), _year(papers[j])
                if yi is None or yj is None or abs(yi - yj) <= 3:
                    union(j, i)
            by_title.setdefault(nt, []).append(i)
        mt = _main_title(p["title"])
        if len(mt) >= 25:
            for j in by_main.get(mt, []):
                yi, yj = _year(p), _year(papers[j])
                si, sj = _surname(p), _surname(papers[j])
                if (yi is None or yj is None or abs(yi - yj) <= 1) and (not si or not sj or si == sj):
                    union(j, i)
            by_main.setdefault(mt, []).append(i)

    groups, order = {}, []
    for i in range(n):
        r = find(i)
        if r not in groups:
            groups[r] = []
            order.append(r)
        groups[r].append(i)

    out = []
    for r in order:
        copies = [papers[i] for i in groups[r]]
        if len(copies) == 1:
            p = copies[0]
            s = _src(p)
            if s:
                p["found_in"] = [s]
            out.append(p)
            continue
        copies.sort(key=_quality, reverse=True)
        keep = dict(copies[0])
        found = []
        for c in copies:
            s = _src(c)
            if s and s not in found:
                found.append(s)
        for c in copies[1:]:
            for k in ("journal", "volume", "issue", "pages", "publisher", "type", "date", "edition"):
                if not keep.get(k) or (k == "journal" and (keep.get(k) or "").strip().lower() in _PLACEHOLDER):
                    if c.get(k) and (k != "journal" or (c.get(k) or "").strip().lower() not in _PLACEHOLDER):
                        keep[k] = c[k]
            if not keep.get("doi") and c.get("doi"):
                keep["doi"] = c["doi"]
            if not keep.get("year") and c.get("year"):
                keep["year"] = c["year"]
            if not keep.get("concepts") and c.get("concepts"):
                keep["concepts"] = c["concepts"]
            if len(c.get("authors") or []) > len(keep.get("authors") or []) and _surname(c) == _surname(keep):
                keep["authors"] = c["authors"]
            if c.get("countries"):
                keep["countries"] = sorted(set(keep.get("countries") or []) | set(c["countries"]))
            if (c.get("citations") or 0) > (keep.get("citations") or 0):
                keep["citations"] = c["citations"]
            if c.get("is_oa") and not keep.get("is_oa"):
                keep["is_oa"] = True
                keep["oa_url"] = c.get("oa_url") or keep.get("oa_url")
            if is_preprint(c) and not is_preprint(keep) and c.get("oa_url"):
                keep["preprint_url"] = c["oa_url"]
        keep["found_in"] = found
        keep["merged_count"] = len(copies)
        out.append(keep)
    return out


# ───────────────────────── paper kind and place ─────────────────────────
_REVIEW_TITLE = re.compile(r"\b(systematic review|literature review|scoping review|narrative review|critical review|integrative review|"
                           r"umbrella review|meta-?analysis|review of the literature|a review|an? (?:brief |short |comprehensive |critical )?review|"
                           r"review article|state[- ]of[- ]the[- ]art review|review of)\b", re.I)


def is_review(p):
    if (p.get("type") or "").lower() == "review":
        return True
    return bool(_REVIEW_TITLE.search(p.get("title") or ""))


def is_journal(p):
    """A published journal article. Not a check of peer review, only 'not a preprint, book, thesis or report'."""
    if is_preprint(p):
        return False
    t = (p.get("type") or "").lower()
    if t and t not in ("article", "journal-article", "review"):
        return False
    return (p.get("journal") or "").strip().lower() not in _PLACEHOLDER or t in ("article", "journal-article", "review")


# (code, name, other names, may the name be searched in the text?). Names that are also common words or
# people's names (Georgia, Jordan, Turkey, Chad, Niger...) are matched by author affiliation only.
COUNTRIES = [
("AR","Argentina",(),1),("AU","Australia",(),1),("AT","Austria",(),1),("BD","Bangladesh",(),1),("BE","Belgium",(),1),
("BR","Brazil",("brasil",),1),("BN","Brunei",(),1),("KH","Cambodia",(),1),("CM","Cameroon",(),1),("CA","Canada",(),1),
("CL","Chile",(),1),("CN","China",(),1),("CO","Colombia",(),1),("CR","Costa Rica",(),1),("HR","Croatia",(),1),
("CU","Cuba",(),1),("CZ","Czech Republic",("czechia",),1),("DK","Denmark",(),1),("EC","Ecuador",(),1),("EG","Egypt",(),1),
("ET","Ethiopia",(),1),("FI","Finland",(),1),("FR","France",(),1),("DE","Germany",(),1),("GH","Ghana",(),1),
("GR","Greece",(),1),("GT","Guatemala",(),1),("HK","Hong Kong",(),1),("HU","Hungary",(),1),("IS","Iceland",(),1),
("IN","India",(),1),("ID","Indonesia",(),1),("IR","Iran",(),1),("IQ","Iraq",(),1),("IE","Ireland",(),1),
("IL","Israel",(),1),("IT","Italy",(),1),("JM","Jamaica",(),1),("JP","Japan",(),1),("JO","Jordan",(),0),
("KZ","Kazakhstan",(),1),("KE","Kenya",(),1),("KW","Kuwait",(),1),("LA","Laos",(),1),("LB","Lebanon",(),1),
("MY","Malaysia",(),1),("MX","Mexico",(),1),("MM","Myanmar",("burma",),1),("MA","Morocco",(),1),("NP","Nepal",(),1),
("NL","Netherlands",("holland",),1),("NZ","New Zealand",(),1),("NG","Nigeria",(),1),("NO","Norway",(),1),
("PK","Pakistan",(),1),("PS","Palestine",(),1),("PA","Panama",(),1),("PE","Peru",(),1),("PH","Philippines",("philippine",),1),
("PL","Poland",(),1),("PT","Portugal",(),1),("QA","Qatar",(),1),("RO","Romania",(),1),("RU","Russia",(),1),
("SA","Saudi Arabia",(),1),("SN","Senegal",(),1),("RS","Serbia",(),1),("SG","Singapore",(),1),("SK","Slovakia",(),1),
("SI","Slovenia",(),1),("ZA","South Africa",(),1),("KR","South Korea",("korea",),1),("ES","Spain",(),1),
("LK","Sri Lanka",(),1),("SE","Sweden",(),1),("CH","Switzerland",(),1),("TW","Taiwan",(),1),("TZ","Tanzania",(),1),
("TH","Thailand",(),1),("TR","Turkey",("t\u00fcrkiye",),0),("UG","Uganda",(),1),("UA","Ukraine",(),1),
("AE","United Arab Emirates",("uae",),1),("GB","United Kingdom",("uk","great britain","britain"),1),
("US","United States",("usa","u.s.","united states of america"),1),("UY","Uruguay",(),1),("UZ","Uzbekistan",(),1),
("VE","Venezuela",(),1),("VN","Vietnam",("viet nam",),1),("ZM","Zambia",(),1),("ZW","Zimbabwe",(),1),
]
COUNTRY_NAME = {c: n for c, n, _, _ in COUNTRIES}
_COUNTRY_RX = {}
for _c, _n, _alt, _ok in COUNTRIES:
    if _ok:
        _COUNTRY_RX[_c] = re.compile(r"(?<![A-Za-z])(?:" + "|".join(re.escape(x) for x in (_n,) + tuple(_alt)) + r")(?![A-Za-z])", re.I)


def is_country(p, code):
    """From this country: an author is at an institution there (OpenAlex), or the country is named in the title or abstract."""
    code = (code or "").upper()
    if code in (p.get("countries") or []):
        return True
    rx = _COUNTRY_RX.get(code)
    return bool(rx and rx.search((p.get("title") or "") + " " + (p.get("abstract") or "")))


def type_ok(p, f):
    kind = (f or {}).get("kind") or ""
    if kind == "review" and not is_review(p):
        return False
    if kind == "journal" and not is_journal(p):
        return False
    if (f or {}).get("country") and not is_country(p, f["country"]):
        return False
    return True


# ───────────────────────── match labels ─────────────────────────
_LABEL = {"strong": "Strong match", "partial": "Partial match", "weak": "Weak match"}


def _term_in(text, term):
    from engine import term_in
    return term_in(text, term)


def match_label(p, query):
    """{'level','label','reason','found','missing'} or None when the search has no main words."""
    parts = query_parts(query)
    opt = set(parts["optional"])
    main = [t for t in strong_terms(parts["all"]) if t not in opt]
    main = list(dict.fromkeys(main))
    if not main:
        return None
    title, abstract = p.get("title") or "", p.get("abstract") or ""
    in_t = [t for t in main if _term_in(title, t)]
    in_a = [t for t in main if t not in in_t and abstract and _term_in(abstract, t)]
    syn = []
    for t in main:
        if t in in_t or t in in_a:
            continue
        for s in synonym_terms(t):
            if _term_in(title, s) or (abstract and _term_in(abstract, s)):
                syn.append((t, s))
                break
    found = in_t + in_a + [t for t, _ in syn]
    missing = [t for t in main if t not in found]
    n, k = len(main), len(found)
    has_abs = bool(abstract.strip())
    quote = lambda ws: ", ".join("“%s”" % w for w in ws)
    tail = "" if has_abs else " This source sent no abstract, so only the title was checked."

    if p.get("smart_only") and k == 0:
        level, reason = "weak", "Found by meaning (a similar topic). None of your exact words appear."
    elif p.get("fulltext_hit") and k < n:
        level = "partial" if k else "weak"
        reason = "Your words are inside the paper's text, not in its title or abstract."
    elif k == n and not syn and len(in_t) * 2 >= n:
        level = "strong"
        reason = ("All your main words are in the title." if len(in_t) == n else
                  "Your main words are in the title and the abstract.")
    elif k == n:
        level = "partial"
        if syn:
            reason = "Uses a similar word: " + ", ".join("“%s” for “%s”" % (s, t) for t, s in syn) + "."
        else:
            reason = "All your words appear, mostly in the abstract, not the title."
    elif k * 2 >= n and k > 0:
        level = "partial"
        reason = "Has %d of %d main words (%s). Missing: %s." % (k, n, quote(found), quote(missing))
    else:
        level = "weak"
        reason = ("Only %d of %d main words (%s)." % (k, n, quote(found))) if k else "None of your main words are in the title or abstract."
    if not has_abs and level == "strong" and len(in_t) < n:
        level = "partial"
    if p.get("smart") and not p.get("smart_only") and level != "weak":
        reason += " Also moved up by Smart search."
    return {"level": level, "label": _LABEL[level], "reason": (reason + (tail if level != "strong" else "")).strip(),
            "found": found, "missing": missing}


# ───────────────────────── annotate ─────────────────────────
def annotate(results, query):
    """Add p['match'] to every result. Run BEFORE abstracts are hidden, so the labels can read them."""
    for p in results:
        try:
            p["match"] = match_label(p, query)
        except Exception:
            p["match"] = None
    return results


# ───────────────────────── meaning search for questions ─────────────────────────
_Q_START = re.compile(r"^(what|why|how|does|do|did|is|are|can|could|which|who|when|where|should|will)\b", re.I)


def looks_like_question(query):
    """A sentence or a question is better served by meaning search than by exact words."""
    q = (query or "").strip()
    if not q:
        return False
    try:
        if parse_operators(q)["active"]:
            return False
    except Exception:
        pass
    words = re.findall(r"[A-Za-z][A-Za-z\-]{2,}", q)
    content = [w for w in words if w.lower() not in STOPWORDS]
    return ("?" in q and len(words) >= 3) or (bool(_Q_START.match(q)) and len(words) >= 4) or len(content) >= 6
