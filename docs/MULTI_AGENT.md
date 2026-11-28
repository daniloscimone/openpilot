# Multiple agents

The runtime currently has one action loop per frontend session. Reasoning, visual interpretation and verification can use separate model profiles. Tool permissions are applied by the worker independently of each model.

Delegating tool-using subtasks to parallel workers needs explicit resource ownership, cancellation and a shared task graph. The current release exposes no parallel worker controls.
