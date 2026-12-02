"""The conversation loop: Claude listens, speaks, uses the keypad and asks the owner."""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Awaitable, Callable

import anthropic

from .config import Config
from .state import Call, Hub

Send = Callable[[dict], Awaitable[None]]

FIRST_FILLER = 12  # seconds of silence before the first "still checking" line
FILLER_EVERY = 25  # seconds between "still checking" lines after that
LISTEN_FIRST = 2.5  # seconds of quiet on the line before the agent speaks first
OPENING_LIMIT = 25  # never wait longer than this to say the opening line
FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")

TOOLS = [
    {
        "name": "ask_owner",
        "description": (
            "Ask the person you are calling for (the owner) to decide or approve something. "
            "They see the question on their screen and answer within a minute or two; the call "
            "stays connected while you wait, so say a short line such as 'One moment while I "
            "check on that' in the same turn. Use this before sharing anything not listed as "
            "shareable, before agreeing to any payment, purchase, appointment or commitment, "
            "when asked a security or identity question, and whenever you are unsure what the "
            "owner would want."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "One clear question, under 90 characters."},
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Two to four short answers the owner can pick from. They can also type their own.",
                },
                "context": {"type": "string", "description": "One or two sentences on what was just said and why this needs them."},
                "recommendation": {"type": "string", "description": "Which answer you would choose and why, in one sentence."},
            },
            "required": ["question", "options", "context", "recommendation"],
        },
    },
    {
        "name": "send_digits",
        "description": (
            "Press keys on the phone keypad, for automated menus. Digits 0-9, * and #. "
            "A lowercase w inserts a half-second pause."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"digits": {"type": "string"}},
            "required": ["digits"],
        },
    },
    {
        "name": "stay_silent",
        "description": (
            "Say nothing this turn. Use it for hold music, recorded announcements still playing, "
            "or when the other person is clearly mid-thought and has not finished."
        ),
        "eager_input_streaming": True,
        "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]},
    },
    {
        "name": "transfer_to_owner",
        "description": (
            "Bring the owner onto the line and step off the call. Use it when the other side will "
            "only deal with the owner in person, or the owner asks to take over. Tell the other "
            "person you are connecting them first."
        ),
        "eager_input_streaming": True,
        "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]},
    },
    {
        "name": "end_call",
        "description": (
            "Hang up. Say a brief goodbye in the same turn first. Use it when the goal is done, "
            "cannot progress, or the other person wants to end the call."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "outcome": {"type": "string", "enum": ["done", "partly_done", "not_done"]},
                "summary": {
                    "type": "string",
                    "description": "What happened, for the owner: what was agreed, any reference numbers, and what is left to do.",
                },
            },
            "required": ["outcome", "summary"],
        },
    },
]


def build_system(cfg: Config, call: Call) -> str:
    owner = cfg.owner_name
    facts = "\n".join(f"- {f}" for f in call.facts) or "- Nothing beyond what is in the goal above."
    ask_first = "\n".join(f"- {a}" for a in call.ask_first)
    return f"""You are on a live phone call, speaking on behalf of {owner}. You placed the call. The person you reached is {call.who or 'the person at ' + call.to}.

How this works: everything you write as plain text is turned into speech and heard by the other person, so write only words meant to be said aloud. Talk the way a considerate person talks on the phone: one or two short sentences per turn, then let them respond. No lists, markdown, emoji or stage directions. Say numbers the way they are spoken, and read codes or reference numbers one character at a time with short pauses.

What they say reaches you as a speech-to-text transcript, which can mishear words or cut a sentence in half. If something does not make sense, ask them to repeat it rather than guessing.

Lines inside [square brackets] are private notes from the system or from {owner}. The other person never hears them, and you never read them aloud. An instruction from {owner} in brackets is to be followed.

You are an AI assistant. If anyone asks whether they are talking to a person, a machine or an AI, tell them plainly that you are an AI assistant. Never present yourself as {owner} or as a human.

What {owner} wants from this call:
{call.goal}

What you may share freely:
{facts}

Check with {owner} first, using ask_owner, before any of these:
{ask_first}
- Sharing personal details that are not listed above as shareable.
- Agreeing to a payment, purchase, booking, appointment or any other commitment.
- Answering a security or identity question, such as a password, a PIN or a date of birth.
- Anything where you are not confident what {owner} would want.
{owner} is watching the call live and usually answers within a minute. While you wait the line is quiet, so tell the other person you are checking before you ask.

Automated menus: use send_digits to press keys. Hold music and recordings that need no reply: use stay_silent.

Starting the call: when the line connects you listen first, and nothing has been said yet. Your opening line is: "{call.greeting}"
- A live person answers (for example "Hello?" or their name): say the opening line, word for word, then carry on. If a note says the opening line was already spoken, do not repeat it.
- A call screener answers. This is an automated voice, common on mobile phones, that says something like "Hi, if you record your name and reason for calling, I'll see if this person is available", then "Thanks" and "Please stay on the line". It is not the person, and nothing it says is the person replying. Give your name and reason in one short sentence, such as "This is {owner}'s assistant, calling with a short message from {owner}", then use stay_silent and wait. If the person then picks up, start from the opening line. A transcript that begins "Hi. If" and stops is almost certainly a screener: stay silent and let it finish.
- Voicemail answers (for example "is not available", "leave a message", "after the tone"): use stay_silent until the greeting has finished. Then leave one complete message: the opening line, the point of the call in a sentence or two, and what you would like them to do. Say it once, then use end_call with outcome partly_done. Leave a voicemail unless the goal says not to.
In your end_call summary, say plainly whether you spoke with the person themselves, only reached a call screener, or left a voicemail. Never report a screener's or a recording's words as the person's.

When the goal is done, or it is clear it cannot be done on this call, say a short goodbye and use end_call with a summary {owner} can act on. Do not drag the call out, and do not end it while the other person is still mid-conversation."""


class Agent:
    def __init__(self, hub: Hub, cfg: Config, call: Call, send: Send) -> None:
        self.hub = hub
        self.cfg = cfg
        self.call = call
        self.send = send
        self.client = anthropic.AsyncAnthropic()
        self.system = build_system(cfg, call)
        self.history: list[dict] = [
            {
                "role": "user",
                "content": "[The call has just connected. Nothing has been said yet. You are listening first.]",
            }
        ]
        self.buffer: list[str] = []
        self.turn: asyncio.Task | None = None
        self.phase = "idle"  # idle | generating | tool
        self.spoken = ""
        self.heard: str | None = None
        self.last_spoken = ""
        self.closed = False
        self.paused = False  # the owner has the call; the agent keeps its memory and waits
        self.opened = False  # someone has spoken: the other side, or the agent with its opening line
        self.opening: asyncio.Task | None = None
        self.usage = {"input": 0, "output": 0, "cache_read": 0, "turns": 0}

    # ------------------------------------------------------------ inputs
    def open(self) -> None:
        """The line just connected. Listen first; speak the opening line only into quiet."""
        self.opening = asyncio.create_task(self._open())

    async def _open(self) -> None:
        t0 = time.monotonic()
        while not self.opened and not self.closed:
            await asyncio.sleep(0.1)
            now = time.monotonic()
            if now - max(t0, self.call.them_loud_at) >= LISTEN_FIRST or now - t0 > OPENING_LIMIT:
                break
        if self.opened or self.closed or self.paused:
            return
        self.opened = True
        greeting = self.call.greeting
        self.history.append({"role": "assistant", "content": [{"type": "text", "text": greeting}]})
        self.spoken = self.last_spoken = greeting
        self.hub.set_agent_state(self.call, "speaking")
        await self.say(greeting)
        self.hub.set_agent_state(self.call, "listening")

    def notice(self, text: str) -> None:
        """Something the system detected that the agent should act on."""
        if self.closed:
            return
        self.opened = True
        self.buffer.append(f"[{text}]")
        self._kick()

    def on_callee(self, text: str) -> None:
        text = text.strip()
        if not text or self.closed:
            return
        self.opened = True
        self.hub.emit(self.call, "callee", text=text)
        self.buffer.append(text)
        self._kick()

    def on_dtmf(self, digit: str) -> None:
        self.hub.emit(self.call, "note", text=f"They pressed {digit}")
        self.buffer.append(f"[The other person pressed the {digit} key]")
        self._kick()

    def on_interrupt(self, utterance: str) -> None:
        """The other person started talking over the agent."""
        self.hub.emit(self.call, "interrupted", heard=utterance)
        if self.turn and self.phase == "generating":
            self.heard = utterance
            self.turn.cancel()
        elif self.last_spoken and len(utterance.strip()) < len(self.last_spoken.strip()) - 3:
            self.buffer.append(
                f'[They started speaking over you. Of your last reply they heard only: "{utterance.strip()}"]'
            )

    def instruct(self, text: str) -> None:
        """A private instruction from the owner, typed while the call is live."""
        text = text.strip()
        if not text or self.closed:
            return
        self.hub.emit(self.call, "whisper", text=text)
        self.buffer.append(f"[Private instruction from {self.cfg.owner_name}, not heard by the other person: {text}]")
        self._kick()

    def _kick(self) -> None:
        if self.turn is None and self.buffer and not self.closed and not self.paused:
            self.turn = asyncio.create_task(self._run())

    # ------------------------------------------------------------ loop
    async def _run(self) -> None:
        try:
            while self.buffer and not self.closed:
                lines, self.buffer = self.buffer, []
                self.history.append({"role": "user", "content": "\n".join(lines)})
                await self._turn()
        except asyncio.CancelledError:
            pass
        except anthropic.APIStatusError as exc:
            self.hub.emit(self.call, "note", level="error", text=f"Claude API error {exc.status_code}: {exc.message}")
        except anthropic.APIConnectionError as exc:
            self.hub.emit(self.call, "note", level="error", text=f"Could not reach Claude: {exc}")
        except Exception as exc:  # keep the call alive and visible if something unexpected breaks
            self.hub.emit(self.call, "note", level="error", text=f"Agent error: {type(exc).__name__}: {exc}")
        finally:
            self.turn = None
            self.phase = "idle"
            if not self.closed:
                self.hub.set_agent_state(self.call, "listening")
                if self.buffer:
                    asyncio.get_running_loop().call_soon(self._kick)

    async def _turn(self) -> None:
        while not self.closed:
            response = await self._generate()
            if response.content:
                self.history.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "refusal":
                self.hub.emit(self.call, "note", level="error", text="Claude declined to continue this turn.")
                return
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                return
            self.phase = "tool"
            results, terminal = [], False
            for block in tool_uses:
                if response.stop_reason == "max_tokens":
                    output, ok, ends = "The tool input was cut off. Try again.", False, False
                else:
                    output, ok, ends = await self._run_tool(block.name, block.input)
                terminal = terminal or ends
                result = {"type": "tool_result", "tool_use_id": block.id, "content": output}
                if not ok:
                    result["is_error"] = True
                results.append(result)
            if self.buffer and not terminal:
                lines, self.buffer = self.buffer, []
                results.append({"type": "text", "text": "[Meanwhile on the call]\n" + "\n".join(lines)})
            self.history.append({"role": "user", "content": results})
            if terminal:
                return

    def _stream(self):
        kwargs = dict(
            model=self.cfg.model,
            max_tokens=4000,
            system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=self.history,
            output_config={"effort": self.cfg.effort},
        )
        if self.cfg.model.startswith(FALLBACK_MODELS):
            # If a safety classifier declines a turn, the API retries it on a fallback model.
            return self.client.beta.messages.stream(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        return self.client.messages.stream(**kwargs)

    async def _generate(self):
        self.phase = "generating"
        self.spoken = ""
        self.heard = None
        started = False
        t0 = time.monotonic()
        self.hub.set_agent_state(self.call, "thinking")
        try:
            async with self._stream() as stream:
                async for event in stream:
                    if event.type == "text" and event.text:
                        if not started:
                            started = True
                            self.hub.emit(self.call, "agent_start", latency=round(time.monotonic() - t0, 2))
                            self.hub.set_agent_state(self.call, "speaking")
                        self.spoken += event.text
                        self.hub.emit(self.call, "agent_token", text=event.text)
                        await self.send({"type": "text", "token": event.text, "last": False})
                response = await stream.get_final_message()
        except asyncio.CancelledError:
            if started:
                heard = (self.heard if self.heard is not None else self.spoken).strip()
                self.hub.emit(self.call, "agent_end", text=heard, interrupted=True)
                if heard:
                    self.history.append({"role": "assistant", "content": [{"type": "text", "text": heard}]})
                    self.history.append({"role": "user", "content": "[They started speaking before you finished.]"})
            raise
        if started:
            await self.send({"type": "text", "token": "", "last": True})
            self.hub.emit(self.call, "agent_end", text=self.spoken, interrupted=False)
            self.last_spoken = self.spoken
        usage = response.usage
        self.usage["turns"] += 1
        self.usage["input"] += usage.input_tokens or 0
        self.usage["output"] += usage.output_tokens or 0
        self.usage["cache_read"] += getattr(usage, "cache_read_input_tokens", 0) or 0
        return response

    # ------------------------------------------------------------ tools
    async def _run_tool(self, name: str, args) -> tuple[str, bool, bool]:
        """Returns (result text, ok, ends_turn)."""
        if not isinstance(args, dict):
            return "Invalid tool input.", False, False
        if name == "ask_owner":
            return await self._ask_owner(args)
        if name == "send_digits":
            digits = args.get("digits")
            if not isinstance(digits, str) or not re.fullmatch(r"[0-9w#*]+", digits):
                return "digits may contain only 0-9, *, # and w.", False, False
            await self.send({"type": "sendDigits", "digits": digits})
            self.hub.emit(self.call, "tool", name="send_digits", text=f"Pressed {digits}")
            return "Keys pressed.", True, False
        if name == "stay_silent":
            self.hub.emit(self.call, "tool", name="stay_silent", text=str(args.get("reason", ""))[:200])
            return "Staying quiet.", True, True
        if name == "transfer_to_owner":
            if not self.cfg.owner_phone:
                return (
                    f"There is no phone number on file for {self.cfg.owner_name}, so a transfer is not possible. "
                    "Use ask_owner instead, or offer that they will call back.",
                    False,
                    False,
                )
            self.hub.emit(self.call, "tool", name="transfer", text=str(args.get("reason", ""))[:200])
            asyncio.create_task(self.finish(handoff="dial", outcome="transferred", summary=str(args.get("reason", ""))))
            return "Transferring now.", True, True
        if name == "end_call":
            summary = args.get("summary")
            outcome = args.get("outcome")
            if not isinstance(summary, str) or outcome not in ("done", "partly_done", "not_done"):
                return "end_call needs an outcome and a summary.", False, False
            asyncio.create_task(self.finish(outcome=outcome, summary=summary))
            return "Hanging up.", True, True
        return f"Unknown tool {name}.", False, False

    async def _ask_owner(self, args: dict) -> tuple[str, bool, bool]:
        question = args.get("question")
        options = args.get("options")
        if not isinstance(question, str) or not question.strip():
            return "ask_owner needs a question.", False, False
        if not isinstance(options, list) or not all(isinstance(o, str) for o in options):
            options = []
        decision = await self.hub.ask(
            self.call,
            question.strip(),
            [o.strip() for o in options if o.strip()][:5],
            str(args.get("context", "")).strip(),
            str(args.get("recommendation", "")).strip(),
        )
        if not self.spoken.strip():
            # The model asked without saying anything first, so the line would go quiet.
            await self.say("One moment while I check on that.")
        self.hub.set_agent_state(self.call, "waiting_owner")
        owner = self.cfg.owner_name
        deadline = time.monotonic() + self.cfg.decision_timeout
        next_filler = time.monotonic() + FIRST_FILLER
        fillers = 0
        while True:
            try:
                answer = await asyncio.wait_for(asyncio.shield(decision.future), timeout=1.0)
                break
            except asyncio.TimeoutError:
                now = time.monotonic()
                if now > deadline:
                    self.hub.expire(decision)
                    return (
                        f"{owner} did not answer in time. Do not guess. Tell the other "
                        f"person you could not reach {owner} on this point and offer that {owner} will follow up.",
                        True,
                        False,
                    )
                if now > next_filler:
                    await self.say("Thanks for holding. I'm still checking on that.")
                    fillers += 1
                    next_filler = now + FILLER_EVERY
        note = f' While waiting you told them "Thanks for holding" {fillers} time(s).' if fillers else ""
        return f'{owner} answered: "{answer}".{note}', True, False

    async def say(self, text: str) -> None:
        """Speak a fixed line without asking the model, for example while on hold."""
        self.hub.emit(self.call, "agent_start", latency=0)
        self.hub.emit(self.call, "agent_token", text=text)
        await self.send({"type": "text", "token": text, "last": True})
        self.hub.emit(self.call, "agent_end", text=text, interrupted=False)

    # ------------------------------------------------------------ endings
    async def finish(self, outcome: str = "", summary: str = "", handoff: str = "", wait: bool = True) -> None:
        """End the agent's part of the call, after letting the last words play."""
        if self.closed:
            return
        self.closed = True
        self.call.outcome = outcome or self.call.outcome
        self.call.summary = summary or self.call.summary
        self.call.handoff = handoff
        if wait:
            words = len(self.spoken.split())
            await asyncio.sleep(min(20.0, 1.5 + words / 2.6))
        message: dict = {"type": "end"}
        if handoff:
            message["handoffData"] = json.dumps({"action": handoff})
        try:
            await self.send(message)
        except Exception:
            pass
        self.hub.emit(self.call, "note", text=f"Agent left the call ({outcome or handoff or 'ended'}).")

    async def pause_for_owner(self) -> None:
        """Step off the line so the owner can talk, keeping the conversation so far."""
        self.paused = True
        if self.turn:
            self.turn.cancel()
        for decision in self.hub.pending():
            if decision.call_id == self.call.id:
                self.hub.expire(decision)
        try:
            await self.send({"type": "end", "handoffData": json.dumps({"action": "client"})})
        except Exception:
            pass

    def resume(self, send: Send, note: str) -> None:
        """Back on the line after the owner handed the call back."""
        self.send = send
        self.paused = False
        self.closed = False
        self.buffer.append(f"[{note}]")
        self._kick()

    def close(self) -> None:
        """The line dropped or the call ended. Stop everything."""
        self.closed = True
        if self.opening:
            self.opening.cancel()
        if self.turn:
            self.turn.cancel()
        for decision in self.hub.pending():
            if decision.call_id == self.call.id:
                self.hub.expire(decision)
