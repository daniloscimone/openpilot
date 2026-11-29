# Local models

Run `openpilot local` from the checkout or enter `/local` in OpenTUI.

1. Choose the running Ollama server, start a detected executable, or install Ollama. The automatic install supports Apple Silicon and Intel on macOS 14 or later.
2. Choose an installed model, enter a full tag such as `qwen2.5:0.5b`, or enter a family such as `qwen3.5` for its online tags.
3. Confirm any download. The menu shows the size and source before installation. The worker checks chat support, saves the default model and switches routing to Local Only. Existing roles can still use their assigned local models.

The installer verifies the official Ollama archive against a pinned SHA-256 checksum. The managed runtime and its models are kept under the openpilot. data directory (`~/.config/openpilot` by default). The service listens on `127.0.0.1:11435` with Ollama cloud features disabled and stops when its owning worker exits. A running Ollama server on `127.0.0.1:11434` keeps its existing storage and lifecycle.

Use `/model test TAG` to check structured text output and `/model test TAG --vision` to check image input. After installation the managed runtime and weights can run offline. Select a loopback OpenAI-compatible endpoint for other local runtimes.

Use `/model recommend` for installed candidates. Run `openpilot models install TAG --confirm TAG` to authorize a download or `openpilot models remove TAG --confirm TAG` to authorize removal. [Model recommendations](MODEL_RECOMMENDATIONS.md)
