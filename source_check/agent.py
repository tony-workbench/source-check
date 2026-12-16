"""The Fetch.ai agent: a typed CheckRequest for agents, the Chat Protocol for people, paid per check.

    python -m source_check serve            # Agentverse mailbox
    python -m source_check serve --local    # local endpoint on SOURCE_CHECK_PORT
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Model, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, EndSessionContent, TextContent, chat_protocol_spec)
from uagents_core.contrib.protocols.payment import (
    CancelPayment, CommitPayment, CompletePayment, Funds, RejectPayment, RequestPayment, payment_protocol_spec)

from . import ask, billing
from .check import check
from .model import LLM

LISTING = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "LISTING.md")


class CheckRequest(Model):
    answer: str
    sources: list[str]
    claims: list[dict] | None = None     # optional [{"claim", "quote", "url"}] if the caller cites its own quotes


class CheckReply(Model):
    ok: bool
    data: dict | None = None
    error: str | None = None


def build(local: bool = False, port: int | None = None, seed: str | None = None, llm=None,
          db_path: str | None = None, name: str = "source-check") -> Agent:
    seed = seed or os.environ.get("SOURCE_CHECK_SEED")
    if not seed:
        raise RuntimeError("Set SOURCE_CHECK_SEED (kept in ~/.hermes/.env)")
    port = port or int(os.environ.get("SOURCE_CHECK_PORT", "8121"))
    kw = {"endpoint": [f"http://127.0.0.1:{port}/submit"]} if local else {"mailbox": True}
    agent = Agent(name=name, seed=seed, port=port, publish_agent_details=not local,
                  readme_path=LISTING if os.path.exists(LISTING) else None, **kw)
    db = billing.open_db(db_path or os.environ.get("SOURCE_CHECK_DB", "source_check.db"))
    llm = llm or LLM()

    async def ask_to_pay(ctx, sender):
        ref, funds, what = billing.offer(db, sender)
        await ctx.send(sender, RequestPayment(accepted_funds=[Funds(**funds)], recipient=str(agent.wallet.address()),
                                              deadline_seconds=600, reference=ref,
                                              description=f"{what}. Put {ref} in the transfer memo."))

    api = Protocol(name="source-check", version="1.0.0")

    @api.on_message(CheckRequest, replies=CheckReply)
    async def on_check(ctx: Context, sender: str, m: CheckRequest):
        if billing.left(db, sender) <= 0:
            await ctx.send(sender, CheckReply(ok=False, error="payment_required: free checks used up"))
            await ask_to_pay(ctx, sender)
            return
        t = time.monotonic()
        try:
            r = await asyncio.to_thread(check, m.answer, m.sources, llm=llm, claims=m.claims)
            reply = CheckReply(ok=True, data=r.to_dict())
        except Exception as e:  # never leave a caller waiting
            ctx.logger.exception("check failed")
            reply = CheckReply(ok=False, error=f"unavailable: {type(e).__name__}")
        billing.log_call(db, sender, "check", (time.monotonic() - t) * 1000)
        await ctx.send(sender, reply)

    agent.include(api, publish_manifest=True)

    chat = Protocol(spec=chat_protocol_spec)

    async def say(ctx, to, text):
        await ctx.send(to, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                       content=[TextContent(text=text), EndSessionContent()]))

    @chat.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc),
                                                   acknowledged_msg_id=msg.msg_id))
        text = msg.text().strip()
        if not text:
            return
        if billing.left(db, sender) <= 0:
            await say(ctx, sender, "Your free checks are used up. I sent a payment request for the next pack.")
            await ask_to_pay(ctx, sender)
            return
        t = time.monotonic()
        try:
            mode, answer, urls, result = await asyncio.to_thread(ask.handle, text, llm)
            reply = ask.reply_text(result) if result.claims else \
                "Send an answer with the links it came from, or ask a question and I will look it up."
        except Exception:
            ctx.logger.exception("chat failed")
            reply = "I could not finish that check. Please try again."
        billing.log_call(db, sender, "chat", (time.monotonic() - t) * 1000)
        await say(ctx, sender, reply)

    @chat.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    agent.include(chat, publish_manifest=True)

    pay = Protocol(spec=payment_protocol_spec, role="seller")

    @pay.on_message(CommitPayment)
    async def on_commit(ctx: Context, sender: str, m: CommitPayment):
        ok, why = await asyncio.to_thread(billing.accept, db, sender, m.reference or "", m.transaction_id,
                                          m.funds.dict(), str(agent.wallet.address()))
        ctx.logger.info(f"payment from {sender[:16]}: {why}")
        await ctx.send(sender, CompletePayment(transaction_id=m.transaction_id) if ok else
                       CancelPayment(transaction_id=m.transaction_id, reason=why))

    @pay.on_message(RejectPayment)
    async def on_reject(ctx: Context, sender: str, m: RejectPayment):
        ctx.logger.info(f"payment declined by {sender[:16]}: {m.reason}")

    agent.include(pay, publish_manifest=True)
    agent.db = db
    return agent
