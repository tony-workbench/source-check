"""Play one real run over Fetch.ai and save every message to data/run.json.

A Research Agent (any other agent) sends Source Check three things:
 1. a CheckRequest: another model's real answer plus the page it should come from;
 2. a chat message: the same kind of answer with its link pasted in, as a person would in ASI:One;
 3. a chat message with just a question: Source Check searches, reads the pages, answers and checks itself.
Source Check runs as its own process (python -m source_check serve --local) with the real model.

    SOURCE_CHECK_ADDRESS=<agent address> USER_SEED=$YOUR_SEED python examples/record_run.py
"""
import asyncio
import json
from pathlib import Path
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from uagents import Agent, Context, Protocol  # noqa: E402
from uagents_core.contrib.protocols.chat import (  # noqa: E402
    ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec)

from source_check.agent import CheckReply, CheckRequest  # noqa: E402

CHECKER = os.environ["SOURCE_CHECK_ADDRESS"]
OUT = os.environ.get("RUN_OUT", os.path.join(ROOT, "data", "run.json"))
DEMO = json.load(open(os.path.join(ROOT, "examples", "run_inputs.json")))

port = int(os.environ.get("USER_PORT", "8126"))
me = Agent(name="research-agent", seed=os.environ["USER_SEED"], port=port, endpoint=[f"http://127.0.0.1:{port}/submit"])
inbox: asyncio.Queue = asyncio.Queue()
chat = Protocol(spec=chat_protocol_spec)
api = Protocol(name="source-check-caller", version="1.0.0")


@chat.on_message(ChatMessage)
async def got(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    await inbox.put(("chat", sender, msg.text()))


@chat.on_message(ChatAcknowledgement)
async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    await inbox.put(("ack", sender, str(msg.acknowledged_msg_id)))


@api.on_message(CheckReply)
async def reply(ctx: Context, sender: str, msg: CheckReply):
    await inbox.put(("check", sender, msg.dict()))


me.include(chat)
me.include(api)


async def wait_for(kind):
    acks = 0
    while True:
        k, sender, body = await asyncio.wait_for(inbox.get(), timeout=900)
        if sender != CHECKER:
            continue
        if k == "ack":
            acks += 1
            continue
        if k == kind:
            return body, acks


@me.on_event("startup")
async def play(ctx: Context):
    await asyncio.sleep(3)
    run = {"checker": CHECKER, "caller": me.address, "steps": []}
    main = DEMO["check"]
    await ctx.send(CHECKER, CheckRequest(answer=main["answer"], sources=main["sources"]))
    body, _ = await wait_for("check")
    run["steps"].append({"id": "check", "kind": "CheckRequest", "from_model": main["model"], "question": main["question"],
                         "answer": main["answer"], "sources": main["sources"], "reply": body})
    ctx.logger.info(f"check: kept {body['data']['kept']} dropped {body['data']['dropped']}")
    for sid in ("chat_links", "chat_question"):
        text = DEMO[sid]["text"]
        ctx._session = uuid4()
        await ctx.send(CHECKER, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                            content=[TextContent(text=text)]))
        body, acks = await wait_for("chat")
        run["steps"].append({"id": sid, "kind": "ChatMessage", "says": text, "acknowledged": acks > 0, "reply": body})
        ctx.logger.info(f"{sid}: {body[:80]}")
    await asyncio.to_thread(Path(OUT).write_text, json.dumps(run, indent=1, ensure_ascii=False), encoding="utf-8")
    ctx.logger.info(f"saved {OUT}")
    os._exit(0)


if __name__ == "__main__":
    me.run()
