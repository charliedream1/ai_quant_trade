"""Install pinned acceptance profiles into an explicit project-local interpreter environment."""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

import yaml
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

from tests.runtime.cache_wheels import requirements


def install(minor: int, interpreter: str, environment=None):
    cfg = yaml.safe_load(Path(__file__).with_name("fixtures").joinpath("wheel_cache.yaml").read_text(encoding="utf-8"))
    selected = {canonicalize_name(req.name): req for req in requirements(cfg, minor)}
    tags = list(cpython_tags((3, minor), abis=[f"cp3{minor}"], platforms=["win_amd64"]))
    tags.extend(compatible_tags((3, minor), interpreter=f"cp3{minor}", platforms=["win_amd64"]))
    candidates = {}
    approved_hashes = set(
        re.findall(r"--hash=sha256:([a-f0-9]{64})", Path(cfg["requirements"]).read_text(encoding="utf-8"))
    )
    for wheel in Path(cfg["directory"]).glob("*.whl"):
        name, version, _, offered = parse_wheel_filename(wheel.name)
        common = [tags.index(tag) for tag in offered if tag in tags]
        if name in selected and selected[name].specifier.contains(version) and common:
            if hashlib.sha256(wheel.read_bytes()).hexdigest() not in approved_hashes:
                raise ValueError("Local wheel bytes are not approved by the committed dependency lock: " + wheel.name)
            rank = min(common)
            if name not in candidates or rank < candidates[name][0]:
                candidates[name] = rank, wheel
    root = Path(".pytest_tmp/python-compat")
    root.mkdir(parents=True, exist_ok=True)
    request = root / f"local-wheels-3{minor}.txt"
    request.write_text(
        "\n".join(
            path.resolve().as_uri() + " --hash=sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
            for _, path in candidates.values()
        )
        + "\n",
        encoding="utf-8",
    )
    environment = Path(environment) if environment else root / f"py3{minor}"
    python = environment / "Scripts/python.exe"
    if not python.is_file():
        subprocess.run(["uv", "--no-config", "venv", str(environment), "--python", interpreter], check=True)
    common = [
        "uv",
        "--no-config",
        "pip",
        "install",
        "--python",
        str(python),
        "--no-deps",
        "--require-hashes",
        "--offline",
        "--no-progress",
    ]
    subprocess.run([*common, "-r", str(request)], check=True)
    subprocess.run(
        [
            *common,
            "--default-index",
            "https://pypi.org/simple",
            "--index",
            "https://download.pytorch.org/whl/cpu",
            "--index-strategy",
            "unsafe-best-match",
            "-r",
            cfg["requirements"],
        ],
        check=True,
    )
    subprocess.run(["uv", "pip", "check", "--python", str(python)], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("minor", type=int, choices=range(10, 15))
    parser.add_argument("--interpreter", required=True)
    parser.add_argument("--environment")
    args = parser.parse_args()
    install(args.minor, args.interpreter, args.environment)


if __name__ == "__main__":
    main()
