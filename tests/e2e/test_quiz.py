import asyncio
import functools
import http.server
import threading
from pathlib import Path

import pytest
from playwright.async_api import Error as PlaywrightError

from openpilot.browser import Browser
from openpilot.models import Action, ContextSnapshot, Decision, Expectation, Kind, Scope
from openpilot.permissions import Permissions


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def quiz_url():
    root = Path(__file__).parents[2] / "examples/practice_quiz"
    handler = functools.partial(QuietHandler, directory=str(root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/index.html"
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.mark.browser
async def test_practice_quiz_20_questions(quiz_url):
    browser = Browser(quiz_url, headless=True)
    try:
        await browser.start()
    except PlaywrightError as error:
        if "Executable doesn't exist" in str(error):
            pytest.skip("Playwright Chromium is unavailable")
        raise
    try:
        async def act(kind, name, *, text=None, destination=None, approved=False):
            snapshot = await browser.snapshot()
            target = next(element for element in snapshot["elements"] if element.name == name)
            dest = next((element for element in snapshot["elements"] if element.name == destination), None)
            action = Action(kind=kind, reason="Quiz fixture", text=text,
                            target={"element": target.ref},
                            destination={"element": dest.ref} if dest else None,
                            expected=Expectation(kind="changed"))
            context = ContextSnapshot(timestamp="now", fingerprint="stable", sources=("browser",), **snapshot)
            if name == "Invia definitivamente":
                assert Permissions(Scope()).decide(action, context, "browser") == Decision.ASK
            assert (await browser.execute(action, approved=approved)).ok
            return await browser.snapshot()

        assert "capitale del Portogallo" in (await browser.snapshot())["text"]
        await act(Kind.CLICK, "Lisbona")
        await act(Kind.CHECK, "2")
        await act(Kind.CHECK, "13")
        await act(Kind.CLICK, "Vero")
        observed = await act(Kind.TYPE_TEXT, "Risposta 4", text="termometro")
        assert any(entry.value == "termometro" for entry in observed["elements"])
        await act(Kind.TYPE_TEXT, "Risposta 5", text="84")
        await act(Kind.CLICK, "Avanti", approved=True)
        await act(Kind.SELECT, "Risposta 6", text="Portoghese")
        await act(Kind.CHECK, "Delfino")
        await act(Kind.CHECK, "Balena")
        await act(Kind.TYPE_TEXT, "Risposta 8", text="Celsius")
        await act(Kind.CLICK, "Martedì")
        await act(Kind.CLICK, "Triangolo")
        assert (await browser.screenshot()).startswith(b"\x89PNG")
        await act(Kind.CLICK, "Avanti", approved=True)
        observed = await act(Kind.DRAG, "Ferro", destination="Area di destinazione", approved=True)
        assert "Materiale spostato: Ferro" in observed["text"]
        observed = await act(Kind.DRAG, "2", destination="7", approved=True)
        assert "Ordine corrente: 2 → 7 → 9" in observed["text"]
        for unit, dimension in (("Secondo", "Tempo"), ("Metro", "Lunghezza"), ("Chilogrammo", "Massa")):
            await act(Kind.SELECT, unit, text=dimension)
        await act(Kind.TYPE_TEXT, "Risposta 14", text="250")
        await act(Kind.CLICK, "HTTPS")
        await act(Kind.CLICK, "Avanti", approved=True)
        await act(Kind.CLICK, "Falso")
        await act(Kind.CLICK, "B")
        await act(Kind.CHECK, "Pianoforte")
        await act(Kind.CHECK, "Organo")
        await act(Kind.SELECT, "Risposta 19", text="Somma divisa per il numero di valori")
        await act(Kind.TYPE_TEXT, "Risposta 20", text="evaporazione")
        observed = await act(Kind.CLICK, "Rivedi risposte", approved=True)
        assert "Riepilogo di 20 domande" in observed["text"]
        assert "Da completare" not in observed["text"]
        assert await browser.page.locator("#summary li").count() == 20
        observed = await act(Kind.CLICK, "Invia definitivamente", approved=True)
        assert "Esercitazione inviata" in observed["text"]
    finally:
        await asyncio.wait_for(browser.close(), 5)
