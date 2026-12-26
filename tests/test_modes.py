"""FULLTEXT_MODE: open by default (open-access copies, no web pages, no posing
as a browser), api adds subscribed content through publisher APIs."""
import pytest

import fulltext_article_downloader.tools as tools
from fulltext_article_downloader import cli, downloader, supplements
from tests.test_downloaders import DummyResponse

PDF = b"%PDF-1.4 fake"
XML = b"<article><body><p>text</p></body></article>"


@pytest.fixture(autouse=True)
def open_mode(monkeypatch):
    monkeypatch.delenv("FULLTEXT_MODE", raising=False)


def test_requests_name_the_tool_and_skip_the_tls_fallback(monkeypatch, tmp_path):
    seen = []

    def dummy_get(url, headers=None, **kw):
        seen.append(headers["User-Agent"])
        return DummyResponse(status_code=403)

    impersonated = []
    monkeypatch.setattr(tools.requests, "get", dummy_get)
    monkeypatch.setattr(tools, "_cffi_requests", type("C", (), {"get": lambda *a, **k: impersonated.append(a)}))
    with pytest.raises(Exception):
        tools._download_file("https://example.org/a.pdf", str(tmp_path / "a.pdf"), expect_pdf=True)
    assert seen and seen[0] == tools.TOOL_USER_AGENT
    assert tools.BROWSER_USER_AGENT not in seen and not impersonated


def routes_tried(monkeypatch, tmp_path, publisher, tools=None):
    """The routes fetch() runs for a DOI of `publisher`, and its result."""
    tried = []
    for name in downloader.TOOL_FUNCTIONS:
        monkeypatch.setitem(downloader.TOOL_FUNCTIONS, name,
                            lambda value, path, name=name: tried.append(name) or (_ for _ in ()).throw(Exception("no")))
    monkeypatch.setattr(downloader, "get_publisher_from_doi", lambda doi: publisher)
    monkeypatch.setattr(downloader, "get_title_from_doi", lambda doi: None)
    return tried, downloader.fetch("10.1000/x", str(tmp_path), tools=tools)


def test_open_mode_leaves_out_subscribed_and_scraping_routes(monkeypatch, tmp_path):
    tried, _ = routes_tried(monkeypatch, tmp_path, "Elsevier BV")
    assert tried and not set(tried) & set(downloader.TOOL_MODES)
    # a route named explicitly is refused, not run
    tried, result = routes_tried(monkeypatch, tmp_path, "Elsevier BV", tools=["elsevier", "aps"])
    assert not tried and [a["error"] for a in result["attempts"]] == [
        "needs FULLTEXT_MODE=api", "needs FULLTEXT_MODE=scrape"]


def test_api_mode_adds_publisher_apis_only(monkeypatch, tmp_path):
    monkeypatch.setenv("FULLTEXT_MODE", "api")
    tried, _ = routes_tried(monkeypatch, tmp_path, "Elsevier BV")
    assert "elsevier" in tried
    tried, _ = routes_tried(monkeypatch, tmp_path, "American Physical Society (APS)")
    assert not {"aps", "crossref_tdm"} & set(tried)


def test_unknown_mode_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("FULLTEXT_MODE", "all")
    result = downloader.fetch("10.1016/x", str(tmp_path), tools=["elsevier"])
    assert not result["success"] and "FULLTEXT_MODE" in result["error"]
    monkeypatch.setenv("FULLTEXT_MODE", " API ")
    assert tools.allows("api") and not tools.allows("scrape")


def test_unpaywall_takes_repository_and_pmc_copies_only(monkeypatch, tmp_path):
    record = {"best_oa_location": {"host_type": "publisher", "version": "publishedVersion",
                                   "url_for_pdf": "https://publisher.example/a.pdf", "license": "cc-by"},
              "oa_locations": [{"host_type": "repository", "version": "publishedVersion", "license": "cc-by",
                                "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"}]}
    seen = []

    def dummy_get(url, **kw):
        seen.append(url)
        if "api.unpaywall.org" in url:
            return DummyResponse(status_code=200, json_data=record)
        if url.endswith("/PMC123/fullTextXML"):
            return DummyResponse(status_code=200, content=XML)
        return DummyResponse(status_code=404)

    monkeypatch.setenv("UNPAYWALL_EMAIL", "me@example.org")
    monkeypatch.setattr(tools.requests, "get", dummy_get)
    r = tools.download_via_unpaywall("10.1000/x", str(tmp_path / "x.pdf"))
    assert r.endswith("x.xml") and r.license == "cc-by"
    assert not any("publisher.example" in u or "pdf=render" in u for u in seen)


def test_europepmc_uses_its_api_and_keeps_the_license(monkeypatch, tmp_path):
    record = {"doi": "10.1000/y", "pmcid": "PMC7", "inEPMC": "Y", "isOpenAccess": "Y", "license": "cc by",
              "fullTextUrlList": {"fullTextUrl": [{"documentStyle": "pdf", "availability": "Free",
                                                   "url": "https://publisher.example/y.pdf"}]}}
    seen = []

    def dummy_get(url, **kw):
        seen.append(url)
        if "rest/search" in url:
            return DummyResponse(status_code=200, json_data={"resultList": {"result": [record]}})
        if url.endswith("/PMC7/fullTextXML"):
            return DummyResponse(status_code=200, content=XML)
        return DummyResponse(status_code=404)

    monkeypatch.setattr(tools.requests, "get", dummy_get)
    r = tools.download_via_europepmc("10.1000/y", str(tmp_path / "y.pdf"))
    assert r.endswith("y.xml") and r.license == "cc by"
    assert not any("publisher.example" in u or "pdf=render" in u for u in seen)


def test_semantic_scholar_takes_arxiv_copies_only(monkeypatch, tmp_path):
    record = {"openAccessPdf": {"url": "https://publisher.example/z.pdf", "status": "BRONZE"},
              "externalIds": {"ArXiv": "2101.00001"}}
    seen = []

    def dummy_get(url, **kw):
        seen.append(url)
        if "semanticscholar" in url:
            return DummyResponse(status_code=200, json_data=record)
        if "arxiv.org/pdf/2101.00001" in url:
            return DummyResponse(status_code=200, content=PDF)
        return DummyResponse(status_code=404)

    monkeypatch.setattr(tools, "_semantic_last_call", [0.0])
    monkeypatch.setattr(tools.requests, "get", dummy_get)
    r = tools.download_via_semantic("10.1000/z", str(tmp_path / "z.pdf"))
    assert r.source == "semantic" and not any("publisher.example" in u for u in seen)


def test_supplements_skip_landing_pages_and_subscribed_apis(monkeypatch):
    monkeypatch.setenv("ELSEVIER_API_KEY", "k")
    monkeypatch.setattr(supplements.requests, "get", lambda *a, **k: pytest.fail("fetched"))
    assert supplements.find_supplement_links("doi", "10.1021/acs.chemmater.0c00001") == []
    assert supplements.find_supplement_links("doi", "10.1016/j.actamat.2020.01.001") == []


def test_cli_sets_the_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "fetch", lambda *a, **k: {"success": True})
    with pytest.raises(SystemExit):
        cli.main(["10.1000/x", "-o", str(tmp_path), "--mode", "api"])
    assert tools.allows("api") and not tools.allows("scrape")


def test_pmc_gets_the_xml_without_the_render(monkeypatch, tmp_path):
    seen = []

    def dummy_get(url, **kw):
        seen.append(url)
        if "efetch.fcgi" in url:
            return DummyResponse(status_code=200, content=XML)
        return DummyResponse(status_code=404)

    monkeypatch.setattr(tools.requests, "get", dummy_get)
    r = tools.download_via_pmc("PMC9", str(tmp_path / "p.pdf"))
    assert r.endswith("p.xml") and r.note == "full-text XML from NCBI"
    assert not any("pdf=render" in u for u in seen)
