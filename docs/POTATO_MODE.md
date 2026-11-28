# Potato profile

Use `/routing profile potato` to request a 3,072-token Ollama context and unload after requests. Keep one local model active at a time. The automatic resource profile caps the context on low free memory.

Prefer selective file reads and narrow objectives for small models. The hardware profile controls resource use. The evidence requirement for finishing a task stays the same. Read [Benchmarks](BENCHMARKS.md) for the measured probe and task outcomes.
