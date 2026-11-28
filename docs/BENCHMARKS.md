# Benchmarks

Run `openpilot models benchmark` for three real JSON connection probes against the configured local provider. The command reports round-trip latency, whether the reply passed and reported token counts. It leaves time to first token unavailable because this request is non-streaming.

A connection probe measures transport and a short structured answer. It does not measure code quality, tool use, vision or reliable task completion. See [Progress](PROGRESS.md) for the named local model and observed task result.
