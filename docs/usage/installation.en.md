# Installation and Reproducible Environments

Install the main application in a dedicated Python 3.10–3.14 environment. Python 3.10.1 is the minimum supported patch. Isolated Qlib and image workers require Python 3.11 or later. Use the repository root and activate your environment before running the installer.

### Install with pinned dependencies

- With pip, run `python -m pip install -r requirements.txt`.
- With uv, run `uv sync --locked`.
- For initial setup and named profiles, run `python scripts/setup_project.py --manager uv --profile base`. Follow the activation command printed by the installer.

The base profile provides Web, API and CLI support. Install the applicable profile before enabling models, messaging or observability. Store provider credentials in the workspace's local `.env` and use `.env.example` to locate supported keys. For package or container setup, see [Python installation](python_package.md) and [Docker deployment](docker.md).

Before starting the server run `python egs/entrypoints/check_runtime.py --role web`. Then run `python start.py` and visit `/app/` on the configured host and port. Non-strict mode reports dependency differences and still checks for required capabilities. Strict mode checks the declared versions and sources. [Runtime selection](runtime_and_workspace.md) · [Python compatibility](python_compatibility.md)
