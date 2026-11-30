"""Run a deterministic local health check and stop the service afterwards."""

from __future__ import annotations

import os
import subprocess  # nosec B404
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get("AQT_E2E_ROOT", ROOT / ".pytest_tmp" / "service-e2e"))
PORT = int(os.environ.get("AQT_E2E_PORT", "8877"))


def main() -> int:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "ALL_IN_ONE_DATA_MODE": "mock",
            "ALL_IN_ONE_DATA_DIR": str(RUNTIME / "data"),
            "ALL_IN_ONE_DB_PATH": str(RUNTIME / "data" / "all_in_one.db"),
            "ALL_IN_ONE_HOST": "127.0.0.1",
            "ALL_IN_ONE_PORT": str(PORT),
            "ALL_IN_ONE_ACCESS_MODE": "local",
            "ALL_IN_ONE_RUNTIME_MODE": os.environ.get("AQT_E2E_RUNTIME_MODE", "strict"),
            "ALL_IN_ONE_RUNTIME_ROLE": "web",
            "ALL_IN_ONE_WEB_ENVIRONMENT": str(Path(sys.prefix).resolve()),
            "ALL_IN_ONE_HELP_DOCS_AUTO_BUILD": "false",
        }
    )
    stdout = (RUNTIME / "service.out.log").open("w", encoding="utf-8")
    stderr = (RUNTIME / "service.err.log").open("w", encoding="utf-8")
    process = subprocess.Popen(  # nosec B603
        [sys.executable, "start.py", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=stdout,
        stderr=stderr,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(  # nosec B310
                    f"http://127.0.0.1:{PORT}/api/v1/health", timeout=3
                ) as response:
                    body = response.read().decode("utf-8")
                    if response.status == 200:
                        (RUNTIME / "health.json").write_text(body, encoding="utf-8")
                        print("SERVICE_HEALTH_OK")
                        return 0
            except (OSError, urllib.error.URLError):
                time.sleep(1)
        raise RuntimeError("health endpoint did not become ready")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        stdout.close()
        stderr.close()
        print(f"SERVICE_EXIT={process.returncode}")


if __name__ == "__main__":
    raise SystemExit(main())
