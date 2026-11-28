"""Run each named tenant as an independent Docker Compose project."""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import dotenv_values
from loguru import logger

from src.core.paths import PROJECT_ROOT
from src.core.security_config import security_config

TENANT_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}\Z")
COMPOSE_FILE = PROJECT_ROOT / "egs/config/operations/tenant-compose.yaml"


@dataclass(frozen=True)
class Tenant:
    identifier: str
    port: int
    credentials: Path
    cpus: float
    memory_mib: int
    pids: int
    active_tasks: int
    trusted_proxies: tuple[str, ...]

    def compose_values(self, image: str) -> dict[str, str]:
        return {
            "AIQUANT_TENANT_ID": self.identifier,
            "AIQUANT_TENANT_IMAGE": image,
            "AIQUANT_TENANT_PORT": str(self.port),
            "AIQUANT_TENANT_CPUS": str(self.cpus),
            "AIQUANT_TENANT_MEMORY": f"{self.memory_mib}m",
            "AIQUANT_TENANT_PIDS": str(self.pids),
            "AIQUANT_TENANT_TASKS": str(self.active_tasks),
            "AIQUANT_TENANT_CREDENTIALS": str(self.credentials.parent),
            "AIQUANT_TENANT_TRUSTED_PROXIES": ",".join(self.trusted_proxies),
        }


def _integer(entry, key: str, minimum: int, maximum: int | None = None) -> int:
    value = entry.get(key)
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"Invalid tenant {key}")
    return value


def _trusted_proxies(entry) -> tuple[str, ...]:
    values = entry.get("trusted_proxies", ["127.0.0.1", "::1"])
    if not isinstance(values, list) or not values or not all(isinstance(value, str) for value in values):
        raise ValueError("Set trusted_proxies to a list of reverse proxy IP addresses")
    try:
        return tuple(str(ipaddress.ip_address(value)) for value in values)
    except ValueError as exc:
        raise ValueError("Set trusted_proxies to a list of reverse proxy IP addresses") from exc


def load_tenants(path: Path) -> tuple[str, dict[str, Tenant]]:
    path = path.expanduser().resolve(strict=True)
    document = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    image = document.get("image") if isinstance(document, dict) else None
    entries = document.get("tenants") if isinstance(document, dict) else None
    if not isinstance(image, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/:@-]*", image):
        raise ValueError("Set the AIQuant Docker image in the tenant manifest")
    if not isinstance(entries, dict) or not entries:
        raise ValueError("The tenant manifest requires a nonempty tenants mapping")

    access = security_config()["access"]
    fingerprints: set[bytes] = set()
    ports = set()
    result: dict[str, Tenant] = {}
    for name, entry in entries.items():
        if not isinstance(name, str) or not TENANT_NAME.fullmatch(name) or not isinstance(entry, dict):
            raise ValueError("Invalid tenant identifier or configuration")
        credentials = entry.get("credentials")
        if not isinstance(credentials, str):
            raise ValueError(f"Tenant {name} requires a dedicated .env file")
        declared = path.parent / Path(credentials).expanduser()
        target = declared.resolve(strict=True)
        if declared.is_symlink() or target.name != ".env" or not target.is_file():
            raise ValueError(f"Tenant {name} requires a regular .env file")
        directory = target.parent
        if PROJECT_ROOT.is_relative_to(directory) or any(
            directory.is_relative_to(prior.credentials.parent) or prior.credentials.parent.is_relative_to(directory)
            for prior in result.values()
        ):
            raise ValueError(f"Tenant {name} requires a dedicated credential directory")

        token = dotenv_values(target, interpolate=False).get(access["token_env"]) or ""
        if len(token) < access["minimum_token_chars"] or not re.fullmatch(r"[\x21-\x7e]+", token) or "${" in token:
            raise ValueError(f"Tenant {name} requires its own valid access token")
        digest = hashlib.sha256(token.encode()).digest()
        port = _integer(entry, "port", 1, 65535)
        if digest in fingerprints or port in ports:
            raise ValueError(f"Tenant {name} must use a distinct port and access token")
        cpus = entry.get("cpus")
        if not isinstance(cpus, (float, int)) or isinstance(cpus, bool) or cpus <= 0 or not math.isfinite(cpus):
            raise ValueError(f"Invalid CPU allowance for tenant {name}")
        result[name] = Tenant(
            name,
            port,
            target,
            float(cpus),
            _integer(entry, "memory_mib", 1),
            _integer(entry, "pids", 1),
            _integer(entry, "active_tasks", 1),
            _trusted_proxies(entry),
        )
        fingerprints.add(digest)
        ports.add(port)
    return image, result


def run_compose(tenant: Tenant, image: str, arguments: list[str]) -> int:
    prefixes = ("COMPOSE_", "ALL_IN_ONE_", "AIQUANT_TENANT_")
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith(prefixes)}
    environment.update(tenant.compose_values(image))
    environment["COMPOSE_DISABLE_ENV_FILE"] = "1"
    command = ["docker", "compose", "--project-name", f"aiquant-{tenant.identifier}", "--file", str(COMPOSE_FILE)]
    return subprocess.run([*command, *arguments], env=environment, check=False).returncode


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Local tenant manifest")
    parser.add_argument("action", choices=("validate", "up", "status", "stop"))
    parser.add_argument("tenant", nargs="?")
    args = parser.parse_args(argv)
    try:
        image, tenants = load_tenants(args.config)
        if args.tenant and args.tenant not in tenants:
            raise ValueError("Unknown tenant identifier")
        selected = [tenants[args.tenant]] if args.tenant else list(tenants.values())
        if args.action == "validate":
            for tenant in selected:
                logger.info("{} is configured on loopback port {}", tenant.identifier, tenant.port)
            return 0
        arguments = {"up": ["up", "-d"], "status": ["ps", "--all"], "stop": ["stop"]}[args.action]
        for tenant in selected:
            status = run_compose(tenant, image, arguments)
            if status:
                return status
    except (OSError, ValueError, yaml.YAMLError) as exc:
        logger.error("Tenant deployment could not continue [{}]", type(exc).__name__)
        if isinstance(exc, ValueError) and not isinstance(exc, yaml.YAMLError):
            logger.error("{}", exc)
        return 1
    return 0
