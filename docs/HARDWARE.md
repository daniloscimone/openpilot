# Hardware

Run `openpilot hardware` or `/hardware` to inspect the host and calculated resource policy. The macOS probe reads CPU and unified memory details. Linux reads available memory from `/proc`. Windows uses CIM when available. The probes can show acceleration indicators. A reported driver or backend is distinct from memory or acceleration observed during an Ollama run.

Recommendations use available memory, free disk, the model metadata and the requested workload. The policy reserves resources for the OS and other applications. An estimated fit can change with output length, context or other processes.

Use `/profile auto` for the default selection or choose `potato`, `lite`, `balanced`, `performance`, `workstation` or `custom`. [Potato mode](POTATO_MODE.md) · [Recommendations](MODEL_RECOMMENDATIONS.md)
