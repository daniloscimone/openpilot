import json
import os
import tempfile
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from .models import Model

DEFAULT_ENDPOINTS = {
    "ollama": "http://127.0.0.1:11434",
    "openai": "https://api.openai.com/v1",
    "compatible": "",
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "xai": "https://api.x.ai/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}
PROVIDER_ALIASES = {"chatgpt": "openai", "claude": "anthropic", "grok": "xai", "google": "gemini"}


class ProviderConfig(Model):
    provider: Literal["ollama", "openai", "compatible", "openrouter", "anthropic", "gemini", "groq", "xai"] = "ollama"
    model: str = Field(default="", max_length=160, pattern=r"^[\w./:@-]*$")
    endpoint: str = Field(default="", max_length=500)
    temperature: float = Field(default=0.1, ge=0, le=2)
    max_tokens: int = Field(default=2400, ge=256, le=32768)
    timeout: float = Field(default=45, ge=1, le=180)
    vision_verified: bool = False
    credential_profile: str = Field(default="", max_length=31, pattern=r"^[a-z0-9-]*$")

    @field_validator("provider", mode="before")
    @classmethod
    def provider_alias(cls, value):
        if isinstance(value, str):
            name = value.strip().casefold()
            return PROVIDER_ALIASES.get(name, name)
        return value

    @property
    def base_url(self) -> str:
        return (self.endpoint or DEFAULT_ENDPOINTS[self.provider]).rstrip("/")

    @property
    def local(self) -> bool:
        return urlsplit(self.base_url).hostname in {"127.0.0.1", "::1", "localhost"}

    @model_validator(mode="after")
    def endpoint_valid(self):
        url = urlsplit(self.base_url)
        if not self.base_url and self.provider == "compatible":
            return self
        if (
            not url.hostname or url.username or url.password or url.query or url.fragment
            or (url.scheme != "https" and not (url.scheme == "http" and self.local))
        ):
            raise ValueError("Use HTTPS or an HTTP loopback provider endpoint.")
        return self


class Settings(Model):
    reasoning: ProviderConfig = Field(default_factory=ProviderConfig)
    computer_api: str | None = None
    computer_surface: Literal["auto", "browser", "screen"] = "auto"
    browser_preference: str = Field(default="auto", min_length=1, max_length=160, pattern=r"^[\w.-]+$")
    web_search: bool = False
    ollama_autostart: bool = False
    update_channel: Literal["stable", "beta", "nightly"] = "stable"
    update_checks: bool = False
    automatic_updates: bool = False
    offline: bool = False
    persistent_history: bool = False
    history_limit: int = Field(default=100, ge=1, le=1000)
    bookmarks: dict[str, str] = Field(default_factory=dict, max_length=100)
    vision: ProviderConfig | None = None
    provider_profiles: dict[str, ProviderConfig] = Field(default_factory=dict, max_length=16)
    model_roles: dict[str, str] = Field(default_factory=dict, max_length=5)
    routing_policy: Literal["manual", "automatic", "local-only", "local-first", "cloud-only"] = "manual"
    resource_profile: Literal["auto", "potato", "lite", "balanced", "performance", "workstation", "custom"] = "auto"
    language: Literal["it", "en"] = "it"
    theme: Literal["system", "dark", "light", "contrast"] = "dark"
    animations: Literal["minimal", "balanced", "cinematic", "off"] = "balanced"
    reduced_motion: bool = False
    startup_animation: bool = True
    pilot_core: bool = True
    motion_speed: float = Field(default=1, ge=0.25, le=2)
    native_pointer: bool = False
    terminal_fps: int = Field(default=20, ge=1, le=30)
    dashboard_animation: bool = True
    max_actions: int = Field(default=100, ge=1, le=300)
    max_duration: float = Field(default=900, ge=5, le=3600)
    max_retries: int = Field(default=3, ge=1, le=5)
    max_tokens: int = Field(default=100_000, ge=256, le=2_000_000)
    emergency_modifiers: Literal["cmd-alt-shift", "ctrl-alt-shift"] = "cmd-alt-shift"
    verification: Literal["auto", "fast", "balanced", "thorough"] = "balanced"
    verbose: Literal["off", "normal", "detailed"] = "normal"
    activity_logging: bool = True
    screen_context: bool = True
    confirm_before_submit: Literal[True] = True
    telemetry: Literal[False] = False
    store_screenshots: Literal[False] = False


def home() -> Path:
    path = Path(os.environ.get("OPENPILOT_HOME", Path.home() / ".config" / "openpilot"))
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def load_settings() -> Settings:
    path = home() / "settings.json"
    return Settings.model_validate_json(path.read_bytes()) if path.exists() else Settings()


def save_settings(settings: Settings) -> None:
    root = home()
    with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as handle:
        temp = Path(handle.name)
        json.dump(settings.model_dump(mode="json"), handle, indent=2)
    try:
        temp.replace(root / "settings.json")
    finally:
        temp.unlink(missing_ok=True)
