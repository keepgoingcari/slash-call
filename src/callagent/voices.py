"""Voices the agent can speak with. Twilio does the speech; we only name the voice.

ElevenLabs IDs take the form VOICE_ID-MODEL. Twilio recommends the v4 model; without a
model suffix an en-US call falls back to the older, faster flash_v2, which sounds robotic.
"""

import json
from pathlib import Path

EXTRA_FILE = Path(__file__).resolve().parents[2] / "voices.json"


def load_extra() -> None:
    """Merge voices.json into the list. Edit that file to add voices; no restart needed."""
    try:
        extra = json.loads(EXTRA_FILE.read_text())
    except (OSError, ValueError):
        return
    for key, voice in extra.items():
        if isinstance(voice, dict) and {"label", "provider", "voice"} <= set(voice):
            VOICES[key] = voice


VOICES: dict[str, dict] = {
    "eleven-v4": {
        "label": "ElevenLabs v4 · Twilio's default voice, newest model",
        "provider": "ElevenLabs",
        "voice": "UgBBYS2sOqTuMpoF3BR0-v4",
    },
    "eleven-v4-alt": {
        "label": "ElevenLabs v4 · second voice (Twilio's example)",
        "provider": "ElevenLabs",
        "voice": "21m00Tcm4TlvDq8ikWAM-v4",
    },
    "google-charon": {"label": "Google Chirp 3 HD · Charon (male)", "provider": "Google", "voice": "en-US-Chirp3-HD-Charon"},
    "google-puck": {"label": "Google Chirp 3 HD · Puck (male)", "provider": "Google", "voice": "en-US-Chirp3-HD-Puck"},
    "google-aoede": {"label": "Google Chirp 3 HD · Aoede (female)", "provider": "Google", "voice": "en-US-Chirp3-HD-Aoede"},
    "google-kore": {"label": "Google Chirp 3 HD · Kore (female)", "provider": "Google", "voice": "en-US-Chirp3-HD-Kore"},
    "amazon-matthew": {"label": "Amazon Generative · Matthew (male)", "provider": "Amazon", "voice": "Matthew-Generative"},
    "amazon-ruth": {"label": "Amazon Generative · Ruth (female)", "provider": "Amazon", "voice": "Ruth-Generative"},
    "eleven-flash": {
        "label": "ElevenLabs flash · the first test call's voice",
        "provider": "ElevenLabs",
        "voice": "UgBBYS2sOqTuMpoF3BR0",
    },
}

load_extra()
