"""Play a voice in the browser, without a phone call.

Twilio has no way to sample a voice outside a live call, so previews go straight to the
voice maker. Only ElevenLabs is wired up; it needs ELEVENLABS_API_KEY in the environment.
A preview is studio quality. On a real call the same voice is squeezed through a phone line.
"""

from __future__ import annotations

import hashlib
import os

import httpx

from .config import ROOT
from .voices import VOICES

API = "https://api.elevenlabs.io/v1"
CACHE = ROOT / "calls" / "previews"
SAMPLE = (
    "Hi, this is an AI assistant calling on behalf of Alex. "
    "I had a quick question about his account. Do you have a moment?"
)


def api_key() -> str:
    for name in ("ELEVENLABS_API_KEY", "ELEVENLABS_API_KEY_API_KEY", "XI_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    return ""


class Previewer:
    def __init__(self) -> None:
        self.models: dict[str, str] = {}  # Twilio's short name ("v4") -> ElevenLabs model id
        self.loaded = False
        self.error = ""

    @property
    def enabled(self) -> bool:
        return bool(api_key())

    async def load(self) -> None:
        """Learn the account's model ids and add its voices to the list, once."""
        if self.loaded or not self.enabled:
            return
        self.loaded = True
        headers = {"xi-api-key": api_key()}
        try:
            async with httpx.AsyncClient(timeout=20, headers=headers) as http:
                models = (await http.get(f"{API}/models")).json()
                voices = (await http.get(f"{API}/voices")).json()
        except (httpx.HTTPError, ValueError) as exc:
            self.error = f"Could not reach ElevenLabs: {exc}"
            return
        if isinstance(models, list):
            for model in models:
                model_id = model.get("model_id", "")
                if model_id.startswith("eleven_"):
                    self.models[model_id.removeprefix("eleven_")] = model_id
        elif isinstance(models, dict):
            self.error = str(models.get("detail", models))[:200]
        known = {v["voice"].split("-")[0] for v in VOICES.values() if v["provider"] == "ElevenLabs"}
        for voice in voices.get("voices", []) if isinstance(voices, dict) else []:
            voice_id = voice.get("voice_id", "")
            if len(voice_id) != 20 or voice_id in known:
                continue
            labels = voice.get("labels") or {}
            traits = ", ".join(t for t in (labels.get("gender"), labels.get("accent"), labels.get("description")) if t)
            if f"el-{voice_id}" in VOICES:
                continue
            VOICES[f"el-{voice_id}"] = {
                "group": "Your ElevenLabs account",
                "label": f"ElevenLabs v4 · {voice.get('name', 'Unnamed')}" + (f" ({traits})" if traits else ""),
                "provider": "ElevenLabs",
                "voice": f"{voice_id}-v4",
            }

    def model_for(self, short: str) -> str:
        if short in self.models:
            return self.models[short]
        # Fall back to the newest model this account has, so a preview still plays.
        for candidate in ("v4", "v3", "multilingual_v2", "flash_v2_5", "turbo_v2_5"):
            if candidate in self.models:
                return self.models[candidate]
        return f"eleven_{short}"

    async def audio(self, voice_key: str, text: str = "") -> tuple[bytes, str]:
        """Returns (mp3 bytes, the model actually used)."""
        preset = VOICES.get(voice_key)
        if not preset:
            raise ValueError("Unknown voice.")
        if preset["provider"] != "ElevenLabs":
            raise ValueError(f"Previews only work for ElevenLabs voices so far, not {preset['provider']}.")
        if not self.enabled:
            raise ValueError("No ElevenLabs key. Save one with: av save elevenlabs --env ELEVENLABS_API_KEY")
        await self.load()
        voice_id, _, rest = preset["voice"].partition("-")
        short = rest.split("-")[0] if rest else "flash_v2"
        model = self.model_for(short)
        text = (text or SAMPLE).strip()[:400]
        CACHE.mkdir(parents=True, exist_ok=True)
        cached = CACHE / (hashlib.sha1(f"{voice_id}|{model}|{text}".encode()).hexdigest()[:20] + ".mp3")
        if cached.exists():
            return cached.read_bytes(), model
        async with httpx.AsyncClient(timeout=60) as http:
            response = await http.post(
                f"{API}/text-to-speech/{voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": api_key()},
                json={"text": text, "model_id": model},
            )
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
                message = detail.get("message") if isinstance(detail, dict) else str(detail)
            except ValueError:
                message = response.text[:200]
            raise ValueError(f"ElevenLabs said: {message}")
        cached.write_bytes(response.content)
        return response.content, model
