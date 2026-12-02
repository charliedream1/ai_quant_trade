# Model Interfaces and Shared Quotas

The application exposes OpenAI-compatible generation through selectable adapters. A quota group can enforce a shared request budget for models using the same service.

Concurrency and retries contribute to the actual request rate. Preserve model identity while keeping credentials in the local runtime configuration. [Model setup](../usage/model_interfaces.md)
