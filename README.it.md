# openpilot.

Scrivi un’attività e openpilot. usa Chromium o lo schermo principale del Mac. Legge l’interfaccia visibile, muove un puntatore virtuale, fa clic, scrive e verifica il risultato. Puoi usare un modello che hai già in Ollama o collegare un modello tramite API con la tua chiave.

[English](README.md) · [Release](https://github.com/daniloscimone/openpilot/releases) · [Uso del browser e dello schermo](docs/COMPUTER_USE.md) · [Risultati dei test](docs/PROGRESS.md)

![Interfaccia terminale di openpilot. 0.2.0](docs/images/tui.png)

## Installazione

Servono Python 3.12 e Bun 1.4.5. L’extra `browser` serve per Chromium. Su macOS, `computer` aggiunge il controllo dello schermo.

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
./.venv/bin/pilot --version
./.venv/bin/pilot
```

Se `pilot --version` mostra ancora 0.1.x, controlla quale eseguibile usa il terminale con `command -v pilot`. I comandi qui sopra avviano la copia di questo checkout. Un launcher installato a parte usa la propria copia.

## Scegli il modello

Premi **Ctrl+O** e scegli **Locale** per usare Ollama. Se è già in esecuzione, seleziona quel server e uno dei suoi modelli installati. Scegli **API** per indicare il provider, inserire l’ID del modello e salvare la chiave. Per un servizio compatibile con OpenAI serve anche l’URL base.

Con Ollama le osservazioni restano sul computer. Se scegli un’API remota, openpilot. invia la richiesta e le osservazioni del browser o dello schermo al servizio selezionato. Le chiavi API restano nel portachiavi di sistema e gli screenshot in memoria.

## Invia un’attività

| Tasto | Azione |
| --- | --- |
| **Invio** | Esegue l’attività in Chromium |
| **Ctrl+D** | Esegue l’attività sullo schermo principale del Mac |
| **Ctrl+O** | Sceglie il modello |
| **Ctrl+C** | Interrompe l’attività |
| **Ctrl+Q** | Chiude openpilot. |

### Browser

Scrivi «Apri NetAcad» o «Visita example.org». Puoi aprire un sito anche prima di scegliere il modello. Se serve l’accesso, fallo a mano. Chromium usa un profilo dedicato e può conservare la sessione.

Con la pagina aperta, descrivi l’attività. Puoi anche scrivere l’URL e l’attività nello stesso messaggio. openpilot. parte quando premi **Invio**, opera sul sito della richiesta e mostra un anello nel punto in cui agisce il puntatore.

### Schermo del Mac

Rendi visibile l’app sullo schermo principale. Scegli un modello che accetti immagini e abilita **Registrazione schermo** e **Accessibilità** per il terminale che avvia openpilot. nelle Impostazioni di Sistema. Scrivi, per esempio, «Scorri il documento aperto verso il basso» e premi **Ctrl+D**.

## Quiz di prova

In un altro terminale avvia il quiz locale.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Scrivi «Apri il browser su http://127.0.0.1:8000 e completa il quiz di esercitazione». Per le domande con immagini serve un modello con visione. La capacità di rispondere, usare i controlli e finire il quiz dipende dal modello scelto.

```sh
./.venv/bin/openpilot run "Apri il browser su http://127.0.0.1:8000 e completa il quiz di esercitazione"
```

## Come funziona

OpenTUI invia l’attività a un processo Python via JSON-RPC locale. Il processo osserva la pagina o lo schermo, chiede al modello la prossima azione, la valida e la esegue tramite Playwright o macOS. Poi osserva il risultato. [Protocollo locale](packages/protocol/README.md)

[Contribuire](CONTRIBUTING.md) · [Licenza Apache 2.0](LICENSE) · [Attribuzioni](THIRD_PARTY_NOTICES.md)
