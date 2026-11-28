# Orchestration

The current worker serializes each task's observation, model action, permission check and tool execution. After a failed verification it observes again before replanning. The maximum duration, attempt count and reported token budget bound each run.

A future orchestrator must issue narrower grants to child workers and serialize physical controls, shared files and transactions. The [runtime guide](AGENT_RUNTIME.md) documents the operating pipeline that exists today.
