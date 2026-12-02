"""callagent: start the server, place calls, watch them, and answer decisions from a terminal."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

import httpx
import websockets

from .config import load

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"
BLUE, GREEN, YELLOW, RED = "\033[34m", "\033[32m", "\033[33m", "\033[31m"


def base() -> str:
    return f"http://127.0.0.1:{load().private_port}"


def api(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, base() + path, timeout=30, **kwargs)
    except httpx.ConnectError:
        sys.exit("The call agent server is not running. Start it with: callagent serve")
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        sys.exit(f"Error: {detail}")
    return response.json()


def pick_call(call_id: str | None) -> dict:
    calls = api("GET", "/api/calls")
    if call_id:
        matches = [c for c in calls if c["id"].startswith(call_id)]
    else:
        matches = [c for c in calls if c["status"] not in ("ended", "failed")] or calls[-1:]
    if not matches:
        sys.exit("No calls yet.")
    return matches[-1]


# ------------------------------------------------------------------ commands
def cmd_serve(args) -> None:
    from .server import serve

    try:
        asyncio.run(serve(tunnel=not args.no_tunnel))
    except KeyboardInterrupt:
        pass


def cmd_status(_args) -> None:
    health = api("GET", "/api/health")
    labels = {
        "anthropic_key": "Claude API key",
        "twilio_account": "Twilio account SID and number",
        "twilio_token": "Twilio auth token",
        "public_url": "Public URL (tunnel)",
        "owner_phone": "Your phone, for take-over",
        "iterated": "Iterated Inbox bridge",
    }
    for key, label in labels.items():
        value = health.get(key)
        mark = f"{GREEN}ready{RESET}" if value else f"{YELLOW}missing{RESET}"
        print(f"  {label:32} {mark}{'  ' + value if isinstance(value, str) and value else ''}")
    print(f"  {'Model':32} {health.get('model')}")


def cmd_voices(_args) -> None:
    data = api("GET", "/api/voices")
    for voice in data["voices"]:
        mark = "  (default)" if voice["id"] == data["default"] else ""
        print(f"  {voice['id']:16} {voice['label']}{mark}")


def cmd_call(args) -> None:
    body = {
        "to": args.number,
        "who": args.who or "",
        "goal": args.goal,
        "facts": args.fact or [],
        "ask_first": args.ask_first or [],
        "greeting": args.greeting or "",
        "voice": args.voice or "",
        "simulate": args.sim,
    }
    call = api("POST", "/api/calls", json=body)
    print(f"Call {BOLD}{call['id']}{RESET} to {call['to']}: {call['status']}")
    if args.sim:
        print(f"Simulated. In another terminal run:  callagent sim {call['id']}")
    if not args.no_watch:
        asyncio.run(watch(call["id"]))


def cmd_decisions(_args) -> None:
    pending = api("GET", "/api/decisions")
    if not pending:
        print("Nothing is waiting on you.")
    for d in pending:
        print_decision(d)


def cmd_approve(args) -> None:
    pending = api("GET", "/api/decisions")
    if not pending:
        sys.exit("Nothing is waiting on you.")
    words = ([args.id] if args.id else []) + list(args.answer)
    matches = [d for d in pending if words and d["id"] == words[0]]
    if matches:
        words = words[1:]
    elif len(pending) == 1:
        matches = pending
    else:
        sys.exit("More than one decision is waiting. Start with its id: " + ", ".join(d["id"] for d in pending))
    decision = matches[0]
    if not words:
        print_decision(decision)
        sys.exit("\nAdd your answer: a number or your own words.")
    answer = resolve_answer(decision, " ".join(words))
    api("POST", f"/api/decisions/{decision['id']}", json={"answer": answer, "via": "cli"})
    print(f"Answered {decision['id']}: {answer}")


def cmd_say(args) -> None:
    call = pick_call(args.call)
    api("POST", f"/api/calls/{call['id']}/instruct", json={"text": " ".join(args.text)})
    print("Sent to the agent.")


def cmd_hangup(args) -> None:
    call = pick_call(args.call)
    api("POST", f"/api/calls/{call['id']}/hangup")
    print(f"Call {call['id']} ended.")


def cmd_takeover(args) -> None:
    call = pick_call(args.call)
    api("POST", f"/api/calls/{call['id']}/takeover")
    print("Your phone will ring; the agent is stepping off.")


def cmd_watch(args) -> None:
    call = pick_call(args.call)
    try:
        asyncio.run(watch(call["id"]))
    except KeyboardInterrupt:
        pass


def cmd_sim(args) -> None:
    call = pick_call(args.call)
    detail = api("GET", f"/api/calls/{call['id']}")
    if not detail.get("token"):
        sys.exit("That call is not a simulation.")
    lines = None
    if args.script:
        lines = [line.strip() for line in open(args.script) if line.strip()]
    try:
        asyncio.run(simulate(detail, lines, args.pause))
    except KeyboardInterrupt:
        pass


# ------------------------------------------------------------------ helpers
def resolve_answer(decision: dict, raw: str) -> str:
    raw = raw.strip()
    if raw.isdigit() and 1 <= int(raw) <= len(decision["options"]):
        return decision["options"][int(raw) - 1]
    return raw


def print_decision(d: dict) -> None:
    print(f"\n{YELLOW}{BOLD}DECISION {d['id']}{RESET}  {BOLD}{d['question']}{RESET}")
    if d.get("context"):
        print(f"  {DIM}{d['context']}{RESET}")
    for i, option in enumerate(d["options"], 1):
        print(f"  {i}. {option}")
    if d.get("recommendation"):
        print(f"  {DIM}Agent suggests: {d['recommendation']}{RESET}")


async def stdin_lines():
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            return
        yield line.rstrip("\n")


async def watch(call_id: str) -> None:
    """Live transcript in the terminal. Type a number or text to answer a decision."""
    cfg = load()
    url = f"ws://127.0.0.1:{cfg.private_port}/ws"
    pending: dict[str, dict] = {}
    speaking = False
    done = asyncio.Event()

    def show(event: dict) -> None:
        nonlocal speaking
        if event.get("call_id") != call_id:
            return
        kind = event["type"]
        if kind == "agent_token":
            if not speaking:
                sys.stdout.write(f"{BLUE}Agent:{RESET} ")
                speaking = True
            sys.stdout.write(event["text"])
            sys.stdout.flush()
            return
        if kind == "agent_end":
            if not speaking:
                sys.stdout.write(f"{BLUE}Agent:{RESET} {event['text']}")
            sys.stdout.write(f" {DIM}(cut off){RESET}\n" if event.get("interrupted") else "\n")
            speaking = False
            return
        if speaking and kind != "agent_start":
            sys.stdout.write("\n")
            speaking = False
        if kind == "callee":
            print(f"{GREEN}Them: {RESET} {event['text']}")
        elif kind == "call":
            call = event["call"]
            extra = f" {call['error']}" if call.get("error") else ""
            print(f"{DIM}-- call {call['status']}{extra}{RESET}")
            if call["status"] in ("ended", "failed"):
                if call.get("summary"):
                    print(f"{BOLD}Summary:{RESET} {call['summary']}")
                done.set()
        elif kind == "decision":
            d = event["decision"]
            if d["status"] == "pending":
                pending[d["id"]] = d
                print_decision(d)
                print(f"  {DIM}Type a number or your own answer, then Enter.{RESET}")
            else:
                pending.pop(d["id"], None)
                if d["status"] == "answered":
                    print(f"{YELLOW}-- you answered ({d['answered_via']}): {d['answer']}{RESET}")
                else:
                    print(f"{YELLOW}-- decision {d['id']} timed out{RESET}")
        elif kind in ("note", "tool"):
            colour = RED if event.get("level") == "error" else DIM
            print(f"{colour}-- {event.get('text', '')}{RESET}")
        elif kind == "whisper":
            print(f"{DIM}-- you told the agent: {event['text']}{RESET}")

    async def reader(ws) -> None:
        async for raw in ws:
            message = json.loads(raw)
            if message["type"] == "snapshot":
                for call in message["calls"]:
                    if call["id"] == call_id:
                        for event in call["events"]:
                            show(event)
                for d in message["decisions"]:
                    if d["call_id"] == call_id and d["status"] == "pending":
                        pending[d["id"]] = d
            else:
                show(message)

    async def typist() -> None:
        async for line in stdin_lines():
            line = line.strip()
            if not line:
                continue
            async with httpx.AsyncClient(base_url=base(), timeout=30) as http:
                if line in ("/hangup", "/hang"):
                    await http.post(f"/api/calls/{call_id}/hangup")
                elif line == "/takeover":
                    r = await http.post(f"/api/calls/{call_id}/takeover")
                    if r.status_code >= 400:
                        print(f"{RED}{r.json().get('detail')}{RESET}")
                elif line.startswith("/say "):
                    await http.post(f"/api/calls/{call_id}/instruct", json={"text": line[5:]})
                elif pending:
                    decision = next(iter(pending.values()))
                    await http.post(
                        f"/api/decisions/{decision['id']}",
                        json={"answer": resolve_answer(decision, line), "via": "cli"},
                    )
                else:
                    await http.post(f"/api/calls/{call_id}/instruct", json={"text": line})

    print(f"{DIM}Watching call {call_id}. Type to instruct the agent, /hangup to end, /takeover to step in.{RESET}")
    try:
        async with websockets.connect(url) as ws:
            tasks = [asyncio.create_task(reader(ws)), asyncio.create_task(typist()), asyncio.create_task(done.wait())]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            await asyncio.sleep(0.3)
            for task in tasks:
                task.cancel()
    except OSError:
        sys.exit("The call agent server is not running. Start it with: callagent serve")


async def simulate(call: dict, lines: list[str] | None, pause: float) -> None:
    """Play the other end of the line, speaking Twilio's ConversationRelay protocol in text."""
    cfg = load()
    url = f"ws://127.0.0.1:{cfg.public_port}/relay/{call['token']}"
    quiet = asyncio.Event()
    last_activity = [time.monotonic()]

    async with websockets.connect(url) as ws:
        await ws.send(json.dumps({"type": "setup", "callSid": "CAsimulated", "from": "+10000000000", "to": call["to"]}))

        async def reader() -> None:
            talking = False
            async for raw in ws:
                message = json.loads(raw)
                last_activity[0] = time.monotonic()
                if message["type"] == "text":
                    if message.get("token"):
                        if not talking:
                            sys.stdout.write(f"{BLUE}Agent:{RESET} ")
                            talking = True
                        sys.stdout.write(message["token"])
                        sys.stdout.flush()
                    if message.get("last"):
                        sys.stdout.write("\n")
                        talking = False
                        quiet.set()
                elif message["type"] == "sendDigits":
                    print(f"{DIM}-- agent pressed {message['digits']}{RESET}")
                elif message["type"] == "end":
                    print(f"{DIM}-- agent hung up {message.get('handoffData', '')}{RESET}")
                    return

        async def speaker() -> None:
            if lines is None:
                print(f"{DIM}You are the person being called. Type what you say.{RESET}")
                async for line in stdin_lines():
                    if line.strip():
                        await ws.send(json.dumps({"type": "prompt", "voicePrompt": line, "lang": "en-US", "last": True}))
                return
            for line in lines:
                await asyncio.sleep(pause)
                print(f"{GREEN}Them: {RESET} {line}")
                quiet.clear()
                await ws.send(json.dumps({"type": "prompt", "voicePrompt": line, "lang": "en-US", "last": True}))
                # Wait for the agent to finish replying, allowing time for owner decisions.
                while True:
                    try:
                        await asyncio.wait_for(quiet.wait(), timeout=240)
                    except asyncio.TimeoutError:
                        break
                    quiet.clear()
                    await asyncio.sleep(2.5)
                    if time.monotonic() - last_activity[0] >= 2.4:
                        break
            await asyncio.sleep(30)

        tasks = [asyncio.create_task(reader()), asyncio.create_task(speaker())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in tasks:
            task.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(prog="callagent", description="An AI agent that makes phone calls for you.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="start the server and the interface")
    p.add_argument("--no-tunnel", action="store_true", help="do not start ngrok (simulation only)")
    p.set_defaults(func=cmd_serve)

    sub.add_parser("status", help="show what is set up").set_defaults(func=cmd_status)
    sub.add_parser("voices", help="list the voices the agent can use").set_defaults(func=cmd_voices)

    p = sub.add_parser("call", help="place a call")
    p.add_argument("number")
    p.add_argument("--who", help="who you are calling, e.g. 'Sam, my cousin'")
    p.add_argument("--goal", required=True, help="what you want from the call")
    p.add_argument("--fact", action="append", help="something the agent may share (repeatable)")
    p.add_argument("--ask-first", action="append", help="something to check with you before doing (repeatable)")
    p.add_argument("--greeting", help="override the opening line")
    p.add_argument("--voice", help="voice id; see: callagent voices")
    p.add_argument("--sim", action="store_true", help="simulate instead of dialing")
    p.add_argument("--no-watch", action="store_true")
    p.set_defaults(func=cmd_call)

    p = sub.add_parser("watch", help="live transcript; answer decisions by typing")
    p.add_argument("call", nargs="?")
    p.set_defaults(func=cmd_watch)

    sub.add_parser("decisions", help="list decisions waiting on you").set_defaults(func=cmd_decisions)

    p = sub.add_parser("approve", help="answer a decision: callagent approve [id] [number or text]")
    p.add_argument("id", nargs="?")
    p.add_argument("answer", nargs="*")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("say", help="privately instruct the agent mid-call")
    p.add_argument("text", nargs="+")
    p.add_argument("--call")
    p.set_defaults(func=cmd_say)

    p = sub.add_parser("hangup", help="end a call")
    p.add_argument("call", nargs="?")
    p.set_defaults(func=cmd_hangup)

    p = sub.add_parser("takeover", help="ring your phone and step into the call")
    p.add_argument("call", nargs="?")
    p.set_defaults(func=cmd_takeover)

    p = sub.add_parser("sim", help="play the other end of a simulated call")
    p.add_argument("call", nargs="?")
    p.add_argument("--script", help="file with one line per thing the other person says")
    p.add_argument("--pause", type=float, default=1.0)
    p.set_defaults(func=cmd_sim)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
