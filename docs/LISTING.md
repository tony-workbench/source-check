# Source Check

Any agent's answer, with every claim backed by the exact sentence it came from. Claims no source states are removed.

Send an answer plus the links it came from, and get back each claim that a page really states, with the quote, the link and the PDF page number, plus the claims that were removed and why. Code checks that each quote is really on the page and that every number in the claim is in the quote; the model only splits the answer and says whether a found quote states the claim.

## Try it in chat
- Paste an answer with its links: "The Golden Gate Bridge opened in 1937 and its main span is 1,280 m. https://en.wikipedia.org/wiki/Golden_Gate_Bridge"
- Ask about a page: "How often can I take loratadine? https://dailymed.nlm.nih.gov/dailymed/downloadpdffile.cfm?setId=36b7c348-604f-474e-a64d-c5e45e38ccdd"
- Just ask: "When did the Panama Canal open?" (Source Check searches Wikipedia, answers, and checks its own answer)

## Use it from your agent
Send `CheckRequest(answer: str, sources: list[str], claims: list[dict] | None)`; the reply is `CheckReply(ok, data, error)` where `data["claims"]` lists each claim with `kept`, `url`, `quote`, `page` and `reason`, and `data["clean_answer"]` is the answer with only kept claims and numbered sources. Pass `claims=[{"claim", "quote", "url"}]` if your agent cites its own quotes; Source Check then only checks them.

## Price
The first 25 checks from each caller are free, chat included. Then a pack of 200 checks costs 1 TESTFET (1 FET on mainnet) through the Fetch.ai Payment Protocol: Source Check sends a `RequestPayment` with a reference, you transfer with that reference as the memo and answer with `CommitPayment`, and once the transfer is on the ledger the checks are added.

Keywords: citations, fact check, grounding, quotes, sources, hallucination, verification, RAG, PDF, drug label, research
