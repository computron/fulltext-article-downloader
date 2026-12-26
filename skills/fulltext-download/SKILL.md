---
name: fulltext-download
description: Download the open-access full text of a research article (PDF, or XML when that is the open copy) from a DOI, arXiv id, PubMed Central id or OpenReview id, using the fulltext-article-downloader package. Use when a task needs the actual paper rather than an abstract, for example to read the methods, check a number, quote a passage, or extract data. Needs the package installed.
---

# Downloading a paper's full text

This skill wraps the `fulltext-download` command from the `fulltext_article_downloader` package. Given an identifier, the package tries sources in a fixed order and stops at the first one that returns a real file: open-access copies found by Unpaywall and Europe PMC, PubMed Central, the preprint servers' own APIs (arXiv, ChemRxiv, bioRxiv/medRxiv), MDPI and PLOS, OSTI for DOE-funded work, and arXiv copies found by Semantic Scholar. Every PDF is checked against the paper's title and rejected if it is a different document or a supporting-information file.

It fetches open-access copies only. Leave the mode to the user (`--mode`, `FULLTEXT_MODE`): `api` brings in subscribed content, which licenses rarely let go to an AI model like you, and `scrape` reads publisher web pages, which many publishers' terms restrict. When a paper has no open copy, ask the user for the PDF.

Accepted identifiers: a DOI in any form (`10.1021/jacs.3c13302`, `https://doi.org/...`, `doi:...`), an arXiv id or URL (`2310.19377`, `arXiv:2310.19377`, `cond-mat/9712061`), a PubMed Central id (`PMC6561843`), or an OpenReview id. If you only have a title, find the DOI first (Crossref, Semantic Scholar, or a web search), then come back here.

## Before the first download

Check that the command exists:

```bash
fulltext-download --help
```

If it is missing, install the package:

```bash
pip install fulltext-article-downloader
```

Then check which credentials are configured. They come from environment variables or from `~/.fulltext_keys`, which `fulltext-config` writes interactively:

| Variable | What it unlocks |
|---|---|
| `UNPAYWALL_EMAIL` | Open-access lookups and Crossref's faster request pool. Any real email; set this at minimum. |
| `SPRINGER_API_KEY` | Springer Nature open-access XML |
| `SEMANTIC_SCHOLAR_API_KEY` | Optional; raises the Semantic Scholar rate limit and enables the title search that finds arXiv copies of closed papers |

Do not ask the user to paste keys into the chat. If a key is missing, say which source it would unlock and let them run `fulltext-config` themselves. Expect open-access papers, preprints and DOE-funded manuscripts to work, and paywalled papers with no open copy to fail.

## Downloading

One or several identifiers, any mix of forms:

```bash
fulltext-download 10.1021/jacs.3c13302 arXiv:1710.10324 PMC6561843 -o ./papers
```

The command prints one JSON object per identifier and exits 0 only if all of them succeeded:

```json
{"identifier": "10.1021/jacs.3c13302", "success": true,
 "path": "papers/10.1021_jacs.3c13302.pdf", "source": "osti",
 "note": "OSTI accepted manuscript, not the publisher's version of record",
 "license": null, "error": null, "attempts": [], "supplements": []}
```

- `path` is the file. Files are named after the identifier with `/` replaced by `_`.
- `source` is the route that worked.
- `note`, when present, means the file is not the publisher's version of record (a preprint or accepted manuscript). Say so whenever you cite or quote from it.
- `license`, when present, is the copy's license (eg `cc-by`). Follow its terms, such as attribution, when you quote or reuse the text.
- A `.xml` path means full text as XML (PubMed Central's JATS, or Springer's). The text is complete and quotable, but figures and rendered equations are not there. Tell the user when you are working from it.

Several identifiers download concurrently (`--workers`, default 4). Keep it at 6 or below and never run two batches at once: the sources rate-limit, and some block hosts that ask too fast.

`--tools unpaywall,osti` restricts or reorders the routes for one call. `--no-check` disables the title verification; only use it when the user asks. `--supplements` also fetches the supplementary files (supporting information, data tables, videos) next to the article as `<name>_si1.<ext>`, ... and lists them in `supplements`; use it when the user needs the SI or the methods and data it holds.

## When it fails

`success` is false and `error` lists every route tried with its reason. A failure almost always means one of two things:

1. The paper is paywalled and has no open-access copy.
2. A host blocked the request. Some publisher and repository sites reject automated clients or cloud IP ranges.

What to do next, in order:

- If the task needs verbatim text from the published version, stop and ask the user for the PDF. Do not substitute a summary from a web page for the paper.
- Otherwise, a preprint found by title on arXiv or a repository can serve for understanding the work; download it by its own identifier and say clearly that it is a preprint.
- Do not use Sci-Hub, LibGen, or any site that redistributes papers without the publisher's permission, and do not try to get around access controls.

## From Python

The same function is available in code, which is what the MCP server also calls:

```python
from fulltext_article_downloader import fetch, fetch_many

r = fetch("10.1103/PhysRevB.54.11169", "papers")          # one result dict, as above
rs = fetch_many(["10.1021/jacs.3c13302", "2310.19377"], "papers", workers=4)
```
