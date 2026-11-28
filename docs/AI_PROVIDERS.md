# AI providers

Native request adapters cover Ollama, OpenAI, Anthropic and Gemini. OpenRouter uses the Chat Completions adapter. Compatible runtimes can use HTTPS or loopback HTTP with that adapter. Other authentication schemes, including Bedrock, Vertex AI and Azure-specific credentials, require dedicated adapters.

Use `/providers add <name> <provider> <model> [endpoint]` for named profiles and `/providers test <name> vision` for a vision probe. API secrets live in the OS keyring. When you use a cloud provider, its billing terms apply directly to your account.
