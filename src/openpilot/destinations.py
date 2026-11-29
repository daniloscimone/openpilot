import ipaddress
import re
from collections.abc import Awaitable, Callable, Mapping
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import httpx

from .browser import origin

# Bootstrap URLs verified against the organizations' own websites. Authentication
# origins are separate from destinations that can be discovered by search.
KNOWN_SITES = {
    "netacad": "https://www.netacad.com/",
    "cisco networking academy": "https://www.netacad.com/",
    "github": "https://github.com/",
}
LOGIN_ORIGINS = {
    "netacad.com": frozenset({"netacad.com", "www.netacad.com", "auth.netacad.com"}),
    "www.netacad.com": frozenset({"netacad.com", "www.netacad.com", "auth.netacad.com"}),
}
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.I)


def explicit_url(value: str) -> str | None:
    address = value.strip().removesuffix(".").strip("<>")
    if not address or len(address) > 2048 or any(char.isspace() or char == "\\" for char in address):
        return None
    has_scheme = "://" in address
    try:
        parsed = urlsplit(address if has_scheme else "//" + address)
        host = parsed.hostname
        if not host or parsed.username is not None or parsed.password is not None:
            return None
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if host != "localhost" and ip is None and not DOMAIN.fullmatch(host.encode("idna").decode("ascii")):
            return None
        loopback = host == "localhost" or bool(ip and ip.is_loopback)
        result = address if has_scheme else ("http://" if loopback else "https://") + address
        origin(result)
        return result
    except (ValueError, UnicodeError, PermissionError):
        return None


def same_destination(actual: str, requested: str) -> bool:
    scheme, host, port = origin(actual)
    expected_scheme, expected_host, expected_port = origin(requested)
    if (scheme, host, port) == (expected_scheme, expected_host, expected_port):
        return True
    return bool(
        scheme == "https" and port == 443 and expected_port in (80, 443)
        and host and expected_host and "." in host
        and host.removeprefix("www.") == expected_host.removeprefix("www.")
    )


def verified_login_origin(actual: str, requested: str) -> bool:
    scheme, host, port = origin(actual)
    expected_scheme, expected_host, expected_port = origin(requested)
    if expected_host == "localhost" or expected_host in {"127.0.0.1", "::1"}:
        return (scheme, host, port) == (expected_scheme, expected_host, expected_port)
    return scheme == "https" and port == 443 and (
        same_destination(actual, requested) or host in LOGIN_ORIGINS.get(expected_host, ())
    )


class SearchLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.href: str | None = None
        self.title: list[str] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a" and "result__a" in (values.get("class") or "").split():
            self.href = values.get("href")
            self.title = []

    def handle_data(self, data):
        if self.href:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, "".join(self.title)))
            self.href = None


async def public_search(name: str) -> list[tuple[str, str]]:
    async with httpx.AsyncClient(timeout=8, trust_env=False, follow_redirects=False) as client:
        async with client.stream("GET", "https://html.duckduckgo.com/html/",
                                 params={"q": name + " official website"}) as response:
            if response.status_code != 200:
                raise RuntimeError(f"Web search returned HTTP {response.status_code}.")
            parser = SearchLinks()
            remaining = 240_000
            async for chunk in response.aiter_text():
                parser.feed(chunk[:remaining])
                remaining -= len(chunk)
                if remaining <= 0 or len(parser.links) >= 10:
                    break
    results = []
    for href, title in parser.links[:10]:
        parts = urlsplit(href)
        if parts.hostname == "duckduckgo.com" and parts.path == "/l/":
            href = parse_qs(parts.query).get("uddg", [""])[0]
        results.append((href, title))
    return results


Search = Callable[[str], Awaitable[list[tuple[str, str]]]]


class DestinationResolver:
    def __init__(self, bookmarks: Mapping[str, str], search: Search | None = None):
        self.bookmarks = {key.casefold(): value for key, value in bookmarks.items()}
        self.search = search

    async def resolve(self, name: str, *, recent: tuple[tuple[str, str], ...] = (),
                      login: bool = False) -> str:
        key = name.casefold().strip()
        known = explicit_url(name) or self.bookmarks.get(key) or KNOWN_SITES.get(key)
        if known:
            if url := explicit_url(known):
                return url
        matches = {url for title, url in recent if title.casefold() == key and explicit_url(url)}
        if len(matches) == 1:
            return matches.pop()
        if login or self.search is None:
            raise LookupError(f"Which website did you mean by “{name}”? Provide its address or use a bookmark.")

        def compact(value: str) -> str:
            return "".join(character for character in value.casefold() if character.isalnum())

        brand = compact(key)
        candidates = set()
        for address, title in await self.search(name):
            if (url := explicit_url(address)) is None:
                continue
            scheme, host, port = origin(url)
            if (scheme != "https" or port != 443 or not host or
                    re.fullmatch(r"[0-9.]+", host) or not DOMAIN.fullmatch(host)):
                continue
            base = host.removeprefix("www.")
            if (len(brand) >= 3 and compact(base.split(".")[0]) == brand
                    and compact(title).startswith(brand)):
                candidates.add(urlsplit(url)._replace(path="/", query="", fragment="").geturl())
        if len(candidates) == 1:
            return candidates.pop()
        raise LookupError(f"Which website did you mean by “{name}”? Search found no unique official candidate.")
