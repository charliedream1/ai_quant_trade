"""Tenant deployment keeps credentials and projects distinct."""

import secrets

import pytest
import yaml

from src.cli import tenant_deployment


def tenant_manifest(directory, *, reuse_token=False):
    entries = {}
    first_token = secrets.token_urlsafe(48)
    for port, name in enumerate(("research", "execution"), 8101):
        folder = directory / name
        folder.mkdir()
        token = first_token if reuse_token or port == 8101 else secrets.token_urlsafe(48)
        (folder / ".env").write_text(f"ALL_IN_ONE_ACCESS_TOKEN={token}\n", encoding="utf-8")
        entries[name] = {
            "port": port,
            "credentials": f"{name}/.env",
            "cpus": 2,
            "memory_mib": 4096,
            "pids": 256,
            "active_tasks": 2,
        }
    manifest = directory / "tenants.yaml"
    manifest.write_text(yaml.safe_dump({"image": "ai-quant-trade:0.1.0", "tenants": entries}), encoding="utf-8")
    return manifest


def test_manifest_keeps_credentials_out_of_compose_environment(tmp_path, monkeypatch):
    manifest = tenant_manifest(tmp_path)
    image, tenants = tenant_deployment.load_tenants(manifest)
    assert len({tenant.port for tenant in tenants.values()}) == 2
    assert len({tenant.credentials for tenant in tenants.values()}) == 2
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "another-project")
    monkeypatch.setenv("ALL_IN_ONE_ACCESS_TOKEN", secrets.token_urlsafe(48))
    calls = []

    def run(command, env, check):
        calls.append((command, env))
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(tenant_deployment.subprocess, "run", run)
    assert tenant_deployment.run_compose(tenants["research"], image, ["up", "-d"]) == 0
    command, env = calls[0]
    assert command[2:4] == ["--project-name", "aiquant-research"]
    assert env["AIQUANT_TENANT_CREDENTIALS"] == str(tmp_path / "research")
    assert env["COMPOSE_DISABLE_ENV_FILE"] == "1"
    assert "ALL_IN_ONE_ACCESS_TOKEN" not in env and "COMPOSE_PROJECT_NAME" not in env


def test_manifest_rejects_shared_access_tokens(tmp_path):
    with pytest.raises(ValueError, match="distinct port and access token"):
        tenant_deployment.load_tenants(tenant_manifest(tmp_path, reuse_token=True))
