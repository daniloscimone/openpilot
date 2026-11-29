# openpilot.

**Your computer. Your agent.**

Scrivi una richiesta per aprire un sito, leggere una pagina o usare i controlli visibili. openpilot. funziona in OpenTUI e da riga di comando. Puoi usare i modelli Ollama già installati o collegare un provider API con una chiave tua.

[English](README.md) · [Release](https://github.com/daniloscimone/openpilot/releases) · [Risultati delle prove](docs/PROGRESS.md)

![Interfaccia di openpilot. nel terminale](docs/images/tui.png)

## Installazione

Servono Python 3.12 e Bun 1.4.5. Il checkout include il client OpenTUI. [Guida all’installazione](docs/INSTALL.md)

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
pilot --version
openpilot --version
pilot
```

## Modelli

Premi **Ctrl+O** e scegli **Locale** per riusare Ollama. `/model recommend` mostra i modelli compatibili con la memoria disponibile. `/model test TAG --vision` prova il testo e le immagini su dati sintetici. Con `/router local-only` le richieste ai modelli restano sul computer. Per usare un’API, inserisci l’ID del modello e la tua chiave. La selezione autorizza l’invio delle osservazioni della superficie scelta a quell’endpoint. [Modelli locali](docs/LOCAL_MODELS.md) · [Routing](docs/MODEL_ROUTER.md)

## Uso

- Scrivi `netacad.com` o «Apri NetAcad». «Apri NetAcad nella pagina di login» cerca l’accesso pubblico e ti lascia completare l’autenticazione.
- Prova «Apri example.org e dimmi cosa contiene». Con **Invio**, Auto sceglie la superficie. Porta la finestra in primo piano per una richiesta sul desktop o premi **Ctrl+D** per selezionare lo schermo.
- Chromium mantiene un profilo separato e mostra il puntatore virtuale sulle azioni. Su macOS, il terminale deve avere accesso a Registrazione schermo e Accessibilità. [Controllo del computer](docs/COMPUTER_USE.md)
- **Ctrl+C** interrompe. `/trace` mostra tentativi e recuperi, `/verify` imposta la profondità della revisione e `/resume` riprende una sessione browser incompleta sul sito originale. [Comandi](docs/COMMANDS.md)

```sh
openpilot run "Apri example.org e riassumi la pagina."
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Il quiz locale consente di provare i controlli. Per le domande con immagini scegli un modello con supporto visivo.

## Aggiornamenti e piattaforme

`openpilot update` verifica l’ultima versione pubblicata. Per aggiornare un’installazione da sorgente, sposta il checkout sul tag desiderato e reinstalla il pacchetto. Le installazioni POSIX gestite possono verificare il wheel prima di sostituire la versione attiva. [Installazione e aggiornamenti](docs/INSTALLATION.md)

Chromium e OpenTUI vengono provati su macOS e nella CI Linux. Il controllo desktop usa API macOS e richiede i permessi del sistema. La rilevazione hardware include anche Linux e Windows. Questa release è una preview. Alcuni siti, modelli o flussi di autenticazione possono bloccare una richiesta. [Architettura](docs/ARCHITECTURE.md) · [Sicurezza](SECURITY.md)
