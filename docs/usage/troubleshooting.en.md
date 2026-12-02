# Troubleshooting

Start from the failing operation and keep its time, task ID and reported stage. Check that the API and application share the configured host and port.

| Symptom | Check first |
| --- | --- |
| Startup stops | Run the Web runtime check and inspect missing requirements. |
| Empty market results | Confirm market, source, symbol and actual date coverage. |
| CLI or model unavailable | Check vendor authentication and refresh the model catalog. |
| Missing citations | Check the library, filters and extractable document text. |
| Run appears stuck | Inspect the task stage and configured timeout. |

[Runtime guide](runtime_and_workspace.md) · [Workspace controls](research_workspace.md)
