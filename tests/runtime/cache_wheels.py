"""Populate a local acceptance wheelhouse; verify mirror bytes against PyPI hashes."""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import requests
import yaml
from filelock import FileLock
from loguru import logger
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def requirements(cfg, minor):
    env = {
        **default_environment(),
        "sys_platform": "win32",
        "os_name": "nt",
        "platform_system": "Windows",
        "platform_machine": "AMD64",
        "python_version": f"3.{minor}",
        "python_full_version": f"3.{minor}.0",
    }
    result = []
    for line in Path(cfg["requirements"]).read_text(encoding="utf-8").splitlines():
        line = line.strip().removesuffix("\\").strip()
        if not line or line.startswith(("#", "--")):
            continue
        req = Requirement(line)
        if not req.marker or req.marker.evaluate(env):
            result.append(req)
    return result


def cached(cfg, name, filename):
    tag = filename.removeprefix(filename.split("-", 1)[0] + "-").removesuffix(".whl")
    pointer = Path(cfg["uv_cache"]) / "wheels-v6/pypi" / canonicalize_name(name) / tag
    return pointer.is_file() and (Path(cfg["uv_cache"]) / pointer.read_text(encoding="utf-8")).is_dir()


def acquire(cfg, item):
    name, version, tags = item
    with requests.Session() as session:
        session.mount(
            "https://", HTTPAdapter(max_retries=Retry(total=cfg["retries"], backoff_factor=cfg["backoff_seconds"]))
        )
        stored = Path(cfg["metadata_directory"]) / (canonicalize_name(name) + "-" + version + ".json")
        if name == "torch":
            lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
            package = next(row for row in lock["package"] if row["name"] == name and row["version"] == version)
            metadata = {
                "urls": [
                    {
                        **row,
                        "filename": unquote(Path(urlsplit(row["url"]).path).name),
                        "digests": {"sha256": row["hash"].split(":", 1)[1]},
                    }
                    for row in package["wheels"]
                ]
            }
        elif stored.is_file():
            metadata = json.loads(stored.read_text(encoding="utf-8"))
        else:
            response = session.get(
                cfg["pypi_metadata"].format(name=name, version=version), timeout=cfg["timeout_seconds"]
            )
            response.raise_for_status()
            metadata = response.json()
            stored.parent.mkdir(parents=True, exist_ok=True)
            stored.write_text(json.dumps(metadata), encoding="utf-8")
        choices = []
        for row in metadata["urls"]:
            if row["filename"].endswith(".whl"):
                _, _, _, offered = parse_wheel_filename(row["filename"])
                match = [tags.index(tag) for tag in offered if tag in tags]
                if match:
                    choices.append((min(match), row))
        if not choices:
            return {"name": name, "version": version, "source": "source distribution required"}
        record = min(choices, key=lambda pair: pair[0])[1]
        target = Path(cfg["directory"]) / record["filename"]
        if cfg["reuse_unpacked_cache"] and cached(cfg, name, record["filename"]):
            return {"name": name, "version": version, "source": "existing verified installation cache"}
        target.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(target) + ".lock"):
            if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() != record["digests"]["sha256"]:
                target.rename(target.with_name(target.name + ".partial-" + uuid4().hex))
            if not target.is_file():
                origins = [
                    record["url"].replace(cfg["origin"], mirror, 1)
                    for mirror in [cfg["download_mirror"], cfg["fallback_mirror"]]
                ]
                for index, url in enumerate(dict.fromkeys(origins)):
                    try:
                        with session.get(url, timeout=cfg["timeout_seconds"], stream=True) as download:
                            download.raise_for_status()
                            with target.open("xb") as output:
                                for chunk in download.iter_content(cfg["chunk_bytes"]):
                                    output.write(chunk)
                        break
                    except requests.RequestException:
                        if target.is_file():
                            target.rename(target.with_name(target.name + ".partial-" + uuid4().hex))
                        if index == len(set(origins)) - 1:
                            raise
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != record["digests"]["sha256"]:
            raise ValueError("Acceptance wheel failed official PyPI SHA-256 verification")
        logger.info("Verified wheel | name={} version={} bytes={}", name, version, target.stat().st_size)
        return {
            "name": name,
            "version": version,
            "filename": target.name,
            "sha256": actual,
            "source": cfg["download_mirror"],
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("minor", type=int, choices=range(10, 15))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = yaml.safe_load(Path(__file__).with_name("fixtures").joinpath("wheel_cache.yaml").read_text(encoding="utf-8"))
    tags = list(cpython_tags((3, args.minor), abis=[f"cp3{args.minor}"], platforms=["win_amd64"]))
    tags.extend(compatible_tags((3, args.minor), interpreter=f"cp3{args.minor}", platforms=["win_amd64"]))
    items = [(req.name, next(iter(req.specifier)).version, tags) for req in requirements(cfg, args.minor)]

    def one(item):
        try:
            return acquire(cfg, item)
        except Exception as exc:
            logger.warning("Wheel acquisition failed | name={} error_type={}", item[0], type(exc).__name__)
            return {"name": item[0], "version": item[1], "error": type(exc).__name__}

    with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
        records = list(pool.map(one, items))
    args.output.write_text(json.dumps(records, indent=2), encoding="utf-8")
    if any("error" in record for record in records):
        raise SystemExit("Some wheels could not be verified; see the acquisition report")


if __name__ == "__main__":
    main()
