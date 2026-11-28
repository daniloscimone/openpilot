# Programmatic access

Launch `python -m openpilot.ipc` as a child and exchange versioned, newline-delimited JSON-RPC on its pipes. The public protocol and envelope schema live under [packages/protocol](../packages/protocol/README.md). The Bun TUI's IPC client and Python integration tests provide examples. A separately distributed SDK is pending.
