# Local protocol

OpenTUI launches `python -m openpilot.ipc` as a child. The child opens no port. Each message is one UTF-8 JSON line, with `jsonrpc: "2.0"` and `version: 1`. Only trusted frontends may open the pipe. Replies use the request `id`, with either `result` or `error`. Streamed notifications omit the ID and carry `method` and `params`.

Start with `system.hello`. Read scope from `agent.status`, then set it with `scope.set`. `agent.start` returns the session ID before work completes. Subscribe to `agent.state`, `agent.context`, `agent.action`, `action.result` and `terminal.*`. Respond to `agent.confirmation` via `agent.approve` with exactly the supplied ID and a boolean. Close stdin to stop the worker and its processes.
