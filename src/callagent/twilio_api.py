"""Twilio: place the call, build the TwiML, check webhook signatures."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode
from xml.sax.saxutils import quoteattr

import httpx

from .config import Config
from .state import Call
from .voices import VOICES

API = "https://api.twilio.com/2010-04-01"


OWNER_IDENTITY = "owner"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def voice_token(cfg: Config, ttl: int = 3600) -> str:
    """A short-lived token that lets this Mac's browser register as a phone line Twilio can ring."""
    now = int(time.time())
    header = {"typ": "JWT", "alg": "HS256", "cty": "twilio-fpa;v=1"}
    payload = {
        "jti": f"{cfg.twilio_api_key_sid}-{now}",
        "iss": cfg.twilio_api_key_sid,
        "sub": cfg.twilio_account_sid,
        "iat": now,
        "exp": now + ttl,
        "grants": {"identity": OWNER_IDENTITY, "voice": {"incoming": {"allow": True}}},
    }
    signing = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." + _b64(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(cfg.twilio_api_key_secret.encode(), signing.encode(), hashlib.sha256).digest()
    return signing + "." + _b64(signature)


def takeover_twiml(cfg: Config, call: Call, for_owner: bool) -> str:
    """Both sides of a take over meet in a private, silent room.

    A plain <Dial><Client> plays a ringing tone to the other person while the Mac picks up.
    A conference with no hold music and no beeps makes the swap silent instead.
    """
    room = f"takeover-{call.id}"
    conference = f'<Conference beep="false" waitUrl="" startConferenceOnEnter="true" endConferenceOnExit="true">{room}</Conference>'
    if for_owner:
        return f"<Response><Dial>{conference}</Dial></Response>"
    action = quoteattr(f"{cfg.public_url}/twilio/afterdial/{call.token}")
    return f"<Response><Dial action={action}>{conference}</Dial></Response>"


async def _post(cfg: Config, path: str, data: list[tuple[str, str]]) -> httpx.Response:
    async with httpx.AsyncClient(timeout=20) as http:
        return await http.post(
            f"{API}/Accounts/{cfg.twilio_account_sid}/{path}",
            content=urlencode(data),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
        )


async def ring_owner_mac(cfg: Config, call: Call) -> str:
    """Ring the owner's Mac (already registered as a phone line) and drop it into the take over room."""
    response = await _post(cfg, "Calls.json", [
        ("To", f"client:{OWNER_IDENTITY}"),
        ("From", cfg.twilio_from_number),
        ("Twiml", takeover_twiml(cfg, call, for_owner=True)),
        ("Timeout", "20"),
        ("StatusCallback", f"{cfg.public_url}/twilio/ownerleg/{call.token}"),
        ("StatusCallbackEvent", "answered"),
        ("StatusCallbackEvent", "completed"),
    ])
    if response.status_code >= 400:
        try:
            detail = response.json().get("message")
        except ValueError:
            detail = response.text[:200]
        raise RuntimeError(f"Twilio could not ring this Mac: {detail}")
    return response.json()["sid"]


async def redirect_call(cfg: Config, sid: str, twiml: str) -> None:
    """Give a live call new instructions, wherever it currently is."""
    await _post(cfg, f"Calls/{sid}.json", [("Twiml", twiml)])


def relay_twiml(cfg: Config, call: Call, resume: bool = False) -> str:
    """TwiML that connects the call to our ConversationRelay WebSocket.

    resume=True puts the agent back on a call it left: no opening line, and the audio fork is
    already running.
    """
    host = cfg.public_url.split("://", 1)[-1]
    attrs = {
        "url": f"wss://{host}/relay/{call.token}",
        # No welcomeGreeting: the agent listens first, so it does not talk over a screener or a voicemail greeting.
        "dtmfDetection": "true",
        "interruptible": "any",
    }
    preset = VOICES.get(call.voice)
    if preset:
        attrs["ttsProvider"] = preset["provider"]
        attrs["voice"] = preset["voice"]
    else:
        if cfg.tts_provider:
            attrs["ttsProvider"] = cfg.tts_provider
        if cfg.voice:
            attrs["voice"] = cfg.voice
    rendered = " ".join(f"{k}={quoteattr(v)}" for k, v in attrs.items())
    action = quoteattr(f"{cfg.public_url}/twilio/action/{call.token}")
    fork = ""
    if cfg.live_audio_levels and not resume:
        # A one-way copy of both sides of the audio, used only to measure loudness.
        stream = quoteattr(f"wss://{host}/media/{call.token}")
        fork = f'<Start><Stream url={stream} track="both_tracks" /></Start>'
    return f"<Response>{fork}<Connect action={action}><ConversationRelay {rendered} /></Connect></Response>"


async def place_call(cfg: Config, call: Call) -> str:
    """Start the outbound call. Returns the Twilio call SID."""
    data = [
        ("To", call.to),
        ("From", cfg.twilio_from_number),
        ("Twiml", relay_twiml(cfg, call)),
        ("StatusCallback", f"{cfg.public_url}/twilio/status/{call.token}"),
        ("StatusCallbackMethod", "POST"),
    ]
    data += [("StatusCallbackEvent", e) for e in ("initiated", "ringing", "answered", "completed")]
    if cfg.voicemail_detection:
        # Runs alongside the conversation and reports once a machine's greeting has finished.
        data += [
            ("MachineDetection", "DetectMessageEnd"),
            ("AsyncAmd", "true"),
            ("AsyncAmdStatusCallback", f"{cfg.public_url}/twilio/amd/{call.token}"),
            ("AsyncAmdStatusCallbackMethod", "POST"),
        ]
    async with httpx.AsyncClient(timeout=20) as http:
        response = await http.post(
            f"{API}/Accounts/{cfg.twilio_account_sid}/Calls.json",
            # A list of pairs (StatusCallbackEvent repeats) must be form-encoded by hand:
            # httpx treats a bare list passed as data= as a byte stream.
            content=urlencode(data),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
        )
    if response.status_code >= 400:
        try:
            body = response.json()
            detail = f"{body.get('message')} (Twilio error {body.get('code')})"
        except ValueError:
            detail = response.text[:300]
        raise RuntimeError(f"Twilio refused the call: {detail}")
    return response.json()["sid"]


async def hang_up(cfg: Config, sid: str) -> None:
    async with httpx.AsyncClient(timeout=20) as http:
        await http.post(
            f"{API}/Accounts/{cfg.twilio_account_sid}/Calls/{sid}.json",
            data={"Status": "completed"},
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
        )


def signature_ok(auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    """Twilio signs each webhook: HMAC-SHA1 over the URL plus sorted form fields."""
    if not auth_token or not signature:
        return False
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature)
