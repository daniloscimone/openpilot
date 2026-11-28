import re
from dataclasses import dataclass

from .browser import origin

OPEN = re.compile(r"^(?:(?:per favore|please)[, ]+)?(?:apri|avvia|riapri|lancia|open|launch|reopen)\s+", re.I)
VISIT = re.compile(r"^(?:(?:per favore|please)[, ]+)?(?:vai\s+(?:su|a|all['’])|visita|go to|visit|navigate to)\s*", re.I)
BROWSER = re.compile(r"^(?:(?:il|un|the|a)\s+)?(?:browser|chromium)\b", re.I)
DESTINATION = re.compile(r"^(?:https?://[^\s]+|(?:[a-z0-9-]+\.)+[a-z0-9-]+(?::\d+)?(?:[/?#][^\s]*)?)$", re.I)
FOLLOW_ON = re.compile(r"\s*,?\s+(?:e(?: poi)?|poi|and(?: then)?|then)\s+(.+)$", re.I | re.S)
FILE_SUFFIXES = (".md", ".txt", ".pdf", ".csv", ".json", ".py", ".js", ".ts", ".png", ".jpg", ".zip")


@dataclass(frozen=True)
class BrowserIntent:
    url: str | None = None
    follow_on: str = ""


def browser_intent(objective: str) -> BrowserIntent | None:
    text = objective.strip()
    visit_only = VISIT.match(text)
    command = OPEN.match(text) or visit_only
    if command is None:
        return None
    target = command.string[command.end():].strip()
    browser = BROWSER.match(target)
    if browser:
        target = target[browser.end():].strip()
        if not target.strip(".!?"):
            return BrowserIntent()
        target = re.sub(r"^(?:(?:e(?: poi)?|and(?: then)?)\s+)?", "", target, flags=re.I)
        visit = VISIT.match(target)
        if visit:
            target = target[visit.end():].strip()
        else:
            target = re.sub(r"^(?:su|a|at|on|to)\s+", "", target, flags=re.I)
    site = re.match(r"^(?:il sito|la pagina|the site|the page)\s+", target, re.I)
    if site:
        target = target[site.end():]
    token = target.split(maxsplit=1)
    if not token:
        return None
    address = token[0].strip("<>").rstrip(".,;!")
    if not DESTINATION.fullmatch(address):
        return None
    if not (browser or site or visit_only or "://" in address) and address.casefold().endswith(FILE_SUFFIXES):
        return None
    tail = target[len(token[0]):]
    next_step = FOLLOW_ON.fullmatch(tail)
    if tail.strip(" ?!.") and next_step is None:
        return None
    url = address if "://" in address else "https://" + address
    origin(url)
    return BrowserIntent(url, next_step[1].strip() if next_step else "")
