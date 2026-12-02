"""Resolve server-owned report and CLI scratch paths."""

import ctypes
import os
import shutil
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from string import ascii_uppercase
from uuid import UUID

from src.core.config import get_settings
from src.core.env_file import resolve_env_value

JOB_STORAGE: ContextVar["ResearchStorage | None"] = ContextVar("research_storage", default=None)


def windows_data_volumes():
    from ctypes import wintypes

    system_drive = os.environ.get("SystemDrive", "C:").casefold()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    for letter in reversed(ascii_uppercase):
        drive = letter + ":"
        if drive.casefold() == system_drive:
            continue
        root = drive + "\\"
        if kernel.GetDriveTypeW(ctypes.c_wchar_p(root)) != 3:
            continue
        label = ctypes.create_unicode_buffer(261)
        flags = wintypes.DWORD()
        if not kernel.GetVolumeInformationW(
            ctypes.c_wchar_p(root), label, len(label), None, None, ctypes.byref(flags), None, 0
        ):
            continue
        name = label.value.casefold()
        if any(marker in name for marker in ("recovery", "reserved", "efi", "恢复", "保留")):
            continue
        yield Path(root)


def output_root(config):
    configured = resolve_env_value(config["root_env"])
    candidates = (
        [Path(configured)]
        if configured
        else (
            [volume / config["directory"] for volume in windows_data_volumes()]
            if os.name == "nt"
            else [get_settings().data_dir / config["directory"]]
        )
    )
    for path in candidates:
        if not path.is_absolute():
            continue
        root = path.resolve()
        if os.name == "nt" and root.drive.casefold() == os.environ.get("SystemDrive", "C:").casefold():
            continue
        try:
            ancestor = next(parent for parent in (root, *root.parents) if parent.is_dir())
            if shutil.disk_usage(ancestor).free >= config["min_free_bytes"] and os.access(ancestor, os.W_OK):
                return root
        except (OSError, StopIteration):
            continue
    raise ValueError("No writable report volume. Set the analysis output root in the server environment.")


def bounded_path(root, *parts):
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Output must stay inside the configured report root.")
    return path


@dataclass(frozen=True)
class ResearchStorage:
    root: Path

    def job_directory(self, identifier):
        path = bounded_path(self.root, UUID(identifier).hex, "work")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def publish(self, artifact, identifier):
        destination = bounded_path(self.root, UUID(identifier).hex, "report.html")
        destination.parent.mkdir(parents=True, exist_ok=True)
        pending = bounded_path(self.root, UUID(identifier).hex, "report.pending")
        shutil.copyfile(artifact, pending)
        pending.replace(destination)


def research_storage(config, subdirectory):
    root = output_root(config)
    parts = subdirectory.replace("\\", "/").split("/") if subdirectory else []
    if any(
        not part
        or part in {".", ".."}
        or part != part.rstrip(" .")
        or PureWindowsPath(part).is_reserved()
        or any(char in part for char in ':*?"<>|')
        for part in parts
    ):
        raise ValueError("Choose a relative directory inside the analysis output root.")
    return ResearchStorage(bounded_path(root, *parts))
