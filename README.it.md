# openpilot.

**Your computer. Your agent.**

Scrivi una richiesta per aprire un’app, navigare nel browser o lavorare in un progetto autorizzato. openpilot. è open source e funziona in OpenTUI o da riga di comando. Puoi usare i modelli Ollama installati o collegare un’API con una chiave tua.

[English](README.md) · [Release](https://github.com/daniloscimone/openpilot/releases) · [Risultati delle prove](docs/PROGRESS.md)

Versione sorgente: **0.4.5 in anteprima**. Le build pubblicate sono nella pagina [Release](https://github.com/daniloscimone/openpilot/releases).

![Interfaccia di openpilot. nel terminale (anteprima precedente)](docs/images/tui.png)

## Installazione

Con Python 3.12 installato, scarica e controlla l’installer gestito per macOS o Linux. Dalla versione 0.4.5 Bun viene preparato automaticamente:

```sh
curl -fsSL https://raw.githubusercontent.com/daniloscimone/openpilot/main/scripts/bootstrap.py -o openpilot-install.py
python3.12 openpilot-install.py --plan
python3.12 openpilot-install.py
```

Lo script seleziona una release numerica completa già pubblicata. I launcher npm e Homebrew sono predisposti nel sorgente, ma non ancora pubblicati. Le prove su sistemi puliti sono da completare. Vedi la [guida](docs/INSTALLATION.md).

### Installazione da sorgente

Esegui l’installer dalla cartella clonata. Riutilizza Python 3.12 e Bun 1.4.5 quando sono disponibili; altrimenti li prepara automaticamente con download verificati. Installa le dipendenze in un ambiente privato e registra il comando utente `pilot`. Il profilo predefinito `full` include Chromium con Playwright. Usa `--profile native` per il controllo nativo macOS senza il browser di test, oppure `--profile lightweight` per il core.

**macOS / Linux**

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
./install
./start
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
.\install.cmd
.\start.cmd
```

Terminata l’installazione, puoi usare `pilot` o `pilot --version` da qualsiasi cartella. Apri un nuovo terminale se il PATH è stato aggiornato. Usa `./uninstall` o `.\uninstall.cmd` per rimuovere l’ambiente e il comando di sua proprietà. Con `--plan` visualizzi il piano, con `--yes` confermi la rimozione senza interazione e con `--no-command` installi solo nella cartella clonata. Usa lo stesso `--profile NOME` per installazione, avvio e rimozione. `./start --version` (Windows: `.\start.cmd --version`) verifica la versione installata. Dopo aver scaricato una nuova versione del sorgente, esegui di nuovo l'installer prima dell'avvio. Gli script non sostituiscono l'installazione globale e non eliminano configurazioni, credenziali o modelli. Il controllo nativo del desktop su Windows e Linux è ancora incompleto. [Guida all’installazione](docs/INSTALLATION.md)

## Modelli

Premi **Ctrl+O** e scegli **Locale** per riusare i modelli Ollama installati. `/model recommend` ordina i modelli in base alla memoria disponibile. Con `/router local-only` l’inferenza resta sul computer. La selezione di un modello API autorizza l’invio delle osservazioni della superficie scelta a quell’endpoint. La chiave resta nel portachiavi del sistema. [Modelli locali](docs/LOCAL_MODELS.md) · [Routing](docs/MODEL_ROUTER.md)

## Uso

- Prova «Apri Safari e visita GitHub» o «Apri TextEdit». Un indirizzo web si apre nel browser scelto da Auto. `/browser safari` salva la preferenza. [Selezione del browser](docs/BROWSERS.md)
- Su macOS, con `/permissions full` openpilot può riutilizzare una finestra del browser visibile e identificata senza ambiguità. Se ci sono più finestre, usa `/windows use ID`; **Ctrl+D** seleziona lo schermo. Il launcher richiede Registrazione schermo e Accessibilità in Impostazioni di Sistema. [Controllo del computer](docs/COMPUTER_USE.md)
- Usa `/browser testing` per le attività strutturate con Playwright. Chromium mantiene un profilo separato. Completa l’accesso in prima persona e usa `/resume` sul sito di partenza.
- Usa `/workspace PATH` e `/engineer ATTIVITÀ` per lavorare su un progetto. **Ctrl+C** interrompe, **Ctrl+P** apre i comandi e Freccia su richiama le richieste già inviate. [Comandi](docs/COMMANDS.md)

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Il quiz locale consente di provare i controlli. Le domande con immagini richiedono un modello visivo.

L’indicatore di attività occupa una riga e segue lo stato reale della task. `/animations off` disattiva il movimento.

## Aggiornamenti e piattaforme

`pilot update --check` consulta le release ufficiali, `pilot repair` mostra il piano di riparazione e `pilot uninstall` elenca i file del programma prima di rimuoverli. Le installazioni POSIX gestite possono verificare e attivare una release compatibile. [Aggiornamenti](docs/UPDATES.md) · [Disinstallazione](docs/UNINSTALLATION.md)

Il software è in anteprima. I risultati delle prove indicano quali applicazioni e piattaforme sono state verificate. [Prove](docs/PROGRESS.md) · [Pubblicazione](docs/RELEASING.md) · [Sicurezza](SECURITY.md)
