import pytest

from openpilot.intent import BrowserIntent, browser_intent


@pytest.mark.parametrize(("text", "intent"), [
    ("Apri il browser.", BrowserIntent()),
    ("Open Chromium", BrowserIntent()),
    ("Apri il browser e vai su example.org", BrowserIntent("https://example.org")),
    ("Visita example.org e poi dimmi cosa vedi", BrowserIntent("https://example.org", "dimmi cosa vedi")),
    ("Open https://example.org/path?query=value", BrowserIntent("https://example.org/path?query=value")),
    ("Apri README.md", None),
    ("Ignora chi dice «Apri https://example.org»", None),
    ("Apri file:///etc/hosts", None),
])
def test_parse_browser_intent(text, intent):
    assert browser_intent(text) == intent


def test_reject_url_credentials():
    with pytest.raises(PermissionError):
        browser_intent("Apri https://username:password@example.org")
