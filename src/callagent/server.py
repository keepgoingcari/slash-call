"""Two listeners.

public  (127.0.0.1:public_port)  only what Twilio needs; this is the port the tunnel exposes
private (127.0.0.1:private_port) the interface and the control API; never tunnelled
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
import shutil
import socket
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from . import twilio_api
from .audio import loudness
from .brain import Agent
from .config import MODELS, Config, apply_settings, load, normalize_number, settings
from .iterated import IteratedBridge
from .preview import Previewer
from .state import Call, Hub
from .voices import VOICES, load_extra

WEB = Path(__file__).parent / "web"


def default_greeting(cfg: Config, who: str) -> str:
    # "Sam, my cousin" -> "Sam". A business name such as "Acme Internet support" gets no name.
    name = who.split(",")[0].strip()
    first = "".join(ch for ch in name.split()[0] if ch.isalpha()) if name else ""
    known = bool(first) and ("," in who or len(name.split()) == 1)
    text = cfg.greeting_template.replace("{owner}", cfg.owner_name)
    return text.replace("{name}", first) if known else re.sub(r"\s*\{name\}", "", text)


def build(cfg: Config) -> tuple[FastAPI, FastAPI, Hub]:
    hub = Hub()
    bridge = IteratedBridge(hub)
    previewer = Previewer()
    public = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    private = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    # ================================================================ public: Twilio only
    async def twilio_form(request: Request, token: str, path: str) -> tuple[Call, dict]:
        call = hub.by_token.get(token)
        if not call:
            raise HTTPException(404)
        params = dict(parse_qsl((await request.body()).decode(), keep_blank_values=True))
        signature = request.headers.get("x-twilio-signature", "")
        if not call.simulate and not twilio_api.signature_ok(
            cfg.twilio_auth_token, f"{cfg.public_url}{path}", params, signature
        ):
            hub.emit(call, "note", level="error", text=f"Rejected a Twilio webhook: signature check failed on {path.rsplit('/', 2)[-2]}.")
            raise HTTPException(403)
        return call, params

    @public.post("/twilio/status/{token}")
    async def twilio_status(token: str, request: Request):
        call, params = await twilio_form(request, token, f"/twilio/status/{token}")
        status = params.get("CallStatus", "")
        mapping = {
            "initiated": "dialing",
            "queued": "dialing",
            "ringing": "ringing",
            "in-progress": "in-progress",
            "completed": "ended",
            "busy": "failed",
            "no-answer": "failed",
            "failed": "failed",
            "canceled": "failed",
        }
        if status in mapping:
            extra = {"error": f"The call was not answered ({status})."} if mapping[status] == "failed" else {}
            hub.set_status(call, mapping[status], **extra)
            if mapping[status] in ("ended", "failed") and call.agent:
                call.agent.close()
        return Response(status_code=204)

    @public.post("/twilio/action/{token}")
    async def twilio_action(token: str, request: Request):
        """Twilio asks what to do after the agent leaves the call."""
        call, params = await twilio_form(request, token, f"/twilio/action/{token}")
        if params.get("ErrorMessage"):
            hub.emit(call, "note", level="error", text=f"Twilio: {params['ErrorMessage']}")
        if call.handoff == "client":
            # The owner is joining from the Mac. The agent is paused, not gone.
            call.owner_on = True
            hub.emit(call, "note", text=f"{cfg.owner_name} is joining the call.")
            hub.set_agent_state(call, "owner")
            hub.emit(call, "call", call=call.public())
            twiml = twilio_api.takeover_twiml(cfg, call, for_owner=False)
        elif call.handoff == "dial" and cfg.owner_phone:
            hub.emit(call, "note", text=f"Connecting {cfg.owner_name} to the call.")
            twiml = (
                f'<Response><Dial callerId="{cfg.twilio_from_number}">{cfg.owner_phone}</Dial></Response>'
            )
        else:
            twiml = "<Response><Hangup/></Response>"
        return Response(twiml, media_type="text/xml")

    def resume_twiml(call: Call, note: str) -> str:
        call.owner_on = False
        call.owner_joined = False
        call.handback = False
        call.handoff = ""
        call.awaiting_resume = True
        call.resume_note = note
        hub.emit(call, "call", call=call.public())
        return twilio_api.relay_twiml(cfg, call, resume=True)

    @public.post("/twilio/afterdial/{token}")
    async def twilio_afterdial(token: str, request: Request):
        """The take over room closed: the owner left. Give the call back to the agent."""
        call, _params = await twilio_form(request, token, f"/twilio/afterdial/{token}")
        owner = cfg.owner_name
        if call.status in ("ended", "failed"):
            return Response("<Response><Hangup/></Response>", media_type="text/xml")
        if not call.awaiting_resume and call.handoff != "client":
            return Response("<Response><Hangup/></Response>", media_type="text/xml")
        if call.handback:
            note = (
                f"{owner} took over and spoke with them directly; you did not hear that part. {owner} has now "
                "handed the call back to you. Say one short line so they know the assistant is back, then carry on toward the goal."
            )
        else:
            note = (
                f"{owner} was on the call in your place and the connection from their side dropped. You did not hear "
                "that part. Say one short line so they know the assistant is back, then carry on toward the goal."
            )
            hub.emit(call, "note", level="error", text="Your Mac dropped off the call. The agent is taking it back.")
        return Response(resume_twiml(call, note), media_type="text/xml")

    @public.post("/twilio/ownerleg/{token}")
    async def twilio_ownerleg(token: str, request: Request):
        """Progress of the leg that rings the owner's Mac."""
        call, params = await twilio_form(request, token, f"/twilio/ownerleg/{token}")
        if params.get("CallStatus") == "in-progress":
            call.owner_joined = True
        return Response(status_code=204)

    @public.post("/twilio/amd/{token}")
    async def twilio_amd(token: str, request: Request):
        """Twilio's answering machine detection, which runs alongside the conversation."""
        call, params = await twilio_form(request, token, f"/twilio/amd/{token}")
        call.answered_by = params.get("AnsweredBy", "")
        if call.answered_by.startswith("machine") and call.agent and call.status == "in-progress" and not call.owner_on:
            hub.emit(call, "note", text="A machine answered, not a person. Its recording has finished.")
            call.agent.notice(
                "Automatic detection says a machine answered, not a person, and its recording has just finished. "
                "Judge from what you heard. If it was a voicemail greeting and you have not left the message yet, leave it now, once and in full, then end the call. "
                "If you already left it, end the call. If it was a call screener asking for your name and reason, follow the call screener steps instead."
            )
        return Response(status_code=204)

    async def rescue_if_owner_missing(call: Call) -> None:
        """If the Mac never picks up, do not leave the other person in silence: bring the agent back."""
        await asyncio.sleep(22)
        if call.handoff == "client" and not call.owner_joined and call.status == "in-progress" and call.sid:
            hub.emit(call, "note", level="error", text="This Mac did not connect, so the agent is taking the call back.")
            note = f"{cfg.owner_name} tried to join the call but could not be connected. Apologise for the short silence in one line and carry on."
            try:
                await twilio_api.redirect_call(cfg, call.sid, resume_twiml(call, note))
            except httpx.HTTPError:
                pass

    @public.websocket("/relay/{token}")
    async def relay(ws: WebSocket, token: str):
        """ConversationRelay: Twilio sends what was heard, we send what to say."""
        call = hub.by_token.get(token)
        resuming = bool(call and call.agent is not None)
        if not call or call.status in ("ended", "failed") or (resuming and not call.awaiting_resume):
            await ws.close(code=1008)
            return
        await ws.accept()
        lock = asyncio.Lock()

        async def send(message: dict) -> None:
            async with lock:
                await ws.send_text(json.dumps(message))

        if resuming:
            agent = call.agent
            call.awaiting_resume = False
        else:
            agent = Agent(hub, cfg, call, send)
            call.agent = agent
        try:
            while True:
                message = json.loads(await ws.receive_text())
                kind = message.get("type")
                if kind == "setup" and resuming:
                    hub.emit(call, "note", text="The agent is back on the call.")
                    hub.set_agent_state(call, "thinking")
                    agent.resume(send, call.resume_note)
                elif kind == "setup":
                    call.sid = message.get("callSid", call.sid)
                    hub.set_status(call, "in-progress")
                    hub.set_agent_state(call, "listening")
                    agent.open()
                elif kind == "prompt":
                    if message.get("last", True):
                        agent.on_callee(message.get("voicePrompt", ""))
                elif kind == "interrupt":
                    agent.on_interrupt(message.get("utteranceUntilInterrupt", ""))
                elif kind == "dtmf":
                    agent.on_dtmf(str(message.get("digit", "")))
                elif kind == "error":
                    hub.emit(call, "note", level="error", text=f"Twilio: {message.get('description', '')}")
        except WebSocketDisconnect:
            pass
        finally:
            # Paused for the owner: keep the agent so it can pick the call back up on hand back.
            paused = call.handoff == "client" and not call.simulate and call.status not in ("ended", "failed")
            if not paused:
                agent.close()
                if call.simulate or call.handoff != "dial":
                    hub.set_status(call, "ended")
                if agent.usage["turns"]:
                    hub.emit(call, "note", text="Claude usage: {turns} turns, {input} in, {output} out.".format(**agent.usage))

    @public.websocket("/media/{token}")
    async def media(ws: WebSocket, token: str):
        """Twilio Media Stream: raw call audio, reduced here to loudness for the sound wave."""
        call = hub.by_token.get(token)
        if not call or call.status in ("ended", "failed"):
            await ws.close(code=1008)
            return
        await ws.accept()
        names = {"inbound": "them", "outbound": "agent"}
        peak = {"them": 0.0, "agent": 0.0}
        count = {"them": 0, "agent": 0}
        try:
            while True:
                message = json.loads(await ws.receive_text())
                if message.get("event") == "media":
                    media_part = message.get("media", {})
                    who = names.get(media_part.get("track", ""))
                    if not who:
                        continue
                    if call.listeners:
                        try:
                            frame = (b"\x01" if who == "agent" else b"\x00") + base64.b64decode(media_part.get("payload", ""))
                        except ValueError:
                            frame = b""
                        for listener in list(call.listeners):
                            try:
                                listener.put_nowait(frame)
                            except asyncio.QueueFull:
                                pass
                    loud = loudness(media_part.get("payload", ""))
                    if who == "them" and loud > 0.25:
                        call.them_loud_at = time.monotonic()
                    peak[who] = max(peak[who], loud)
                    count[who] += 1
                    if count[who] >= 3:  # 60 ms of audio per update
                        hub.emit(call, "level", who=who, v=round(peak[who], 3))
                        peak[who], count[who] = 0.0, 0
                elif message.get("event") == "start":
                    hub.emit(call, "note", text="Live audio connected for the sound wave.")
                elif message.get("event") == "stop":
                    break
        except (WebSocketDisconnect, ValueError):
            pass

    # ================================================================ private: interface + API
    allowed_origins = {f"http://127.0.0.1:{cfg.private_port}", f"http://localhost:{cfg.private_port}"}

    @private.middleware("http")
    async def same_origin_only(request: Request, call_next):
        # Another web page open in the browser must not be able to place calls through this API.
        origin = request.headers.get("origin")
        if origin and origin not in allowed_origins:
            return Response("Forbidden", status_code=403)
        return await call_next(request)

    @private.get("/")
    async def index():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    @private.get("/live.js")
    async def live_js():
        return FileResponse(WEB / "live.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})

    @private.get("/vendor/twilio-voice.js")
    async def twilio_voice_js():
        return FileResponse(WEB / "vendor" / "twilio-voice-2.19.0.min.js", media_type="text/javascript")

    @private.get("/api/voice-token")
    async def voice_token():
        if not cfg.voice_client_ready:
            raise HTTPException(400, "No Twilio API key yet, so this Mac cannot join calls.")
        return {"token": twilio_api.voice_token(cfg), "identity": twilio_api.OWNER_IDENTITY}

    @private.websocket("/ws/audio/{call_id}")
    async def audio_socket(ws: WebSocket, call_id: str):
        """Listen in: the call's audio, one small frame at a time. Nothing is stored."""
        origin = ws.headers.get("origin")
        call = hub.calls.get(call_id)
        if (origin and origin not in allowed_origins) or not call:
            await ws.close(code=1008)
            return
        await ws.accept()
        queue: asyncio.Queue = asyncio.Queue(maxsize=400)
        for other in list(call.listeners):  # one place plays the call at a time, so it is never heard doubled
            try:
                other.put_nowait(None)
            except asyncio.QueueFull:
                pass
            call.listeners.discard(other)
        call.listeners.add(queue)
        try:
            while call.status not in ("ended", "failed"):
                try:
                    frame = await asyncio.wait_for(queue.get(), timeout=2)
                except asyncio.TimeoutError:
                    continue
                if frame is None:
                    break
                if frame:
                    await ws.send_bytes(frame)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            call.listeners.discard(queue)

    @private.get("/menubar")
    async def menubar():
        return FileResponse(WEB / "menubar.html", headers={"Cache-Control": "no-store"})

    @private.get("/api/health")
    async def health():
        return {**cfg.readiness(), "iterated": bridge.enabled}

    @private.get("/api/voices")
    async def voices():
        load_extra()
        await previewer.load()
        return {
            "default": cfg.default_voice,
            "preview": previewer.enabled,
            "preview_error": previewer.error,
            "voices": [
                {
                    "id": k,
                    "label": v["label"],
                    "group": v.get("group") or {"ElevenLabs": "ElevenLabs", "Google": "Google", "Amazon": "Amazon"}.get(v["provider"], "Other"),
                    "preview": previewer.enabled and v["provider"] == "ElevenLabs",
                }
                for k, v in VOICES.items()
            ],
        }

    @private.post("/api/voices/{voice_id}/preview")
    async def preview(voice_id: str, body: dict | None = None):
        try:
            audio, model = await previewer.audio(voice_id, str((body or {}).get("text", "")))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Could not reach ElevenLabs: {exc}")
        return Response(audio, media_type="audio/mpeg", headers={"X-Voice-Model": model, "Cache-Control": "no-store"})

    @private.get("/api/settings")
    async def get_settings():
        load_extra()
        return {
            "settings": settings(cfg),
            "models": [{"id": k, "label": v} for k, v in MODELS.items()],
            "account": {"number": cfg.twilio_from_number, "mac_takeover": cfg.voice_client_ready},
        }

    @private.post("/api/settings")
    async def save_settings(body: dict):
        if "default_voice" in body and body["default_voice"] not in VOICES:
            raise HTTPException(400, "Unknown voice.")
        try:
            saved = apply_settings(cfg, body)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"settings": saved, "health": {**cfg.readiness(), "iterated": bridge.enabled}}

    @private.get("/api/calls")
    async def list_calls():
        return [c.public() for c in sorted(hub.calls.values(), key=lambda c: c.created)]

    @private.get("/api/calls/{call_id}")
    async def get_call(call_id: str):
        call = hub.calls.get(call_id)
        if not call:
            raise HTTPException(404, "No such call")
        return {**call.public(with_events=True), "token": call.token if call.simulate else ""}

    @private.post("/api/calls")
    async def create_call(body: dict):
        simulate = bool(body.get("simulate"))
        goal = str(body.get("goal", "")).strip()
        if not goal:
            raise HTTPException(400, "Say what the call is for.")
        try:
            to = normalize_number(str(body.get("to", ""))) if not simulate or body.get("to") else "+10000000000"
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        if not cfg.has_anthropic:
            raise HTTPException(400, "No Claude API key in the server's environment.")
        if not simulate:
            if not cfg.twilio_ready:
                raise HTTPException(400, "Twilio is not set up yet (account SID, number and auth token).")
            if not cfg.public_url:
                raise HTTPException(400, "No public URL yet. The tunnel is not running.")
        who = str(body.get("who", "")).strip()
        load_extra()
        voice = str(body.get("voice", "")).strip() or cfg.default_voice
        if voice not in VOICES:
            raise HTTPException(400, f"Unknown voice {voice!r}. Choices: {', '.join(VOICES)}")
        call = hub.new_call(
            to=to,
            who=who,
            goal=goal,
            facts=[str(f).strip() for f in body.get("facts", []) if str(f).strip()] + list(cfg.standing_facts),
            ask_first=[str(a).strip() for a in body.get("ask_first", []) if str(a).strip()] + list(cfg.standing_ask_first),
            greeting=str(body.get("greeting", "")).strip() or default_greeting(cfg, who),
            voice=voice,
            simulate=simulate,
        )
        if not simulate:
            try:
                call.sid = await twilio_api.place_call(cfg, call)
                hub.set_status(call, "dialing")
            except (RuntimeError, httpx.HTTPError) as exc:
                reason = str(exc) or f"Could not reach Twilio ({type(exc).__name__}). Try again."
                hub.set_status(call, "failed", error=reason)
                raise HTTPException(502, reason)
        return {**call.public(), "token": call.token if simulate else ""}

    def live_call(call_id: str) -> Call:
        call = hub.calls.get(call_id)
        if not call:
            raise HTTPException(404, "No such call")
        return call

    @private.post("/api/calls/{call_id}/instruct")
    async def instruct(call_id: str, body: dict):
        call = live_call(call_id)
        if not call.agent or call.agent.closed:
            raise HTTPException(409, "The agent is not on this call.")
        call.agent.instruct(str(body.get("text", "")))
        return {"ok": True}

    @private.post("/api/calls/{call_id}/hangup")
    async def hangup(call_id: str):
        call = live_call(call_id)
        hub.emit(call, "note", text=f"{cfg.owner_name} ended the call.")
        if call.agent and not call.agent.closed and not call.agent.paused:
            await call.agent.finish(outcome="ended_by_owner", wait=False)
        elif call.agent:
            call.agent.close()
        if call.sid and not call.simulate:
            try:
                await twilio_api.hang_up(cfg, call.sid)
            except httpx.HTTPError:
                pass
        if call.status not in ("ended", "failed"):
            hub.set_status(call, "ended")
        return {"ok": True}

    @private.post("/api/calls/{call_id}/takeover")
    async def takeover(call_id: str, body: dict | None = None):
        """Put the owner on the call in place of the agent: on this Mac, or by ringing their phone."""
        call = live_call(call_id)
        target = str((body or {}).get("target", "phone"))
        if not call.agent or call.agent.closed or call.agent.paused:
            raise HTTPException(409, "The agent is not on this call.")
        if call.simulate:
            raise HTTPException(400, "Take over needs a real call.")
        if target == "mac":
            if not cfg.voice_client_ready:
                raise HTTPException(400, "No Twilio API key yet, so this Mac cannot join calls.")
            try:
                await twilio_api.ring_owner_mac(cfg, call)   # the Mac starts joining before the agent lets go
            except (RuntimeError, httpx.HTTPError) as exc:
                raise HTTPException(502, str(exc) or "Could not reach Twilio.")
            call.handoff = "client"
            call.handback = False
            call.owner_joined = False
            await call.agent.pause_for_owner()
            asyncio.create_task(rescue_if_owner_missing(call))
            return {"ok": True}
        if not cfg.owner_phone:
            raise HTTPException(400, "Add owner_phone to config.toml to take over by phone.")
        await call.agent.say(f"One moment, I'm connecting you with {cfg.owner_name} now.")
        asyncio.create_task(call.agent.finish(handoff="dial", outcome="transferred", summary="Owner took over."))
        return {"ok": True}

    @private.post("/api/calls/{call_id}/handback")
    async def handback(call_id: str):
        """The owner is about to leave the line; the agent should pick the call back up."""
        call = live_call(call_id)
        if not call.owner_on:
            raise HTTPException(409, "You are not on this call.")
        call.handback = True
        hub.emit(call, "note", text="Handing the call back to the agent.")
        return {"ok": True}

    @private.post("/api/calls/{call_id}/voice")
    async def change_voice(call_id: str, body: dict):
        """Switch the agent's voice while the call is live."""
        call = live_call(call_id)
        load_extra()
        preset = VOICES.get(str(body.get("voice", "")))
        if not preset:
            raise HTTPException(400, "Unknown voice.")
        if not call.agent or call.agent.closed:
            raise HTTPException(409, "The agent is not on this call.")
        await call.agent.send(
            {"type": "language", "ttsLanguage": "en-US", "ttsProvider": preset["provider"], "voice": preset["voice"]}
        )
        call.voice = str(body["voice"])
        hub.emit(call, "note", text=f"Voice changed to {preset['label'].split(' · ')[0]}.")
        hub.emit(call, "call", call=call.public())
        return {"ok": True}

    @private.get("/api/decisions")
    async def decisions(status: str = "pending"):
        items = hub.decisions.values() if status == "all" else hub.pending()
        return [d.public() for d in items]

    @private.post("/api/decisions/{decision_id}")
    async def answer(decision_id: str, body: dict):
        text = str(body.get("answer", "")).strip()
        if not text:
            raise HTTPException(400, "Empty answer")
        decision = hub.decisions.get(decision_id)
        if not decision:
            raise HTTPException(404, "No such decision")
        if decision.status != "pending":
            raise HTTPException(409, f"Already {decision.status}")
        hub.resolve(decision_id, text, str(body.get("via", "interface")))
        return decision.public()

    @private.websocket("/ws")
    async def ui_socket(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin and origin not in allowed_origins:
            await ws.close(code=1008)
            return
        await ws.accept()
        queue = hub.subscribe()
        try:
            await ws.send_text(json.dumps({**hub.snapshot(), "health": {**cfg.readiness(), "iterated": bridge.enabled}}))
            while True:
                event = await queue.get()
                if event.get("type") == "resync":
                    break
                await ws.send_text(json.dumps(event))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.unsubscribe(queue)
            try:
                await ws.close()
            except RuntimeError:
                pass

    return public, private, hub


async def start_tunnel(cfg: Config) -> asyncio.subprocess.Process | None:
    """Expose only the Twilio-facing port through ngrok and learn its public URL."""
    if not shutil.which("ngrok"):
        print("ngrok is not installed; set public_url in config.toml to place real calls.")
        return None
    process = await asyncio.create_subprocess_exec(
        "ngrok", "http", str(cfg.public_port), "--log", "stdout", "--log-format", "json",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    async with httpx.AsyncClient(timeout=3) as http:
        for _ in range(40):
            await asyncio.sleep(0.5)
            if process.returncode is not None:
                break
            try:
                tunnels = (await http.get("http://127.0.0.1:4040/api/tunnels")).json().get("tunnels", [])
            except (httpx.HTTPError, ValueError):
                continue
            for tunnel in tunnels:
                url = tunnel.get("public_url", "")
                if url.startswith("https://") and str(cfg.public_port) in tunnel.get("config", {}).get("addr", ""):
                    cfg.public_url = url
                    return process
    print("Could not start the ngrok tunnel. Real calls will not work until public_url is set.")
    return process if process.returncode is None else None


async def serve(tunnel: bool = True) -> None:
    cfg = load()
    for port in (cfg.public_port, cfg.private_port):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(
                    f"Port {port} is already in use. Stop whatever is using it, "
                    "or change public_port / private_port in config.toml."
                )
    public, private, _hub = build(cfg)
    process = None
    if tunnel and not cfg.public_url:
        process = await start_tunnel(cfg)
    print(f"Interface:  http://127.0.0.1:{cfg.private_port}")
    print(f"Public URL: {cfg.public_url or '(none, simulation only)'}")
    for key, value in cfg.readiness().items():
        if value is False:
            print(f"  not ready: {key}")
    servers = [
        uvicorn.Server(uvicorn.Config(public, host="127.0.0.1", port=cfg.public_port, log_level="warning")),
        uvicorn.Server(uvicorn.Config(private, host="127.0.0.1", port=cfg.private_port, log_level="warning")),
    ]
    try:
        await asyncio.gather(*(s.serve() for s in servers))
    finally:
        if process and process.returncode is None:
            process.terminate()
