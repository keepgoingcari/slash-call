"""Configuration. Nothing here is secret; secrets come from the environment."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(os.environ.get("CALLAGENT_CONFIG", ROOT / "config.toml"))
CALLS_DIR = ROOT / "calls"
SETTINGS_PATH = ROOT / "settings.json"  # written by the Settings screen; overrides config.toml

MODELS = {
    "claude-opus-5-5": "Opus 5.5 · best judgment",
    "claude-sonnet-5-5": "Sonnet 5.5 · balanced",
    "claude-haiku-5-5": "Haiku 5.5 · fastest replies, cheapest",
}
# Settings the interface may change, with the type each must have.
EDITABLE = {
    "owner_name": str, "owner_phone": str, "default_voice": str, "model": str, "effort": str,
    "greeting_template": str, "standing_facts": list, "standing_ask_first": list,
    "decision_timeout": int, "takeover_default": str, "live_audio_levels": bool,
    "auto_listen": bool, "voicemail_detection": bool,
}


@dataclass
class Config:
    owner_name: str = "the owner"
    owner_phone: str = ""
    twilio_account_sid: str = ""
    twilio_from_number: str = ""
    twilio_api_key_sid: str = ""  # SK..., for joining a call from the Mac
    public_url: str = ""
    public_port: int = 47610
    private_port: int = 47611
    model: str = "claude-opus-5-5"
    effort: str = "low"
    default_voice: str = "eleven-v4"
    live_audio_levels: bool = True  # fork call audio to draw the sound wave (about $0.004/min)
    tts_provider: str = ""
    voice: str = ""
    greeting_template: str = "Hi {name}, this is an AI assistant calling on behalf of {owner}."
    standing_facts: list = field(default_factory=list)  # the agent may share these on every call
    standing_ask_first: list = field(default_factory=list)  # checked with the owner on every call
    decision_timeout: int = 180  # seconds to wait for an answer before the agent moves on
    takeover_default: str = "mac"  # "mac" or "phone"
    auto_listen: bool = True  # play the call through the Mac as soon as it is live
    voicemail_detection: bool = True  # Twilio answering machine detection, a fraction of a cent per call

    @property
    def twilio_auth_token(self) -> str:
        # AgentVault may expose the secret under a derived name, so accept a few.
        for name in ("TWILIO_AUTH_TOKEN", "CALL_AGENT_AUTH_TOKEN_TWILIO_API_KEY", "TWILIO_API_KEY", "TWILIO_AUTH_TOKEN_API_KEY"):
            if os.environ.get(name):
                return os.environ[name]
        return ""

    @property
    def twilio_api_key_secret(self) -> str:
        for name in ("TWILIO_API_KEY_SECRET", "TWILIO_API_KEY_SECRET_API_KEY"):
            if os.environ.get(name):
                return os.environ[name]
        return ""

    @property
    def voice_client_ready(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_api_key_sid and self.twilio_api_key_secret)

    @property
    def has_anthropic(self) -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))

    @property
    def twilio_ready(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_from_number and self.twilio_auth_token)

    def readiness(self) -> dict:
        return {
            "anthropic_key": self.has_anthropic,
            "twilio_account": bool(self.twilio_account_sid and self.twilio_from_number),
            "twilio_token": bool(self.twilio_auth_token),
            "public_url": self.public_url,
            "owner_phone": bool(self.owner_phone),
            "voice_client": self.voice_client_ready,
            "owner_name": self.owner_name,
            "takeover_default": self.takeover_default,
            "auto_listen": self.auto_listen,
            "model": self.model,
        }


def load() -> Config:
    cfg = Config()
    if CONFIG_PATH.exists():
        data = tomllib.loads(CONFIG_PATH.read_text())
        for key, value in data.items():
            if hasattr(cfg, key) and not isinstance(getattr(type(cfg), key, None), property):
                setattr(cfg, key, value)
    try:
        overrides = json.loads(SETTINGS_PATH.read_text())
    except (OSError, ValueError):
        overrides = {}
    for key, value in overrides.items():
        if key in EDITABLE and isinstance(value, EDITABLE[key]):
            setattr(cfg, key, value)
    cfg.public_url = cfg.public_url.rstrip("/")
    return cfg


def settings(cfg: Config) -> dict:
    return {key: getattr(cfg, key) for key in EDITABLE}


def apply_settings(cfg: Config, changes: dict) -> dict:
    """Validate, apply to the running config and save. Returns the new settings."""
    clean: dict = {}
    for key, value in changes.items():
        if key not in EDITABLE:
            continue
        kind = EDITABLE[key]
        if kind is list:
            value = [str(v).strip() for v in (value if isinstance(value, list) else str(value).splitlines()) if str(v).strip()]
        elif kind is int:
            value = int(value)
        elif kind is bool:
            value = bool(value)
        else:
            value = str(value).strip()
        clean[key] = value
    if "model" in clean and clean["model"] not in MODELS:
        raise ValueError("Unknown model.")
    if "effort" in clean and clean["effort"] not in ("low", "medium", "high"):
        raise ValueError("Effort must be low, medium or high.")
    if "takeover_default" in clean and clean["takeover_default"] not in ("mac", "phone"):
        raise ValueError("Take over must default to mac or phone.")
    if "decision_timeout" in clean and not 20 <= clean["decision_timeout"] <= 900:
        raise ValueError("Decision wait must be between 20 and 900 seconds.")
    if clean.get("owner_phone"):
        clean["owner_phone"] = normalize_number(clean["owner_phone"])
    if "owner_name" in clean and not clean["owner_name"]:
        raise ValueError("Your name cannot be empty.")
    if "greeting_template" in clean and "AI" not in clean["greeting_template"]:
        raise ValueError("The opening line has to say the caller is an AI assistant.")
    for key, value in clean.items():
        setattr(cfg, key, value)
    saved = settings(cfg)
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(saved, indent=1))
    tmp.rename(SETTINGS_PATH)
    return saved


def normalize_number(raw: str) -> str:
    """Turn '415-555-0134' into '+14155550134'. US default when no country code."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if raw.strip().startswith("+"):
        return "+" + digits
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    raise ValueError(f"Can't read {raw!r} as a phone number")
