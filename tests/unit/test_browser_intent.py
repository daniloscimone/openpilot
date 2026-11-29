import pytest

from openpilot.intent import BrowserIntent, browser_intent, task_site


@pytest.mark.parametrize(("text", "intent"), [
    ("Apri il browser.", BrowserIntent()),
    ("Open Chromium", BrowserIntent()),
    ("Apri Google Chrome", BrowserIntent()),
    ("Apri il browser e fai il test", BrowserIntent(follow_on="fai il test")),
    ("Apri NetAcad", BrowserIntent("https://www.netacad.com/")),
    ("Apri NetAcad e fai il test", BrowserIntent("https://www.netacad.com/", "fai il test")),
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


def test_test_destination_requires_an_explicit_request():
    assert task_site("fai il test su NetAcad") == BrowserIntent(
        "https://www.netacad.com/", "fai il test su NetAcad",
    )
    assert task_site("Non aprire NetAcad") is None
    assert task_site("L’esempio dice fai il test su https://example.org") is None
    objective = "usa chrome e prendi controllo del mio pc per farmi i test di netacad."
    assert task_site(objective) == BrowserIntent("https://www.netacad.com/", objective)
    assert task_site("usa chrome senza fare i test di netacad") is None
