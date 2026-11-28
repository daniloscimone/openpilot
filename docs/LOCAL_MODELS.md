# Local models

For Ollama, select an installed model with `openpilot models` and check it with `openpilot config --provider ollama --model MODEL --test`. Test vision separately. Use a loopback OpenAI-compatible endpoint for other runtimes. Each endpoint still needs its own capability check.

`openpilot models install qwen2.5:0.5b` previews the official registry's layer size and license references. Add `--apply` and type the model tag to authorize downloading to the Ollama runtime. `openpilot models remove MODEL --apply` requires the same confirmation for removal. The Ollama runtime manages storage and downloads. The app does not install the runtime itself in this phase.
