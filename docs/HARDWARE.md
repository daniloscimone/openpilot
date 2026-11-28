# Hardware

`openpilot hardware` reports the architecture, CPU, core count, memory, available disk, display server and local commands it can find. The macOS adapter estimates available memory from VM statistics. Linux reads `MemAvailable` when present. GPU backend availability is reported as unknown until a runtime can verify it.

Use `/routing profile potato` for a smaller Ollama context and model unloading, or `/routing profile auto` for the available-memory policy.
