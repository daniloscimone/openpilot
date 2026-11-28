import re

_TERMINAL_CONTROL = re.compile(
    r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\|$)|[PX^_].*?(?:\x1b\\|$)|\[[0-?]*[ -/]*[@-~]|.)",
    re.DOTALL,
)
_SECRET = re.compile(
    r"(?i)(bearer\s+)[^\s,;]+|"
    r"((?:[\w-]*(?:api[_-]?key|password|secret|token)[\w-]*)\s*[:=]\s*)[^\s,;]+|"
    r"\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]+)\b"
)
_INVISIBLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def safe_text(text: str, limit: int = 16000) -> str:
    clean = _INVISIBLE.sub("", _TERMINAL_CONTROL.sub("", text))
    return _SECRET.sub(lambda m: (m[1] or m[2] or "") + "[redacted]", clean)[:limit]
