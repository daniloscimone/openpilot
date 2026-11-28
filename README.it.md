# openpilot.

<img src="assets/branding/github-banner.svg" alt="openpilot. Your computer. Your agent." width="880">

**Your computer. Your agent.**

openpilot. è un agente open source che osserva il contesto autorizzato e usa il computer per eseguire istruzioni in linguaggio naturale. Si usa nel terminale con OpenTUI. Una finestra separata si apre su richiesta per mostrare un’anteprima.

[English](README.md) · [Installazione](docs/INSTALL.md) · [Comandi](docs/COMMANDS.md) · [Permessi](docs/PERMISSIONS.md) · [Stato dei test](docs/PROGRESS.md)

![Schermata iniziale di OpenTUI](docs/images/tui.png)

Il codice è open source e i dati restano in locale per impostazione predefinita. L'app non richiede un account o un abbonamento. I provider cloud opzionali usano le tue chiavi e applicano le proprie tariffe.

## Stato

Questa è una versione di sviluppo. Il test end-to-end compila e invia il quiz locale di 20 domande in Chromium. Le risposte vengono dalla suite di test. Le verifiche con i modelli e il desktop fisico sono riportate in [Progress](docs/PROGRESS.md).

- **Hybrid** sceglie tra browser dedicato, desktop autorizzato e strumenti del workspace.
- **Browser** legge i controlli visibili, compila campi, trascina elementi e verifica il risultato.
- **Desktop** acquisisce una finestra o un monitor macOS e usa Apple Vision per leggere il testo. Mouse e tastiera richiedono il permesso di accessibilità e il focus sulla finestra autorizzata.
- **Coding** legge e modifica file autorizzati, mostra diff ed esegue i comandi Git e di test registrati.

La TUI offre una palette, un pannello del contesto, la cronologia e l’output dei processi. Può anche aprire una shell POSIX manuale separata.

## Motori locali

- **File e visione** · Allega immagini o documenti, ispeziona un’anteprima, confronta immagini normalizzate e passa i pixel a un modello visivo verificato. [Formati](docs/FILE_FORMATS.md)
- **Database** · Connetti un file SQLite o avvia il playground. Esamina lo schema, esegui query in sola lettura e leggi il piano. [Database](docs/DATABASES.md)
- **Modelli** · Configura più profili, scegli un criterio locale o cloud e assegna modelli diversi al ragionamento, alla visione e alla verifica. [Routing](docs/MODEL_ROUTER.md)
- **Interfaccia** · Pilot Core e i grafici usano gli eventi e i dati reali del worker. Le animazioni si possono disattivare. [Interfacce](docs/UI_ARCHITECTURE.md)

## Installazione

Usa Python 3.12 e Bun 1.4.5. L’installer da sorgente prepara un ambiente privato. [Profili di installazione](docs/INSTALLATION.md)

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer,preview,media]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
openpilot doctor
openpilot
```

## Primo utilizzo

Avvia la TUI con `pilot` e scrivi «Apri il browser» oppure «Visita example.org». Se devi accedere al sito, fallo a mano e usa `/browser tabs` per affidare all’agente la scheda desiderata. Chromium conserva il profilo sul computer. [Uso del browser](docs/COMPUTER_USE.md)

Avvia `openpilot local` oppure digita `/local` nella TUI. Su macOS 14 o successivo il menu può installare e avviare Ollama. Se Ollama è già in esecuzione, selezionalo. Scegli un modello installato o digita il nome di una famiglia, per esempio `qwen3.5`, per vedere le versioni disponibili. Dopo la tua conferma, il modello viene scaricato e attivato. [Modelli locali](docs/LOCAL_MODELS.md)

Per un provider cloud, usa `/provider <provider> <model>` nella TUI oppure aggiungi `--key` a `openpilot config`. La chiave resta nel portachiavi. Usa `/permissions cloud` per autorizzare l’invio del contesto. Nella CLI usa `--allow-cloud-context`.

Avvia il quiz in un altro terminale.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
openpilot run --mode browser --browser-url http://127.0.0.1:8000 \
  "Compila il quiz di esercitazione e prepara il riepilogo prima dell’invio."
```

Nella TUI usa `/browser http://127.0.0.1:8000` e invia l’istruzione con `Ctrl+Enter`. Apri la palette con `Ctrl+P`. Per leggere immagini con un modello compatibile, usa prima `/model test vision`.

Usa `/preview screen` per vedere una cattura autorizzata in una finestra o `/preview <allegato>` per aprire l’anteprima di un file allegato. Usa `/workspace` e `/mode coding` per lavorare sui file. La [guida ai comandi](docs/COMMANDS.md) descrive il terminale, i checkpoint e la ripresa delle sessioni.

## Permessi, dati e sviluppo

Il worker convalida ogni azione e chiede conferma per gli invii definitivi. Full Access richiede conferma esplicita e vale per la sessione. Usa `Ctrl+C` o `Cmd+Option+Shift+Esc` su macOS per interrompere l’agente. Dopo l’approvazione, i comandi di test usano i permessi del tuo utente.

Il programma salva la cronologia sul computer e mantiene gli screenshot solo durante l’uso. Consulta [Architettura](docs/ARCHITECTURE.md), [Sicurezza](docs/SECURITY.md), [Contribuire](CONTRIBUTING.md) e [Roadmap](docs/ROADMAP.md).

openpilot. usa [OpenTUI](https://github.com/anomalyco/opentui), [Playwright](https://github.com/microsoft/playwright), [PyAutoGUI](https://github.com/asweigart/pyautogui) e, se configurato, [Ollama](https://github.com/ollama/ollama). [Licenza Apache 2.0](LICENSE) · [Attribuzioni](THIRD_PARTY_NOTICES.md)
