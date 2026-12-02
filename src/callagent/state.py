"""In-memory state for calls, decisions and the live event stream."""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from .config import CALLS_DIR


def _id(n: int = 4) -> str:
    return secrets.token_hex(n)


@dataclass
class Decision:
    id: str
    call_id: str
    question: str
    options: list[str]
    context: str
    recommendation: str
    status: str = "pending"  # pending | answered | expired
    answer: str = ""
    answered_via: str = ""
    created: float = field(default_factory=time.time)
    qa_id: str = ""
    future: asyncio.Future | None = None

    def public(self) -> dict:
        return {
            "id": self.id,
            "call_id": self.call_id,
            "question": self.question,
            "options": self.options,
            "context": self.context,
            "recommendation": self.recommendation,
            "status": self.status,
            "answer": self.answer,
            "answered_via": self.answered_via,
            "created": self.created,
        }


@dataclass
class Call:
    id: str
    token: str
    to: str
    who: str
    goal: str
    facts: list[str]
    ask_first: list[str]
    greeting: str
    voice: str = ""
    simulate: bool = False
    status: str = "created"  # created | dialing | ringing | in-progress | ended | failed
    agent_state: str = "idle"  # idle | listening | thinking | speaking | waiting_owner
    sid: str = ""
    created: float = field(default_factory=time.time)
    started: float = 0.0
    ended: float = 0.0
    summary: str = ""
    outcome: str = ""
    error: str = ""
    handoff: str = ""  # "", "dial" (ring the owner's phone) or "client" (owner joins from the Mac)
    owner_on: bool = False  # the owner is on the line in place of the agent
    owner_joined: bool = False  # the owner's Mac actually picked up
    them_loud_at: float = 0.0  # when the other side last made a sound (monotonic clock)
    answered_by: str = ""  # Twilio's guess: human, machine_end_beep, ...
    handback: bool = False  # the owner asked to return the call to the agent
    awaiting_resume: bool = False
    resume_note: str = ""
    listeners: set = field(default_factory=set)  # queues of raw audio frames for "listen in"
    events: list[dict] = field(default_factory=list)
    agent: Any = None

    def public(self, with_events: bool = False) -> dict:
        data = {
            "id": self.id,
            "to": self.to,
            "who": self.who,
            "goal": self.goal,
            "facts": self.facts,
            "ask_first": self.ask_first,
            "greeting": self.greeting,
            "voice": self.voice,
            "simulate": self.simulate,
            "status": self.status,
            "agent_state": self.agent_state,
            "owner_on": self.owner_on,
            "created": self.created,
            "started": self.started,
            "ended": self.ended,
            "summary": self.summary,
            "outcome": self.outcome,
            "error": self.error,
        }
        if with_events:
            data["events"] = self.events
        return data


class Hub:
    """Holds every call and fans events out to the interface, the CLI and Iterated."""

    def __init__(self) -> None:
        self.calls: dict[str, Call] = {}
        self.by_token: dict[str, Call] = {}
        self.decisions: dict[str, Decision] = {}
        self.subscribers: set[asyncio.Queue] = set()
        self.decision_listeners: list = []  # async callables(decision, kind)

    # ---- calls
    def new_call(self, **kwargs) -> Call:
        call = Call(id=_id(), token=secrets.token_urlsafe(24), **kwargs)
        self.calls[call.id] = call
        self.by_token[call.token] = call
        self.emit(call, "call", call=call.public())
        return call

    def set_status(self, call: Call, status: str, **extra) -> None:
        if call.status in ("ended", "failed") and status not in ("ended", "failed"):
            return
        call.status = status
        if status == "in-progress" and not call.started:
            call.started = time.time()
        if status in ("ended", "failed") and not call.ended:
            call.ended = time.time()
            call.agent_state = "idle"
        for key, value in extra.items():
            setattr(call, key, value)
        self.emit(call, "call", call=call.public())
        if status in ("ended", "failed"):
            self.save(call)

    def set_agent_state(self, call: Call, state: str) -> None:
        if call.agent_state != state:
            call.agent_state = state
            self.emit(call, "state", state=state)

    # ---- events
    def emit(self, call: Call, kind: str, /, **data) -> dict:
        event = {"seq": len(call.events), "t": time.time(), "call_id": call.id, "type": kind, **data}
        # Token and loudness events are too chatty to keep; the finished line is stored instead.
        if kind not in ("agent_token", "level"):
            call.events.append(event)
        for queue in list(self.subscribers):
            if kind == "level" and queue.qsize() > 200:
                continue  # a screen that has fallen behind does not need every loudness reading
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # Too far behind to catch up. Make it reconnect, so it reloads the true state
                # instead of showing a call as live forever.
                self.subscribers.discard(queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait({"type": "resync"})
        return event

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=5000)
        self.subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self.subscribers.discard(queue)

    def snapshot(self) -> dict:
        calls = sorted(self.calls.values(), key=lambda c: c.created)
        return {
            "type": "snapshot",
            "calls": [c.public(with_events=True) for c in calls],
            "decisions": [d.public() for d in self.decisions.values()],
        }

    # ---- decisions
    async def ask(self, call: Call, question: str, options: list[str], context: str, recommendation: str) -> Decision:
        decision = Decision(
            id=_id(3),
            call_id=call.id,
            question=question,
            options=options,
            context=context,
            recommendation=recommendation,
            future=asyncio.get_running_loop().create_future(),
        )
        self.decisions[decision.id] = decision
        self.emit(call, "decision", decision=decision.public())
        for listener in self.decision_listeners:
            asyncio.create_task(listener(decision, "created"))
        return decision

    def resolve(self, decision_id: str, answer: str, via: str) -> Decision | None:
        decision = self.decisions.get(decision_id)
        if not decision or decision.status != "pending":
            return decision
        decision.status = "answered"
        decision.answer = answer
        decision.answered_via = via
        if decision.future and not decision.future.done():
            decision.future.set_result(answer)
        call = self.calls.get(decision.call_id)
        if call:
            self.emit(call, "decision", decision=decision.public())
        for listener in self.decision_listeners:
            asyncio.create_task(listener(decision, "resolved"))
        return decision

    def expire(self, decision: Decision) -> None:
        if decision.status != "pending":
            return
        decision.status = "expired"
        call = self.calls.get(decision.call_id)
        if call:
            self.emit(call, "decision", decision=decision.public())
        for listener in self.decision_listeners:
            asyncio.create_task(listener(decision, "resolved"))

    def pending(self) -> list[Decision]:
        return [d for d in self.decisions.values() if d.status == "pending"]

    # ---- persistence
    def save(self, call: Call) -> None:
        try:
            CALLS_DIR.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(call.created))
            path = CALLS_DIR / f"{stamp}-{call.id}.json"
            path.write_text(json.dumps(call.public(with_events=True), indent=1))
        except OSError:
            pass
