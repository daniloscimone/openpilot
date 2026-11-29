# Commands

| Command | Action |
| --- | --- |
| `pilot`, `openpilot` | Launch the same OpenTUI installation. |
| `openpilot run "Open example.org"` | Send a task from the CLI. Add `--surface browser\|screen\|auto` to set the surface. |
| `openpilot doctor`, `openpilot hardware` | Inspect the installed runtime and hardware. |
| `openpilot models list` | List local Ollama models. |
| `openpilot models recommend --workload vision` | Rank installed models for the specified workload. |
| `openpilot models test TAG --vision` | Probe a model with synthetic text and an image. |
| `openpilot update` | Check for a published version. |

Press **Ctrl+P** for commands, **Ctrl+O** for models, **Ctrl+D** to send a screen task, **Ctrl+C** to stop, and **Ctrl+Q** to exit.

| OpenTUI | Action |
| --- | --- |
| `/auto`, `/browser`, `/screen` | Set the surface. Add a request to run it there once. |
| `/context`, `/status`, `/doctor` | Inspect the surface, task state or runtime. |
| `/trace [SESSION]` | Show the local operational trace. Also `/activity`, `/timeline`, `/progress`, `/logs`, `/debug`, `/recap`, `/review`. |
| `/recheck` | Check whether the last verified evidence remains on the current document. |
| `/verify auto\|fast\|balanced\|thorough` | Select review depth. Without an argument, show the active profile. |
| `/verbose off\|normal\|detailed` | Set the amount of operational detail shown in chat. |
| `/sessions`, `/resume [SESSION]`, `/retry [SESSION]` | List or resume incomplete browser work after reopening its site. |
| `/stop`, `/exit` | Cancel live work or exit. |
| `/model`, `/models`, `/local` | Choose a model, inspect the inventory, or configure Ollama. |
| `/model test [TAG] [--vision]`, `/model compatibility TAG` | Run compatibility probes. |
| `/model recommend [WORKLOAD] [FAMILY]`, `/model compare TAG TAG` | Recommend or compare models. |
| `/model vision TAG`, `/model verifier TAG` | Use an installed local model for vision or review. |
| `/model install TAG`, `/model update TAG`, `/model remove TAG` | Manage weights after explicit confirmation. |
| `/router`, `/fallback`, `/profile`, `/hardware` | Inspect or set routing and resource policy. |
| `/web on` | Allow a public search for unresolved site names. |

Fast retains scope, target and outcome checks. Balanced adds semantic review before material actions. Thorough reviews more actions. Auto reviews material actions plus mutations after a recovery.
