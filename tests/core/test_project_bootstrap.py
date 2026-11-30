"""Contract tests for reproducible installation and external tool paths."""

from pathlib import Path

from packaging.requirements import Requirement

from scripts.setup_project import PROFILE_FILES
from src.core.tool_paths import runtime_path


def test_supported_profiles_reference_existing_exact_manifests() -> None:
    root = Path(__file__).resolve().parents[2]
    for files in PROFILE_FILES.values():
        for relative in files:
            manifest = root / relative
            assert manifest.is_file()
            for line in manifest.read_text(encoding="utf-8").splitlines():
                text = line.strip()
                if not text or text.startswith(("#", "-")) or "\\" in text:
                    continue
                requirement = Requirement(text.split(" ; ", 1)[0])
                assert requirement.specifier, f"Unpinned requirement: {manifest}:{line}"
                assert all(spec.operator == "==" for spec in requirement.specifier), line


def test_tools_can_be_redirected_outside_the_checkout(monkeypatch, tmp_path) -> None:
    external_tools = tmp_path / "test-tools"
    monkeypatch.setenv("ALL_IN_ONE_TOOLS_DIR", str(external_tools))
    assert runtime_path(".tools/zvec-grep") == (external_tools / "zvec-grep").resolve()
