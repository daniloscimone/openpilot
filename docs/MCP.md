# MCP

The TUI connects to explicitly configured MCP servers over stdio. The client negotiates the protocol, lists tools and runs user-confirmed calls. It rejects unsolicited client callbacks and limits frames, execution time and output. The current agent tool registry does not call MCP tools autonomously.

Use `/mcp add <JSON>` to review and save a disabled server. The manifest accepts `name`, an absolute `executable`, `argv`, an absolute `cwd` and `allow_tools`. Use `/mcp enable <name>` after reviewing the executable and its arguments. An enabled server starts as a local process with the current OS user's access. Add only providers you trust.

`/mcp tools <name>` starts the server and lists tools. `/mcp call <name> <tool> [JSON]` requires a matching allowlist entry and a fresh confirmation. `/mcp disable` and `/mcp remove` revoke the configuration. `openpilot mcp list` shows local configurations. Remote MCP transports are pending.
