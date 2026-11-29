import type { CommandRegistry } from "./commands"
import type { Ipc } from "./ipc"

type Prompt = (title: string, body: string, next?: (value: string) => Promise<void>) => void
type Translate = (it: string, en: string) => string

interface LocalModel {
  model: string
  endpoint?: string
  loaded_bytes?: number
  size_bytes?: number
  reported_capabilities: string[]
  verified?: Record<string, boolean>
  fit?: string
  reason?: string
}
interface Catalog { models: LocalModel[]; offline: boolean }
interface Recommendations {
  recommended: LocalModel | null
  installed: LocalModel[]
  download_candidates?: { model: string; download_bytes_upper_bound: number }[]
  resources: { profile: string; inference_ram_budget_bytes: number | null }
}
interface Context {
  ipc: Ipc
  prompt: Prompt
  t: Translate
  choose: () => Promise<void>
  local: () => Promise<void>
  refresh: () => Promise<void>
}

function bytes(amount?: number | null) {
  return amount == null ? "—" : `${(amount / 1024 ** 3).toFixed(1)} GiB`
}

function listing(items: LocalModel[]) {
  return items.map(item => {
    const verified = Object.entries(item.verified ?? {}).map(([key, value]) => `${key}=${value ? "✓" : "×"}`)
    return [item.model, bytes(item.size_bytes), item.reported_capabilities.join(", "),
      verified.length ? `verified ${verified.join(" ")}` : "",
      item.loaded_bytes ? `loaded ${bytes(item.loaded_bytes)}` : "", item.fit, item.reason].filter(Boolean).join(" · ")
  }).join("\n")
}

export function registerModelCommands(registry: CommandRegistry, context: Context) {
  const { ipc, prompt, t, choose, local, refresh } = context
  async function show(title: string, method: string, params = {}) {
    prompt(title, JSON.stringify(await ipc.call(method, params), null, 2))
  }
  async function installed() {
    const data = await ipc.call<Catalog>("model.inventory")
    prompt(t("Modelli locali", "Local models"), [
      data.offline ? t("Catalogo offline", "Offline catalog") : "",
      listing(data.models) || t("Nessun modello Ollama rilevato.", "No Ollama models detected."),
    ].filter(Boolean).join("\n"))
  }
  async function recommend(args: string) {
    const [workload = "browser", family] = args.split(/\s+/).filter(Boolean)
    const data = await ipc.call<Recommendations>("model.recommend", { workload, family })
    prompt(t("Raccomandazioni locali", "Local recommendations"), [
      `${data.resources.profile} · ${bytes(data.resources.inference_ram_budget_bytes)} ${t("disponibili per l’inferenza", "available for inference")}`,
      data.recommended ? `${t("Consigliato", "Recommended")} · ${data.recommended.model}`
        : t("Nessun candidato adatto rilevato.", "No suitable candidate detected."),
      listing(data.installed),
      ...((data.download_candidates ?? []).map(item => `${item.model} · ${bytes(item.download_bytes_upper_bound)}`)),
    ].filter(Boolean).join("\n\n"))
  }
  async function changeModel(operation: string, model: string) {
    if (!model) throw new Error(t("Inserisci il tag del modello.", "Enter the model tag."))
    const plan = operation === "remove" ? null : await ipc.call<{
      source: string; download_bytes_upper_bound: number; free_disk_bytes: number
    }>("model.install.plan", { model })
    prompt(t("Conferma modello", "Confirm model"), [
      plan ? `${model} · ${plan.source} · ${bytes(plan.download_bytes_upper_bound)}\n${t("Spazio libero", "Free disk")} · ${bytes(plan.free_disk_bytes)}`
        : `${t("Rimuovi", "Remove")} ${model}`,
      t(`Digita ${model} per confermare.`, `Type ${model} to confirm.`),
    ].join("\n"), async confirm => {
      const result = await ipc.call(operation === "remove" ? "model.remove" : "model.install", { model, confirm })
      prompt(model, JSON.stringify(result, null, 2))
      await refresh()
    })
  }
  registry.register({ name: "model", category: "Models", description: t("Scegli o verifica un modello", "Select or test a model"),
    usage: "[inspect|test|capabilities|compatibility|recommend|benchmark|installed|auto]",
    async run(args) {
      const [operation, ...rest] = args.split(/\s+/).filter(Boolean)
      const model = rest.filter(part => part !== "--vision").join(" ")
      const vision = rest.includes("--vision")
      if (!operation) return choose()
      if (operation === "installed") return installed()
      if (operation === "recommend") return recommend(model)
      if (operation === "auto") return setRouter("automatic")
      if (["inspect", "capabilities"].includes(operation)) return show(t("Capacità", "Capabilities"), "model.inspect", { model })
      if (["compatibility", "test", "benchmark"].includes(operation)) {
        return show(t("Verifica modello", "Model test"), "model.benchmark", { model, vision,
          matrix: operation === "compatibility",
          repeats: operation === "benchmark" ? 3 : 1 })
      }
      if (operation === "verifier") return show(t("Modello di verifica", "Verification model"), "model.verifier", { model })
      if (operation === "vision") return show(t("Modello visivo", "Vision model"), "model.vision", { model })
      if (["install", "update", "remove"].includes(operation)) return changeModel(operation, model)
      if (operation === "compare") {
        const names = rest
        const data = await Promise.all(names.map(name => ipc.call<LocalModel>("model.inspect", { model: name })))
        return prompt(t("Confronto modelli", "Model comparison"), listing(data))
      }
      throw new Error(t("Sottocomando modello sconosciuto. Usa /help.", "Unknown model subcommand. Use /help."))
    },
  })
  async function setRouter(policy: string) {
    if (!policy) return show("Model Router", "routing.get")
    await show("Model Router", "routing.set", { routing_policy: policy === "auto" ? "automatic" : policy })
    await refresh()
  }
  registry.register({ name: "router", aliases: ["routing"], category: "Models", description: "Model Router", run: setRouter })
  registry.register({ name: "fallback", category: "Models", description: t("Politica di fallback", "Fallback policy"),
    async run() {
      const policy = await ipc.call<{ policy: string }>("routing.get")
      prompt("Fallback", `${policy.policy}\n` + t(
        "Formato nativo quando disponibile. JSON validato quando serve. /model vision TAG seleziona un modello visivo locale.",
        "Native output where available. Validated JSON when needed. /model vision TAG selects a local vision model.",
      ))
    },
  })
  registry.register({ name: "models", category: "Models", description: t("Inventario modelli", "Model inventory"), run: installed })
  registry.register({ name: "local", aliases: ["setup"], category: "Models", description: t("Configurazione locale", "Local setup"), run: local })
  registry.register({ name: "hardware", aliases: ["resources", "performance", "runtimes"], category: "Models",
    description: t("Hardware e risorse", "Hardware and resources"), run: () => show("Hardware", "hardware.get") })
  registry.register({ name: "profile", category: "Models", description: t("Profilo risorse", "Resource profile"),
    async run(profile) {
      if (!profile) return show(t("Profilo", "Profile"), "routing.get")
      await show(t("Profilo", "Profile"), "routing.set", { resource_profile: profile })
      await refresh()
    },
  })
  registry.register({ name: "benchmark", category: "Models", description: t("Misura un modello locale", "Benchmark a local model"),
    run: model => show("Benchmark", "model.benchmark", { model, repeats: 3 }) })
  registry.register({ name: "downloads", category: "Models", description: t("Download e runtime", "Downloads and runtimes"),
    aliases: ["download"], run: async () => {
      const status = await ipc.call<{ model_busy: boolean }>("agent.status")
      prompt(t("Download", "Downloads"), status.model_busy ? t("Operazione in corso · Ctrl+C interrompe.",
        "Operation active · Ctrl+C stops it.") : t("Nessuna operazione in corso. Usa /model install TAG.",
        "No operation active. Use /model install TAG."))
    } })
}
