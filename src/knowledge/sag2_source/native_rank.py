"""Build and load the vendored SAG2 FTS5 extension from local sources."""

import argparse
import hashlib
import os
import platform
import shlex
import sqlite3
import subprocess
import sys
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from filelock import FileLock
from loguru import logger

from src.core.tool_paths import tools_root

SOURCE = Path(__file__).with_name("native")
SOURCE_FILES = ("sag_rank.c", "sqlite3.h", "sqlite3ext.h")


@lru_cache(maxsize=1)
def _build_id() -> str:
    digest = hashlib.sha256(f"{sys.platform}-{platform.machine()}".encode())
    for name in SOURCE_FILES:
        digest.update((SOURCE / name).read_bytes())
    return digest.hexdigest()


def extension_path() -> Path:
    root = tools_root()
    suffix = ".dll" if sys.platform == "win32" else ".so"
    path = (root / "sag2" / _build_id() / ("sag_rank" + suffix)).resolve()
    if not path.is_relative_to(root):
        raise ValueError("SAG2 extension must stay inside the tools directory")
    return path


def _load(connection: sqlite3.Connection, path: Path) -> None:
    connection.enable_load_extension(True)
    try:
        connection.load_extension(str(path))
    finally:
        connection.enable_load_extension(False)


def select_native(connection: sqlite3.Connection) -> str | None:
    """Return the Python fallback reason, or None if C loaded."""
    if os.environ.get("KB_SAG2_RANK_BACKEND", "").strip().lower() == "python":
        return "python_requested"
    try:
        path = extension_path()
        if not path.is_file():
            return "native_missing"
        _load(connection, path)
    except (AttributeError, OSError, sqlite3.Error, ValueError):
        return "native_load_failed"
    return None


def probe(path: Path) -> None:
    with closing(sqlite3.connect(":memory:")) as conn:
        _load(conn, path)
        conn.execute("CREATE VIRTUAL TABLE test USING fts5(body)")
        conn.execute("INSERT INTO test VALUES ('probe')")
        stats = conn.execute("SELECT sag_stats(test) FROM test WHERE test MATCH 'probe'").fetchone()[0]
        builtin, native = conn.execute(
            "SELECT bm25(test), sag_bm25(test, ?) FROM test WHERE test MATCH 'probe'", (stats,)
        ).fetchone()
        if builtin != native:
            raise ValueError("SAG2 native score check failed")


def build(compiler: list[str]) -> Path:
    target = extension_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(target) + ".lock", timeout=120), TemporaryDirectory(dir=target.parent) as temporary:
        output = Path(temporary) / target.name
        source = str(SOURCE / "sag_rank.c")
        driver = Path(compiler[0]).stem.lower()
        if sys.platform == "win32" and driver in {"cl", "clang-cl"}:
            arguments = ["/LD", "/O2", f"/I{SOURCE}", source, "/link", f"/OUT:{output}"]
        else:
            flags = ["-bundle", "-undefined", "dynamic_lookup"] if sys.platform == "darwin" else ["-shared"]
            if sys.platform != "win32":
                flags.append("-fPIC")
            arguments = ["-O3", *flags, f"-I{SOURCE}", source, "-o", str(output), "-lm"]
        subprocess.run([*compiler, *arguments], check=True, cwd=temporary, timeout=120)
        probe(output)
        output.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", nargs="+", help="Compiler command and arguments")
    args = parser.parse_args()
    default = "cl" if sys.platform == "win32" else "cc"
    compiler = args.compiler or shlex.split(os.environ.get("CC") or default, posix=sys.platform != "win32")
    logger.info("Built SAG2 C ranking extension at {}", build(compiler))


if __name__ == "__main__":
    main()
