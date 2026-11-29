import re
from dataclasses import dataclass

from .browser import origin

OPEN = re.compile(r"^(?:(?:per favore|please)[, ]+)?(?:apri|avvia|riapri|lancia|open|launch|reopen)\s+", re.I)
VISIT = re.compile(r"^(?:(?:per favore|please)[, ]+)?(?:vai\s+(?:su|a|all['’])|visita|go to|visit|navigate to)\s*", re.I)
BROWSER_NAME = r"(?:browser|chromium|(?:google\s+)?chrome)"
BROWSER = re.compile(r"^(?:(?:il|un|the|a)\s+)?" + BROWSER_NAME + r"\b", re.I)
DESTINATION = re.compile(r"^(?:https?://[^\s]+|(?:[a-z0-9-]+\.)+[a-z0-9-]+(?::\d+)?(?:[/?#][^\s]*)?)$", re.I)
FOLLOW_ON = re.compile(r"\s*,?\s+(?:e(?: poi)?|poi|and(?: then)?|then)\s+(.+)$", re.I | re.S)
FILE_SUFFIXES = (".md", ".txt", ".pdf", ".csv", ".json", ".py", ".js", ".ts", ".png", ".jpg", ".zip")
SITES = {
    "netacad": "https://www.netacad.com/",
    "netacad.com": "https://www.netacad.com/",
    "www.netacad.com": "https://www.netacad.com/",
    "cisco networking academy": "https://www.netacad.com/",
}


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
        target = target[browser.end():].lstrip(" ,").strip()
        if not target.strip(".!?"):
            return BrowserIntent()
        target = re.sub(r"^(?:e(?: poi)?|and(?: then)?|poi|then)\s+", "", target, flags=re.I)
        visit = VISIT.match(target)
        if visit:
            target = target[visit.end():].strip()
        else:
            target = re.sub(r"^(?:su|a|at|on|to)\s+", "", target, flags=re.I)
    site = re.match(r"^(?:il sito|la pagina|the site|the page)\s+", target, re.I)
    if site:
        target = target[site.end():]
    for name, url in SITES.items():
        if target.casefold().rstrip(" .?!") == name:
            return BrowserIntent(url)
        follow = FOLLOW_ON.fullmatch(target[len(name):])
        if target[:len(name)].casefold() == name and follow:
            return BrowserIntent(url, follow[1].strip())
    token = target.split(maxsplit=1)
    if not token:
        return None
    address = token[0].strip("<>").rstrip(".,;!")
    if not DESTINATION.fullmatch(address):
        if browser:
            return BrowserIntent(follow_on=target)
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


def task_site(objective: str) -> BrowserIntent | None:
    text = re.sub(
        r"^(?:usa|use)\s+(?:(?:il|the)\s+)?" + BROWSER_NAME
        + r"\s+(?:e|and|per|to)\s+(?:prendi (?:il )?controllo del mio (?:pc|computer) per\s+)?",
        "", objective.strip(), flags=re.I,
    )
    directed = re.fullmatch(
        r"(?:fai|fammi|farmi|completa|do|take|complete)\s+"
        r"(?:(?:tutti|all)\s+)?(?:(?:il|i|the|a|un)\s+)?"
        r"(?:test|quiz|esame(?: finale)?|exam)\s+(?:di|su|on|at)\s+(.+)", text, re.I,
    )
    if not directed:
        return None
    destination = browser_intent("Visita " + directed[1])
    return BrowserIntent(destination.url, objective) if destination and destination.url and not destination.follow_on else None
