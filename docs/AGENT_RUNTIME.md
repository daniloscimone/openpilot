# Agent runtime

Both frontends use one Python worker API and the same persistent settings and session records. Each frontend opens an independent child process. The task scheduler keeps observations, approvals and tool execution inside a session. See the [architecture](ARCHITECTURE.md) and [IPC reference](../packages/protocol/README.md).

The core validates model actions, checks live scope, runs at most one action at a time, collects evidence and stops or pauses when the defined budgets are exhausted. Manual processes and optional file parsers run in child processes.
