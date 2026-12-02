# Repository and Documentation Layout

The integrated application lives under `src/`. Start it with `python start.py`, or use `aiquant-server` after installing the Python package. Check the [installation guide](../usage/installation.md) before running it in an existing environment.

| Path | Purpose |
| --- | --- |
| `src/` | Application code, services and web UI |
| `egs/config/` and `egs/examples/` | Maintained configuration templates and examples |
| `docs/usage/`, `docs/principles/` and `docs/platform/` | Published user guides, principles and platform landing pages |
| `doc/` | Engineering design records |
| `tests/` and `changelog/` | Verification and release history |

Use the [publishing guide](../usage/documentation_publish.md) for the public documentation site and the application help site. Both read the same page pairs, with Chinese in `name.md` and English in `name.en.md`. Existing help routes under `/help-docs/` continue to open Chinese by default. English pages are under `/help-docs/en/`.
