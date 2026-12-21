# Sturch

**A free academic paper search for students.**
Search real research papers from open scholarly sources, see why each result matched, and cite what you find.

> A school project (SIP). Sturch only searches and ranks real, published papers. It does not write papers or answers for you.

**Live site:** https://YOUR-STURCH-URL.onrender.com  *(replace with your Render link)*

## What it does

- **Searches real papers** from three open sources: [OpenAlex](https://openalex.org), [arXiv](https://arxiv.org) and [Crossref](https://www.crossref.org).
- **Understands questions, not only keywords.** Question-style searches use meaning-based search, and results can be re-ranked by how closely they match what you asked.
- **Merges duplicates.** The same paper found in several places is shown once, preferring the published journal version over a preprint, with the other places listed.
- **Match labels with reasons.** Each result is labeled **Strong**, **Partial** or **Weak**, with a short reason showing which of your words matched and which did not.
- **Better filters:** published journal articles only (no preprints), review articles, and a **country** filter (author institution or the country named in the paper).
- **Clear sorting:** the page explains how results are ordered and why the first result is first.
- **Faster, friendlier:** results are cached briefly, slow sources do not block the page, and errors say what went wrong in plain words (for example, which source did not answer).
- **Student tools:** Ask a Question, Quote Finder, Topic Ideas, Cite My File, and Poster & Slides, all in the same site. Two more tool slots are marked "Coming soon".

### What the AI does and does not do

Sturch follows one rule: **no AI writing.** Where AI-style methods are used, they only help rank or judge papers that already exist. Every result is a real paper with a real link.

## How it is built

| Part | Technology |
|---|---|
| Server | Python, Flask, Gunicorn |
| Search | OpenAlex, arXiv and Crossref, merged and ranked by our own rules |
| Database | Supabase |
| Hosting | Render |

Search runs through a small set of modules: the route that receives a search, the engine that queries the sources and merges results, helpers for match labels and ranking, and an optional separate search service.

## Run it yourself

```bash
git clone https://github.com/mark09552042072/sip-research.git
cd sip-research
pip install -r requirements.txt
# set the environment variables listed below, then start the app
```

Start command on Render: *(copy it from your Render service's Settings → Start Command)*

### Environment variables

Never commit real keys. Set them only in Render's **Environment** page, or in a local `.env` file (already listed in `.gitignore`).

| Name | What it is |
|---|---|
| `FLASK_SECRET_KEY` | Long random value that signs login sessions. Required in production. |
| `SITE_URL`, `APP_URL` | The public address of the site (used in links and emails). |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | Your Supabase project's address and server-side key. Used only on the server, never in browser code. |
| `RESEND_API_KEY`, `GMAIL_USER` | Email sending (password reset and similar). |
| `OPENALEX_API_KEY`, `CROSSREF_EMAIL` | Optional: identify the app politely to OpenAlex and Crossref for better rate limits. |
| `SEARCH_API_URL`, `SEARCH_API_KEY` | Optional: address and key of the separate private search service. When missing, search runs inside the main app. |
| `SMART_SEARCH`, `SMART_DAILY_LIMIT` | Optional: turn meaning-based re-ranking on or off, and cap its daily use. |
| `TOOLS_SMART`, `TOOLS_SMART_DAILY_LIMIT` | Optional: the same switch and cap for the smart study tools. |
| `AI_BASE_URL`, `AI_API_KEY`, `AI_EMBED_MODEL` | Optional: the embedding service used only to **re-rank real papers**. The AI never writes content. Also `AI_DAILY_LIMIT`, `AI_POOL`, `AI_USE_ABSTRACTS`, `AI_AUTH_HEADER`, `AI_QUERY_PARAMS` for tuning. |

## What each file does

Descriptions come from file and function names; correct any that are off.

### Core
| File | Purpose |
|---|---|
| `app.py` | Starts the Flask app, sets the session key and registers all routes. |
| `core.py` | Shared settings, environment variables and the Supabase connection. |
| `engine.py` | Queries OpenAlex, arXiv and Crossref and merges the results. |
| `api.py` | JSON endpoints used by the pages. |
| `search_api.py` | Client for the optional separate search service. |
| `searchplus.py`, `searchhelp.py` | Query cleanup, word lists and ranking helpers. |
| `smartrank.py` | Optional AI re-ranking of real results by meaning. |
| `toolsmart.py` | Optional smart helpers for the study tools. |
| `database.sql` | Table and policy setup for Supabase. |
| `requirements.txt`, `.python-version` | Python packages and version for Render. |

### Routes (`routes/`)
| File | Purpose |
|---|---|
| `__init__.py` | Registers the route modules. |
| `search.py` | Receives a search and returns labeled results. |
| `auth.py` | Sign up, log in, password reset. |
| `library.py` | Saved papers and collections. |
| `pages.py` | Static pages (home, guide, policy, donate, news). |
| `tools.py`, `tools_common.py` | Study-tools hub and shared helpers. |
| `answer_tool.py` | **Ask a Question**: answers quoted from real papers. |
| `cite_file_tool.py` | **Cite My File**: upload a PDF or Word file, get its citations. |
| `poster_tool.py` | **Poster & Slides** maker. |
| `topic_tool.py` | **Topic Ideas**: narrows down a research topic. |
| `tracer_tool.py` | **Quote Finder**: finds where a claim really came from. |

### Study-tool helpers (root)
| File | Purpose |
|---|---|
| `citeauthors.py`, `citefile.py`, `refstyle.py` | Citation and reference formatting. |
| `docsum.py` | Document summary helper. |
| `papercount.py` | Counts papers for the site statistics. |
| `topicfinder.py` | Logic behind Topic Ideas. |
| `tools.py` | Study-tool helpers. |
| `addnews.py`, `news.json` | News items shown on the News page. |

### Pages (`templates/`)
`landing.html`, `home.html`, `index.html` (search), `login.html`, `signup.html`, `forgot.html`, `saved.html`, `collections.html`, `history.html`, `citations.html`, `cite_file.html`, `answer.html`, `poster_maker.html` (Poster & Slides), `source_tracer.html` (Quote Finder), `topic_finder.html` (Topic Ideas), `guide.html`, `policy.html`, `news.html`, `donate.html`, `shop.html`, `404.html`, `500.html`.

### Static files (`static/`)
Logos and favicons, banners (`banner.*`, `landing-banner-*.webp`), `og-image.png` for link previews, `mobile.css`, `guest.js` (guest mode), and `evidence/` (screenshots of the sources).

## Declaration of AI use

**In the product.** Sturch does not use AI to write anything. Papers, titles, abstracts, links and citations come only from OpenAlex, arXiv and Crossref. Where AI-style methods are used (embeddings for meaning-based re-ranking, set up in the optional `AI_*` and `SMART_*` settings), they only reorder or judge papers that already exist. The study tools quote or format real sources and do not invent text.

**In building it.** AI assistants (including Claude by Anthropic) were used as coding and writing helpers during development: for example, drafting and fixing code, checking errors, and drafting this README and other documentation. The author decided what to build, ran and tested the site, reviewed the changes, and is responsible for the project. AI output was not treated as a source of facts. *(Edit this paragraph so it matches what you actually used AI for, and name any other tools.)*

**For users.** Do not cite Sturch or any AI tool as your source. Open the paper itself and cite the original. If your school has rules about AI, follow them.

## Privacy and responsible use

- Search terms may be logged to improve the site. Do not put personal information into a search.
- Always open the paper itself and cite the original source, not Sturch.
- Abstracts are shown only where the source allows it.
- This is a general note and not legal advice.

## Known limits

- Results depend on what OpenAlex, arXiv and Crossref return, and some papers have no abstract or no country information.
- "Peer reviewed" cannot be verified from these sources, so the filter says **published journal articles only (no preprints)**.
- On arXiv and Crossref, review articles are detected from the title only.
- Free hosting sleeps after a period of no use, so the first visit can be slow.

## Credits

- Data from OpenAlex, arXiv and Crossref. Thank you to these open services. arXiv, OpenAlex and Crossref are not affiliated with this project.
- AI assistance in development is described in *Declaration of AI use* above.
- Code license: *add the license you choose here, or leave all rights reserved.*

## Author

*Your name, school, and school year.*
