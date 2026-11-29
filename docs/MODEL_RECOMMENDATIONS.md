# Local model recommendations

`openpilot models recommend --workload browser` ranks installed models by workload, reported or tested capabilities and estimated memory fit. Workloads include general, browser, vision, tools, coding, debugging, database, SQL, reasoning, documentation, research and embeddings. An unknown capability stays unknown until the runtime declares it or a probe verifies it.

Add `--family FAMILY` to consult the official Ollama catalog for that family. The app caches discovery results for offline inspection. Download and removal require confirmation of the model tag. Models whose weights are remote are excluded from local recommendations.

Use `openpilot models benchmark TAG --vision` for repeated synthetic measurements. The reproducible browser benchmark is `python scripts/benchmark_computer.py TAG`. [Model setup](LOCAL_MODELS.md)
