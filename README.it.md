# openpilot.

Scrivi un’attività e openpilot. usa Chromium o lo schermo principale del Mac. Legge l’interfaccia visibile, muove un puntatore virtuale, fa clic, scrive e verifica il risultato. Puoi scegliere un modello installato in Ollama o usare un’API con la tua chiave.

[English](README.md) · [Uso del browser e dello schermo](docs/COMPUTER_USE.md) · [Risultati dei test](docs/PROGRESS.md)

![Interfaccia terminale di openpilot. 0.2.0](docs/images/tui.png)

## Installazione

Servono Python 3.12 e Bun 1.4.5. Installa l’extra `browser` per Chromium. Su macOS aggiungi `computer` per controllare lo schermo.

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
pilot
```

## Primo utilizzo

1. Premi **Ctrl+O** e scegli **Locale** o **API**. Locale usa Ollama. Per lo schermo serve un modello che accetti immagini.
2. Scrivi «Apri NetAcad» e premi **Invio**. Se il sito richiede l’accesso, fallo a mano. Poi scrivi l’attività con la pagina aperta. Chromium conserva l’accesso nel profilo dedicato.
3. Per usare lo schermo principale del Mac, scrivi l’attività e inviala con **Ctrl+D**. Abilita Registrazione schermo e Accessibilità per il terminale nelle Impostazioni di Sistema.
4. Premi **Ctrl+C** per interrompere l’attività o **Ctrl+Q** per uscire.

L’attività parte appena la invii. Nel browser, openpilot. opera sul sito della richiesta. Se scegli l’API, quel provider riceve la richiesta e le osservazioni del browser o dello schermo. Le chiavi restano nel portachiavi e gli screenshot in memoria.

## Quiz di prova

In un altro terminale avvia il quiz locale.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Scrivi «Apri il browser su http://127.0.0.1:8000 e completa il quiz di esercitazione». Per le domande con immagini serve un modello con visione.

[Contribuire](CONTRIBUTING.md) · [Licenza Apache 2.0](LICENSE) · [Attribuzioni](THIRD_PARTY_NOTICES.md)
