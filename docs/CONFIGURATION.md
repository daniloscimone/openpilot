# Configuration

OpenPilot stores preferences in `settings.json` in `~/.config/openpilot`. Set `OPENPILOT_HOME` to use a different private data directory. Select operational scope per frontend session. API keys live in the operating system keyring, keyed by provider and endpoint.

| Provider | Adapter |
| --- | --- |
| Ollama | Native `/api/tags` and `/api/chat` |
| OpenAI, OpenRouter, compatible servers | Chat Completions and model list |
| Anthropic | Messages and model list |
| Gemini | GenerateContent and model list |

Set a custom endpoint on the provider form or via `openpilot config --endpoint`. HTTPS is required outside loopback. `openpilot config --vision --provider ... --model ...` sets a second provider or model. Test it with `openpilot config --vision --test --image`. The worker tracks reported input and output usage and applies action and duration budgets. Costs are unavailable unless a provider reports a usable amount.

Ollama lists `qwen3-vl:2b` as a 1.9 GB Apache-2.0 model and requires at least Ollama 0.12.7. Runtime memory also depends on the context window and image size. UI-TARS 1.5 7B has Apache-2.0 weights and a model-specific GUI action format. OpenPilot has no native UI-TARS action decoder. Verify endpoint and response compatibility before configuring it. [Ollama Qwen3-VL](https://ollama.com/library/qwen3-vl:2b) · [UI-TARS model card](https://huggingface.co/ByteDance-Seed/UI-TARS-1.5-7B)
