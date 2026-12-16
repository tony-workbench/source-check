from source_check import check, verify_quotes
from source_check.ask import is_question, split_message
from source_check.fetch import html_to_text, key
from tests.fakes import Scripted

URL = "https://example.org/a"
PAGE = "The Golden Gate Bridge opened to the public on May 27, 1937. Its main span is 4,200 feet (1,280 m)."


def test_kept_claim_has_url_quote_and_clean_answer():
    llm = Scripted([{"claim": "The bridge opened in 1937.", "span": "It opened in 1937."},
                    {"claim": "It is painted gold.", "span": "It is painted gold."}],
                   [{"id": 0, "url": URL, "quote": "opened to the public on May 27, 1937"}, {"id": 1, "url": None, "quote": None}])
    r = check("It opened in 1937. It is painted gold.", [{"url": URL, "text": PAGE}], llm=llm)
    assert [c.kept for c in r.claims] == [True, False]
    assert r.kept[0].url == URL and r.kept[0].quote == "opened to the public on May 27, 1937"
    assert "painted gold" not in r.clean_answer() and "[1]" in r.clean_answer()
    assert llm.asked_judge == [0]            # the model is never asked about a claim with no quote


def test_quote_on_another_given_source_is_kept_with_the_right_url():
    other = "https://example.org/b"
    llm = Scripted([{"claim": "The bridge opened in 1937.", "span": "It opened in 1937."}], [{"id": 0, "url": other, "quote": "opened to the public on May 27, 1937"}])
    r = check("It opened in 1937.", [{"url": other, "text": "Nothing here."}, {"url": URL, "text": PAGE}], llm=llm)
    assert r.kept[0].url == URL and r.kept[0].url_fixed


def test_judge_partly_drops():
    llm = Scripted([{"claim": "The bridge opened in 1937.", "span": "It opened in 1937."}], [{"id": 0, "url": URL, "quote": "opened to the public on May 27, 1937"}], "partly")
    assert not check("It opened in 1937.", [{"url": URL, "text": PAGE}], llm=llm).kept


def test_caller_brought_claims_skip_the_model_quote_step():
    llm = Scripted([], [])
    r = check("x", [{"url": URL, "text": PAGE}], llm=llm,
              claims=[{"claim": "The main span is 1,280 m.", "quote": "Its main span is 4,200 feet (1,280 m).", "url": URL}])
    assert r.kept and r.kept[0].quote.startswith("Its main span")


def test_verify_quotes_is_code_only():
    rows = verify_quotes([{"claim": "span 1,380 m", "quote": "Its main span is 4,200 feet (1,280 m).", "url": URL},
                          {"claim": "x", "quote": "not on the page at all", "url": URL}], [{"url": URL, "text": PAGE}])
    assert rows[0]["found"] and rows[0]["numbers_missing"] == ["1,380"]
    assert not rows[1]["found"]


def test_message_shapes():
    rest, urls = split_message("Is the bridge orange? https://en.wikipedia.org/wiki/Golden_Gate_Bridge")
    assert urls == ["https://en.wikipedia.org/wiki/Golden_Gate_Bridge"] and is_question(rest)
    rest, urls = split_message("The bridge opened in 1937. It is orange. (https://example.org/a)")
    assert urls == ["https://example.org/a"] and not is_question(rest)


def test_html_text_skips_hidden_parts_and_keeps_main():
    html = "<html><head><title>T</title></head><body><nav>menu</nav><main>" + "<p>Real words here.</p>" * 120 + \
           "<p style='display: none'>secret</p></main><footer>foot</footer></body></html>"
    text, title = html_to_text(html)
    assert "secret" not in text and "menu" not in text and title == "T"


def test_url_key():
    assert key("https://EN.wikipedia.org/wiki/X/#top") == key("https://en.wikipedia.org/wiki/X")


def test_a_number_in_the_heading_right_before_the_quote_is_shown_with_it():
    page = "1g tablets. Take one at a time and do not take more than 4 tablets in 24 hours. " + "Filler words here. " * 30 + "2g is never sold."
    llm = Scripted([{"claim": "With 1g tablets, take no more than 4 in 24 hours.", "span": "With 1g tablets, take no more than 4 in 24 hours."}],
                   [{"id": 0, "url": URL, "quote": "do not take more than 4 tablets in 24 hours"}])
    r = check("With 1g tablets, take no more than 4 in 24 hours.", [{"url": URL, "text": page}], llm=llm)
    assert r.kept and r.kept[0].quote.startswith("1g tablets")
    llm = Scripted([{"claim": "With 2g tablets, take no more than 4 in 24 hours.", "span": "With 2g tablets, take no more than 4 in 24 hours."}],
                   [{"id": 0, "url": URL, "quote": "do not take more than 4 tablets in 24 hours"}])
    assert not check("With 2g tablets, take no more than 4 in 24 hours.", [{"url": URL, "text": page}], llm=llm).kept     # 2g is on the page, but too far away


def test_a_claim_that_is_not_in_the_answer_is_not_listed():
    llm = Scripted([{"claim": "The main span is 1,280 m.", "span": "Its main span is 1,280 m."},
                    {"claim": "The bridge is in a fog belt.", "span": "words the answer never said"}],
                   [{"id": 0, "url": URL, "quote": "Its main span is 4,200 feet (1,280 m)."}])
    r = check("Its main span is 1,280 m.", [{"url": URL, "text": PAGE}], llm=llm)
    assert [c.claim for c in r.claims] == ["The main span is 1,280 m."]


def test_clean_answer_never_keeps_a_sentence_that_lost_a_claim():
    from source_check.check import Claim, Result
    r = Result(answer="Risks include ulcers, bleeding and stroke. It is cheap.", claims=[
        Claim(claim="Risks include ulcers.", span="Risks include ulcers, bleeding and stroke.", kept=True, url=URL),
        Claim(claim="Risks include stroke.", span="", kept=False),
        Claim(claim="It is cheap.", span="It is cheap.", kept=True, url=URL)])
    assert r.clean_answer().startswith("Risks include ulcers. [1] It is cheap. [1]")


def test_a_number_only_in_the_page_header_counts_and_is_shown():
    page = "Form W-4 2026 Employee's Withholding Certificate. " + "Other words. " * 60 + \
        "You will need to submit a new Form W-4 by February 16, 2027."
    claim = "For 2026, a new W-4 is due by February 16, 2027."
    llm = Scripted([{"claim": claim, "span": claim}], [{"id": 0, "url": URL, "quote": "You will need to submit a new Form W-4 by February 16, 2027."}])
    r = check(claim, [{"url": URL, "text": page}], llm=llm)
    assert r.kept and r.kept[0].header.startswith("Form W-4 2026") and "2026" in r.kept[0].header_shown and len(r.kept[0].header_shown.split()) <= 8
    claim = "For 2025, a new W-4 is due by February 16, 2027."
    llm = Scripted([{"claim": claim, "span": claim}], [{"id": 0, "url": URL, "quote": "You will need to submit a new Form W-4 by February 16, 2027."}])
    assert not check(claim, [{"url": URL, "text": page}], llm=llm).kept


def test_fetch_refuses_names_that_resolve_to_private_addresses(monkeypatch):
    import socket
    from source_check import fetch
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("100.64.0.1", 0))])
    assert fetch._public_ip("example.org") is None
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.215.14", 0)), (2, 1, 6, "", ("10.0.0.1", 0))])
    assert fetch._public_ip("example.org") is None
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.215.14", 0))])
    assert fetch._public_ip("example.org") == "93.184.215.14"


def test_too_many_sources_are_reported_not_read():
    from source_check.check import MAX_SOURCES, read_sources
    pages, bad = read_sources([{"url": f"https://e.org/{i}", "text": PAGE} for i in range(MAX_SOURCES + 2)])
    assert len(pages) == MAX_SOURCES and len(bad) == 2


def test_header_and_a_nearby_line_number_together():
    page = "Form W-4 2026 Employee's Withholding Certificate. " + "Words here. " * 40 + \
        "Skip line 9 8b $ 9 Enter: $768,700 if married filing jointly. $640,600 if you're single or head of household."
    claim = "On line 9 of the 2026 W-4, single filers enter $640,600."
    llm = Scripted([{"claim": claim, "span": claim}], [{"id": 0, "url": URL, "quote": "$640,600 if you're single or head of household"}])
    r = check(claim, [{"url": URL, "text": page}], llm=llm)
    assert r.kept and "9" in r.kept[0].quote and "2026" in r.kept[0].header_shown
