"""engine.py — ONE shared paper-search engine.
Search Papers, Answer Finder, Source Tracer and Topic Finder all use these functions, so the
filters (sources, years, Open Access, sort, word-in) behave the same everywhere."""
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from core import (RESULTS_PER_SOURCE, search_arxiv, search_crossref,
                  search_openalex, _safe_terms, hide_restricted_abstracts, note_error, pop_error)
from searchhelp import synonym_terms, recency_bonus, citation_points, content_terms, strong_terms

# PubMed and Europe PMC are paused: their abstracts and articles are publisher-copyrighted.
ALL_SOURCES = ["openalex", "arxiv", "crossref"]
SOURCE_LABELS = {"openalex": "OpenAlex", "arxiv": "arXiv", "crossref": "Crossref"}

def to_int(v):
    try:
        return int(v)
    except (ValueError, TypeError):
        return None

def _country(code, legacy_ph=None):
    c = str(code or "").strip().upper()
    if len(c) == 2 and c.isalpha():
        return c
    return "PH" if str(legacy_ph).lower() in ("1", "true") else ""     # old history links used ph=1

def read_filters(get):
    """Read the shared filters. `get` is request.args.get, or a dict's .get (JSON body)."""
    src = get("sources")
    if isinstance(src, str):
        src = src.split(",")
    chosen = [s for s in (src if isinstance(src, (list, tuple)) else []) if s in ALL_SOURCES]
    oa = get("oa")
    sort = get("sort")
    field = get("field")
    yf, yt = to_int(get("year_from")), to_int(get("year_to"))
    if yf and yt and yf > yt:
        yf, yt = yt, yf                                   # forgiving: swap reversed years
    return {
        "sources":   chosen or list(ALL_SOURCES),
        "year_from": yf,
        "year_to":   yt,
        "oa_only":   oa is True or str(oa).lower() in ("1", "true"),
        "sort":      sort if sort in ("cited", "recent", "match") else "cited",
        "field":     field if field in ("title", "abstract", "both", "fulltext") else "both",
        "recent_pref": str(get("recent")).lower() in ("1", "true"),
        "smart":     str(get("smart")).lower() in ("1", "true"),
        "kind":      get("kind") if get("kind") in ("review", "journal") else "",   # reviews only / published journal articles only
        "country":   _country(get("country"), get("ph")),                           # papers from one country (two-letter code)
    }

def merge_dedupe(papers):
    """One entry per paper, even when the sources spell the title differently or one is a preprint of the other
    (see searchplus.merge_duplicates). If that ever fails, the simple merge below is used."""
    try:
        from searchplus import merge_duplicates
        return merge_duplicates(papers)
    except Exception:
        return _merge_dedupe_simple(papers)

def _merge_dedupe_simple(papers):
    """One entry per paper. Same DOI/title in several sources -> keep the most-cited copy."""
    best = {}
    for p in papers:
        doi = (p.get("doi") or "").strip().lower().replace("https://doi.org/", "")
        key = doi or (p.get("title") or "").strip().lower()[:60]
        if not key:
            continue
        old = best.get(key)
        if old is None:
            best[key] = p
            continue
        keep, other = (p, old) if (p.get("citations") or 0) > (old.get("citations") or 0) else (old, p)
        if other.get("is_oa") and not keep.get("is_oa"):
            keep["is_oa"] = True
            keep["oa_url"] = keep.get("oa_url") or other.get("oa_url")
        best[key] = keep
    return list(best.values())

def sort_date(p):
    """ISO date for ordering; year-only papers sort as 'YYYY-00-00' (before dated ones that year)."""
    d = (p.get("date") or "").strip()
    if d:
        return d
    y = to_int(p.get("year"))
    return f"{y:04d}-00-00" if y else ""

def norm(text):
    """Lowercase and strip accents (é -> e)."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()

def compact(text):
    """Letters+digits only (spaces, - _ / . etc. removed), plus a flag per character
    saying whether it begins a word in the original text."""
    chars, starts, new_word = [], [], True
    for c in norm(text):
        if c.isalnum():
            chars.append(c); starts.append(new_word); new_word = False
        else:
            new_word = True
    return "".join(chars), starts

def term_in(text, term):
    """Is the word in the text? Handles plurals, accents and spelling variants such as
    'bio-fuel', 'bio fuel', 'bio_fuel' for 'biofuel'. A compact match must begin at the
    start of a word, so 'heart' does not match 'the art'."""
    t = norm(term)
    if t and t in norm(text):
        return True
    ct = "".join(c for c in t if c.isalnum())
    if not ct:
        return False
    comp, starts = compact(text)
    i = comp.find(ct)
    while i != -1:
        if starts[i]:
            return True
        i = comp.find(ct, i + 1)
    return False

def matches_field(p, terms, field):
    """Check that every search word really sits in the chosen part of the paper."""
    title    = p.get("title") or ""
    abstract = p.get("abstract") or ""
    if field == "title":
        return all(term_in(title, t) for t in terms)
    if abstract:
        if field == "abstract":
            return all(term_in(abstract, t) for t in terms)
        return all(term_in(title, t) or term_in(abstract, t) for t in terms)
    if "pubmed" in (p.get("data_source") or "").lower():
        return True                    # PubMed matched in its own index; it sends no abstract
    return field == "both" and all(term_in(title, t) for t in terms)

def term_weights(papers, terms):
    """Rare words matter more. A word found in almost every result tells you little about the topic
    (weight 0.6); a word found in only a few results tells you a lot (weight up to 1.6)."""
    n = len(papers)
    if n < 5:
        return {}
    out = {}
    for t in terms:
        df = sum(1 for p in papers if term_in(p.get("title") or "", t) or term_in(p.get("abstract") or "", t))
        out[t] = 0.6 + (1 - df / n)
    return out

def relevance(p, terms, weights=None, optional=()):
    """How well a paper matches the search words. Words that say what the search is about
    (tomato, chlorophyll) are worth 3 points in the title and 1 in the abstract, times a rarity
    weight. Generic research words (study, effect) and (bracketed) words are worth much less.
    A synonym counts half. Words that appear next to each other, like "chlorophyll content",
    earn a phrase bonus, and so does having every main word in the title."""
    terms = content_terms(terms)                 # ignore "the", "of", "vs", ...
    strong = [t for t in strong_terms(terms) if t not in optional]
    weights = weights or {}
    title, abstract = p.get("title") or "", p.get("abstract") or ""
    score, in_title = 0.0, 0
    for t in terms:
        weak = t not in strong
        w = 1 if weak else weights.get(t, 1)
        syn = synonym_terms(t)
        if term_in(title, t):
            score += (1 if weak else 3) * w
            in_title += 0 if weak else 1
        elif any(term_in(title, s) for s in syn):
            score += (0.5 if weak else 1.5) * w
        if term_in(abstract, t):
            score += (0.3 if weak else 1) * w
        elif any(term_in(abstract, s) for s in syn):
            score += (0.15 if weak else 0.5) * w
    nt, na = norm(title), norm(abstract)
    for a, b in zip(terms, terms[1:]):           # neighbouring words found together
        pair = norm(a + " " + b)
        if pair in nt:   score += 1.5
        elif pair in na: score += 0.5
    if strong and in_title == len(strong):
        score += 2
        if len(strong) > 1 and norm(" ".join(strong)) in nt:
            score += 3
    return score

def _coverage(p, terms, optional=()):
    """0..1 = share of the main search words found in the title or abstract (a synonym counts).
    Citation credit is multiplied by this squared, so a famous paper that only matches one
    word of a long search no longer beats papers that match most of them."""
    strong = [t for t in strong_terms(content_terms(terms)) if t not in optional]
    if not strong:
        return 1.0
    text_t, text_a = p.get("title") or "", p.get("abstract") or ""
    got = 0
    for t in strong:
        if term_in(text_t, t) or term_in(text_a, t) or any(term_in(text_t, s) or term_in(text_a, s) for s in synonym_terms(t)):
            got += 1
    return got / len(strong)

def rank_score(p, terms, f, weights=None, optional=()):
    """Best-match score = how well it matches + a little credit for citations
    + (only when 'Prefer newer papers' is on) a bonus for recent years."""
    s = relevance(p, terms, weights, optional) + citation_points(p.get("citations")) * _coverage(p, terms, optional) ** 2
    if f.get("recent_pref"):
        s += recency_bonus(p.get("year"))
    return s

def _type_ok(p, f):
    """'Reviews only', 'published journal articles only' and 'Philippines-related' (rules are in searchplus.py)."""
    if not (f.get("kind") or f.get("country")):
        return True
    try:
        from searchplus import type_ok
        return type_ok(p, f)
    except Exception:
        return True

def apply_filters_and_sort(papers, f, query=""):
    """Safety net: sources that ignore year/OA/field options are filtered here."""
    terms = _safe_terms(query)
    out = []
    for p in papers:
        if f.get("field") in ("title", "abstract") and terms and not matches_field(p, terms, f["field"]):
            continue
        y = to_int(p.get("year"))
        if f["year_from"] and (y is None or y < f["year_from"]): continue
        if f["year_to"]   and (y is None or y > f["year_to"]):   continue
        if f["oa_only"] and not p.get("is_oa"):                  continue
        if not _type_ok(p, f):                                   continue
        out.append(p)
    if terms:                                   # every result gets a score the page can sort by
        for p in out:
            p["score"] = round(rank_score(p, terms, f), 2)
    if f["sort"] == "match" and terms:
        out.sort(key=lambda x: (x["score"], x.get("citations") or 0), reverse=True)
    elif f["sort"] == "recent":
        out.sort(key=lambda x: (sort_date(x), x.get("citations") or 0), reverse=True)
    else:
        out.sort(key=lambda x: x.get("citations") or 0, reverse=True)
    return out

_SRC_CACHE, _SRC_TTL = {}, 600          # repeat searches within 10 minutes are answered from memory

def _cache_key(query, page, f, per_source, loose):
    pool = f["sort"] if f["sort"] != "match" else ("recent" if f.get("recent_pref") else "cited")
    return (query, page, tuple(sorted(f["sources"])), f["year_from"], f["year_to"], bool(f["oa_only"]), pool,
            f["field"], bool(loose), f.get("kind") or "", f.get("country") or "", per_source)

def _record(f, label, n, err, secs, cached=False):
    """What happened with each source (first search of the request wins). The page turns this into plain-language notes."""
    st = f.setdefault("src_status", {})
    if label not in st:
        st[label] = {"n": n, "err": err, "secs": secs, "cached": cached}

def _run_job(name, fn, *a, **k):
    t = time.time()
    try:
        res = fn(*a, **k)
    except Exception:
        res = None
        note_error("failed")
    return name, res, pop_error(), round(time.time() - t, 1)

def search_sources(query, page, f, per_source=RESULTS_PER_SOURCE, loose=False):
    """Ask every selected source in parallel. Returns (raw_papers, openalex_total).
    Answers are remembered for 10 minutes (only when every source answered), and what each source did is noted in f["src_status"]."""
    key = _cache_key(query, page, f, per_source, loose)
    hit = _SRC_CACHE.get(key)
    if hit and time.time() - hit[0] < _SRC_TTL:
        for label, n in hit[3].items():
            _record(f, label, n, "", 0, True)
        return [dict(p) for p in hit[1]], hit[2]
    pool_sort = f["sort"]
    if pool_sort == "match":              # the sources can only pre-sort by citations or date,
        pool_sort = "recent" if f.get("recent_pref") else "cited"   # so we collect that pool and re-rank it ourselves
    kw = dict(year_from=f["year_from"], year_to=f["year_to"], oa_only=f["oa_only"],
              sort=pool_sort, field=f["field"], loose=loose)
    fns = {"openalex": search_openalex, "arxiv": search_arxiv, "crossref": search_crossref}
    raw, total, counts, failed = [], 0, {}, False
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(_run_job, s, fns[s], query, page, per_source, **kw) for s in f["sources"] if s in fns]
        xf = ",".join(x for x in (("authorships.countries:" + f["country"]) if f.get("country") else "",
                                  "type:review" if f.get("kind") == "review" else "",
                                  "type:article" if f.get("kind") == "journal" else "") if x)
        if xf and "openalex" in f["sources"]:          # a second OpenAlex search made only of what the filters ask for,
            futs.append(ex.submit(_run_job, "openalex_x", search_openalex, query, page, per_source, extra_filter=xf, **kw))   # so the pool is not empty
        for fut in as_completed(futs):
            name, res, err, secs = fut.result()
            label = SOURCE_LABELS.get(name)
            if res is None:
                papers, count = [], 0
            elif name in ("openalex", "openalex_x"):
                papers, count = res
            else:
                papers, count = res, 0
            if name in ("openalex", "openalex_x") and (name == "openalex_x") == bool(xf):
                total += count
            raw.extend(papers)
            if label:
                _record(f, label, len(papers), err, secs)
                counts[label] = len(papers)
                failed = failed or bool(err)
    if not failed and raw:
        if len(_SRC_CACHE) > 200:
            for k in sorted(_SRC_CACHE, key=lambda x: _SRC_CACHE[x][0])[:60]:
                _SRC_CACHE.pop(k, None)
        _SRC_CACHE[key] = (time.time(), [dict(p) for p in raw], total, counts)
    return raw, total

def search_papers(query, page, f, per_source=RESULTS_PER_SOURCE, loose=False):
    """Search + merge duplicates + apply filters + sort. Returns (papers, openalex_total)."""
    raw, total = search_sources(query, page, f, per_source, loose)
    return hide_restricted_abstracts(apply_filters_and_sort(merge_dedupe(raw), f, query)), total
