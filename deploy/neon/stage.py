"""Build a clean allowlisted Neon Functions Python bundle at build/neon/mixi/."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUTPUT = REPO_ROOT / "build" / "neon" / "mixi"

_FORBIDDEN_NAME_PARTS = (
    "tests",
    "fixtures",
    "mobile",
    ".sddw",
    ".agents",
    "alembic",
    ".env",
    "credentials",
)
_FORBIDDEN_SUFFIXES = (".xlsx", ".md", ".pem", ".key")


def _ignore_pycache(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name == "__pycache__" or name.endswith((".pyc", ".pyo"))
    }


def _render_staged_pyproject(source_pyproject: Path) -> str:
    raw = tomllib.loads(source_pyproject.read_text(encoding="utf-8"))
    project = raw["project"]
    deps = "\n".join(f'    "{dep}",' for dep in project["dependencies"])
    return (
        "[build-system]\n"
        'requires = ["setuptools>=75.0"]\n'
        'build-backend = "setuptools.build_meta"\n\n'
        "[project]\n"
        f'name = "{project["name"]}"\n'
        f'version = "{project["version"]}"\n'
        f'description = "{project.get("description", "")}"\n'
        f'requires-python = "{project["requires-python"]}"\n'
        "dependencies = [\n"
        f"{deps}\n"
        "]\n\n"
        "[tool.setuptools.packages.find]\n"
        'include = ["mixi*"]\n'
    )


def _assert_bundle_clean(output_dir: Path) -> None:
    for path in output_dir.rglob("*"):
        rel = str(path.relative_to(output_dir))
        lower_rel = rel.lower()
        for part in _FORBIDDEN_NAME_PARTS:
            if part in lower_rel:
                raise RuntimeError(f"Forbidden path leaked into Neon bundle: {rel}")
        if path.is_file() and path.suffix.lower() in _FORBIDDEN_SUFFIXES:
            raise RuntimeError(f"Forbidden file type leaked into Neon bundle: {rel}")


def stage_bundle(output_dir: Path) -> Path:
    src_pkg = REPO_ROOT / "src" / "mixi"
    pyproject_path = REPO_ROOT / "pyproject.toml"
    lock_path = REPO_ROOT / "uv.lock"

    if not src_pkg.is_dir():
        raise FileNotFoundError(f"Missing runtime source package: {src_pkg}")
    if not lock_path.is_file():
        raise FileNotFoundError(f"Missing locked dependency graph: {lock_path}")

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    shutil.copytree(src_pkg, output_dir / "mixi", ignore=_ignore_pycache)
    (output_dir / "pyproject.toml").write_text(
        _render_staged_pyproject(pyproject_path),
        encoding="utf-8",
    )
    shutil.copy2(lock_path, output_dir / "uv.lock")

    # Start with the repository pins and prune development-only dependencies.
    subprocess.run(["uv", "lock"], cwd=output_dir, check=True)
    subprocess.run(["uv", "lock", "--check", "--offline"], cwd=output_dir, check=True)
    locked = tomllib.loads(lock_path.read_text())["package"]
    staged = tomllib.loads((output_dir / "uv.lock").read_text())["package"]
    if any(pkg not in locked for pkg in staged if pkg["name"] != "mixi"):
        raise RuntimeError("Staged production dependency differs from repository lock")
    _assert_bundle_clean(output_dir)
    return output_dir


def smoke_import_bundle(output_dir: Path) -> None:
    script = (
        "import socket, sys; "
        "socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(AssertionError('network call on import')); "
        f"sys.path.insert(0, {str(output_dir)!r}); "
        "import mixi.main as m; "
        "assert m.app is not None; "
        "print('SMOKE_IMPORT_OK')"
    )
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    proc = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or "SMOKE_IMPORT_OK" not in proc.stdout:
        raise RuntimeError(f"Smoke import failed:\n{proc.stderr}\n{proc.stdout}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage Mixi Neon Function bundle.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Destination directory for staged bundle (default: build/neon/mixi).",
    )
    parser.add_argument(
        "--smoke-import",
        action="store_true",
        help="Run isolated subprocess smoke-import of mixi.main:app with empty env.",
    )
    args = parser.parse_args()

    out = stage_bundle(args.output.resolve())
    if args.smoke_import:
        smoke_import_bundle(out)
    print(f"Staged Neon bundle at {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
