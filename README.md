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
- **Student tools:** citation helpers and other study tools in the same site. *(Check this list against what is live: for example Cite My File, Poster Maker.)*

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

Never commit real keys. Set them only in Render's **Environment** page (or in your own shell for local testing).

| Name | What it is |
|---|---|
| Supabase URL and key | Your Supabase project's URL and public key (see the names used in the code). Never use a `service_role` / secret key in front-end code. |
| `SEARCH_API_URL`, `SEARCH_API_KEY` | Optional: address and key of the separate private search service. When missing, search runs inside the main app. |
| `SMART_ON` | Optional: turns on meaning-based search and re-ranking. |

*(Fill in the exact Supabase variable names from your code before publishing.)*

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
- Code license: *add the license you choose here, or leave all rights reserved.*

## Author

*Your name, school, and school year.*
