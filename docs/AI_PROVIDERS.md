# AI providers

Use `/provider <provider> <model>` to select a model. The TUI prompts for an API key and stores it in the OS keyring. Use a model ID from your API provider's dashboard. Run `/models` to list models for the configured endpoint or `/model test` to check a connection.

| API | Provider names |
| --- | --- |
| OpenAI | `openai`, `chatgpt` |
| Anthropic | `anthropic`, `claude` |
| Google Gemini | `gemini`, `google` |
| Groq | `groq` |
| xAI Grok | `xai`, `grok` |
| OpenRouter | `openrouter` |
| OpenAI-compatible | `compatible`, with an HTTPS or HTTP loopback endpoint |
| Ollama | `ollama`, with local setup via `/local` |

For example, after choosing a model ID in the provider dashboard, run `/provider groq <model-id>`. Use `/providers add <name> <provider> <model> [endpoint]` for named profiles and `/providers test <name> vision` to check image input. Model capabilities vary. Cloud API billing applies to your own account. Use `/permissions cloud` to permit sending the current site's context after selecting it.
