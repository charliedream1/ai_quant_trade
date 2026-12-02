# System Architecture

The Web UI, API and CLI call shared application services. Provider adapters handle data access, engines evaluate decisions and execution, and repositories preserve state and evidence.

Use the configured workspace to isolate data and run artifacts. Application and worker processes share explicit contracts for configuration, progress and cancellation. [Storage](storage.md) · [Runtime navigation](runtime_navigation.md)
