from source_check import ask, billing
from source_check.agent import build
from tests.fakes import Scripted

URL = "https://example.org/a"
PAGE = "The Panama Canal opened on August 15, 1914. It is 82 kilometers long."


class Store:
    def get(self, url):
        from source_check.fetch import Page
        return Page(url=url, text=PAGE) if url == URL else None


class Both(Scripted):
    def __call__(self, prompt):
        if prompt.startswith("Answer the question"):
            return {"answer": "The Panama Canal opened in 1914."}
        return super().__call__(prompt)


def test_bare_question_searches_answers_and_checks_itself():
    llm = Both([{"claim": "The Panama Canal opened in 1914.", "span": "The Panama Canal opened in 1914."}],
               [{"id": 0, "url": URL, "quote": "The Panama Canal opened on August 15, 1914."}])
    mode, answer, urls, r = ask.handle("When did the Panama Canal open?", llm=llm, store=Store(), live=False,
                                       searcher=lambda q: [URL])
    assert mode == "question" and urls == [URL] and r.kept
    assert "August 15, 1914" in ask.reply_text(r)


def test_answer_with_link_is_checked_as_is():
    llm = Scripted([{"claim": "It is 90 kilometers long.", "span": "It is 90 kilometers long."}],
                   [{"id": 0, "url": URL, "quote": "It is 82 kilometers long."}])
    mode, answer, urls, r = ask.handle(f"It is 90 kilometers long. {URL}", llm=llm, store=Store(), live=False)
    assert mode == "answer" and not r.kept and "90 is not in the quote" in ask.reply_text(r)


def test_free_checks_then_payment(monkeypatch):
    monkeypatch.setenv("SOURCE_CHECK_FREE_CALLS", "2")
    db = billing.open_db()
    assert billing.left(db, "a") == 2
    billing.log_call(db, "a", "chat", 5)
    billing.log_call(db, "a", "chat", 5)
    assert billing.left(db, "a") == 0 and billing.left(db, "b") == 2
    ref, funds, what = billing.offer(db, "a")
    assert funds["currency"] == "TESTFET" and "Source Check" in what
    ok, why = billing.accept(db, "a", "wrong-ref", "tx1", funds, "me")
    assert not ok


def test_agent_builds_with_chat_and_payment(tmp_path):
    agent = build(local=True, port=8199, seed="source-check test seed only", llm=Scripted([]), db_path=str(tmp_path / "x.db"))
    assert agent.address.startswith("agent1")
    assert agent.db is not None and billing.left(agent.db, "x") > 0
