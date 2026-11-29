# Model compatibility

Use `/model inspect TAG` for metadata reported by the runtime and `/model compatibility TAG` for a synthetic compatibility matrix. `/model test TAG --vision` adds an image test. The registry records declared and tested capabilities separately. Each probe measures its own response, tokens and duration when the runtime reports them.

The Ollama adapter starts with native structured output. A confirmed unsupported response can switch the adapter to native tool calls or compact prompted JSON. A malformed native tool response disables that format for the current request category during the provider session. Each action is validated again in Python before dispatch.

Browser context starts with visible text and controls. macOS can use OCR and Accessibility for supported operations. A compatible vision model can use a screenshot when the interface requires it. The model that plans and the model that interprets the screen can be selected separately. [Real test results](PROGRESS.md)
