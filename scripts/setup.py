"""One-shot setup for local team (venv, .env, Docker, schema, smoke checks)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd: list[str], *, cwd: Path = ROOT) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def venv_python() -> Path:
    if sys.platform == "win32":
        py = ROOT / ".venv" / "Scripts" / "python.exe"
    else:
        py = ROOT / ".venv" / "bin" / "python"
    if not py.is_file():
        run([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    return py


def ensure_env() -> None:
    env = ROOT / ".env"
    example = ROOT / ".env.example"
    if env.is_file():
        print(".env already exists — skipped")
        return
    if example.is_file():
        shutil.copy(example, env)
        print("Created .env from .env.example")
    else:
        print("WARN: no .env.example found")


def wait_postgres(py: Path, timeout: int = 90) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            run([str(py), "-c", "from memory_core.db import get_connection; c=get_connection(); c.close()"])
            return True
        except subprocess.CalledProcessError:
            time.sleep(3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Setup shared-memory-mvp for local team")
    parser.add_argument("--skip-docker", action="store_true", help="Skip docker compose up")
    parser.add_argument("--skip-demo", action="store_true", help="Skip demo_validation.py")
    args = parser.parse_args()

    print(f"=== setup shared-memory-mvp @ {ROOT} ===\n")
    py = venv_python()
    run([str(py), "-m", "pip", "install", "-q", "-r", "requirements-dev.txt"])
    ensure_env()

    if not args.skip_docker:
        compose = shutil.which("docker")
        if not compose:
            print("WARN: docker not in PATH — start Postgres manually")
        else:
            run(
                [
                    "docker",
                    "compose",
                    "-f",
                    str(ROOT / "docker" / "docker-compose.yml"),
                    "up",
                    "-d",
                ]
            )
            if not wait_postgres(py):
                print("FAIL: Postgres not reachable")
                return 1

    run([str(py), str(ROOT / "scripts" / "init_db.py")])
    try:
        run([str(py), str(ROOT / "scripts" / "init_neo4j.py"), "--wait", "90"])
    except subprocess.CalledProcessError:
        print("WARN: Neo4j init skipped — run: python scripts/init_neo4j.py")
    run([str(py), str(ROOT / "scripts" / "self_check.py")])

    # Warm local embedder (downloads model on first run)
    run(
        [
            str(py),
            "-c",
            "import json; from memory_core.health import check_health; print(json.dumps(check_health(), ensure_ascii=False, indent=2))",
        ]
    )

    if not args.skip_demo:
        run([str(py), str(ROOT / "scripts" / "demo_validation.py"])
        try:
            run([str(py), str(ROOT / "scripts" / "demo_graph_validation.py")])
        except subprocess.CalledProcessError:
            print("WARN: graph demo failed — check Neo4j")

    print("\n=== setup complete ===")
    print("Cursor MCP: .cursor/mcp.json (restart Cursor after setup)")
    print("CLI: python servers/memory_cli.py health")
    return 0


if __name__ == "__main__":
    sys.exit(main())
