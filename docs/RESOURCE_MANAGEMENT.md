# Resource management

The worker applies action, duration and time limits. Local profile settings alter the requested Ollama context and unload behavior. File decoders run in a bounded subprocess. Agent terminal processes have bounded output and process group cancellation. The TUI caps animation frame rates and suspends its Pilot Core timeline on blur.

GPU memory budgets and parallel worker scheduling are pending. [Hardware](HARDWARE.md) · [Budgets](BUDGETS.md)
