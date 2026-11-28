# Sessions

OpenPilot stores sessions in SQLite in the data directory. Each record includes the goal, captured scope, provider, model, state, counters and report. Action decisions and results are recorded when activity logging is enabled.

`/resume <id>` opens an incomplete session after you reselect its recorded environment. The worker observes it again and replans using recent outcomes. Browser state does not persist across application restarts. Inspect the actual target before resuming any task with external effects.

`/fork <id>` copies the objective and a bounded parent summary to a new record with a parent ID. It uses the current model and scope. `/compact` records verified evidence and recent errors for future prompts while preserving the original events.

File checkpoints store the before and after bytes of edits made by OpenPilot. `/undo` and `/redo` show the diff and require confirmation. They abort if the current bytes differ from the expected revision. External actions do not have file checkpoints.
