import type { Ipc } from "./ipc"

const SYSTEM = "http://127.0.0.1:11434"
const MANAGED = "http://127.0.0.1:11435"
const suggestions = ["qwen2.5:0.5b", "qwen3.5:0.8b", "qwen3.5:2b", "llama3.2:3b", "gemma3:4b"]

type Translate = (italian: string, english: string) => string
type Prompt = (title: string, body: string, next?: (value: string) => Promise<void>) => void

export async function localSetup(ipc: Ipc, prompt: Prompt, message: (text: string) => void,
                                 refresh: () => Promise<void>, t: Translate) {
  const status = await ipc.call<{ external: string | null; managed: string | null; binary: boolean; can_install: boolean }>("local.status")
  const choices: { label: string; run: () => Promise<void> }[] = []
  if (status.external) {
    choices.push({ label: t("Usa Ollama già in esecuzione", "Use running Ollama"), run: () => models(SYSTEM) })
  } else if (status.binary) {
    choices.push({
      label: t("Avvia Ollama e usa i modelli di sistema", "Start Ollama and use system models"),
      run: async () => {
        await ipc.call("local.start", { endpoint: SYSTEM })
        await models(SYSTEM)
      },
    })
  }
  if (status.managed || status.binary) {
    choices.push({
      label: status.managed ? t("Usa il server di openpilot.", "Use the openpilot. server")
        : t("Avvia Ollama con i modelli di openpilot.", "Start Ollama with openpilot. models"),
      run: async () => {
        if (!status.managed) await ipc.call("local.start")
        await models(MANAGED)
      },
    })
  }
  if (status.can_install && !status.binary) {
    choices.push({ label: t("Installa Ollama", "Install Ollama"), run: setupRuntime })
  }
  if (!choices.length) {
    prompt(t("AI locale", "Local AI"),
      t("Avvia Ollama e torna alla scelta del modello.", "Start Ollama and reopen model selection."))
    return
  }
  const options = choices.map((choice, index) => `${index + 1}. ${choice.label}`).join("\n")
  prompt(t("AI locale", "Local AI"), `${options}\n\n${t("Digita il numero e premi Invio.", "Enter a number and press Enter.")}`, async value => {
    if (!value) return
    const choice = choices[Number(value) - 1]
    if (!choice) throw new Error(t("Scegli un numero dell’elenco.", "Choose a number from the list."))
    await choice.run()
  })

  async function setupRuntime() {
    const plan = await ipc.call<{ version: string; bytes: number; url: string; destination: string }>("local.install.plan")
    prompt(t("Installa Ollama", "Install Ollama"),
      `Ollama ${plan.version} · ${size(plan.bytes)}\n${plan.destination}\n${plan.url}\n\n${t("Digita SI per scaricare e avviare Ollama.", "Type YES to download and start Ollama.")}`,
      async answer => {
        if (!approved(answer)) return
        message(t("Download di Ollama in corso.", "Downloading Ollama."))
        await ipc.call("local.install", { version: plan.version })
        await models(MANAGED)
      })
  }

  async function models(endpoint: string) {
    const installed = await ipc.call<string[]>("local.models", { endpoint })
    const tags = [...new Set([...installed.slice(0, 7), ...suggestions])]
    chooseModel(endpoint, tags, installed)
  }

  function chooseModel(endpoint: string, tags: string[], installed: string[]) {
    const rows = tags.map((tag, index) =>
      `${index + 1}. ${tag}${installed.includes(tag) ? t("  ·  installato", "  ·  installed") : ""}`)
    prompt(t("Scegli il modello", "Choose a model"), [
      ...rows, "", t("Digita un numero, un tag completo o una famiglia (es. gemma3).",
        "Enter a number, a full tag or a family (e.g. gemma3)."),
    ].join("\n"), async value => {
      if (!value) return
      const tag = /^\d+$/.test(value) ? tags[Number(value) - 1] : value
      if (!tag) throw new Error(t("Scegli un numero dell’elenco.", "Choose a number from the list."))
      if (!tag.includes(":")) {
        const variants = await ipc.call<string[]>("local.catalog", { family: tag })
        chooseModel(endpoint, variants, installed)
      } else if (installed.includes(tag)) {
        await select(endpoint, tag)
      } else {
        const plan = await ipc.call<{ download_bytes_upper_bound: number; free_disk_bytes: number; license_url: string }>(
          "model.install.plan", { model: tag },
        )
        prompt(t("Scarica modello", "Download model"),
          `${tag} · ${size(plan.download_bytes_upper_bound)}\n${t("Spazio libero", "Free space")} ${size(plan.free_disk_bytes)}\n${plan.license_url}\n\n${t("Digita SI per scaricare e selezionare il modello.", "Type YES to download and select this model.")}`,
          async answer => {
            if (!approved(answer)) return
            message(t(`Download di ${tag} in corso.`, `Downloading ${tag}.`))
            await select(endpoint, tag, true)
          })
      }
    })
  }

  async function select(endpoint: string, tag: string, download = false) {
    await ipc.call(download ? "local.pull" : "local.select", { endpoint, model: tag, confirm: tag })
    await refresh()
    message(t(`Modello locale selezionato · ${tag}`, `Local model selected · ${tag}`))
  }
}

function size(bytes: number) {
  return bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.round(bytes / 1e6)} MB`
}

function approved(answer: string) {
  return ["SI", "SÌ", "YES"].includes(answer.toLocaleUpperCase())
}
