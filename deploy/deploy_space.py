"""Deploy Naib to a free Hugging Face Space (Docker SDK).

What it does, in order:
  1. dumps the local database (corpus only: no runs, traces or approvals) to deploy/naib.dump;
  2. copies the files the image needs into deploy/.stage/;
  3. creates the Space if it does not exist (private unless --public);
  4. stores the secrets (model key, access codes) as Space secrets, never as files;
  5. uploads the staged folder. Hugging Face then builds deploy/Dockerfile.

Requires: `hf auth login` done once with a write token; the local database running.
Usage:  python deploy/deploy_space.py --space <user>/naib [--skip-dump] [--public]
The secrets are read from the environment / .env: GEMINI_API_KEY, LAWYER_ACCESS_CODE,
STUDENT_ACCESS_CODE (optional).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from huggingface_hub import HfApi

from naib.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "deploy" / ".stage"
DUMP = ROOT / "deploy" / "naib.dump"
CONTAINER = "naib-db-1"
# Tables whose rows stay on the developer machine: they hold questions and case facts.
PRIVATE_TABLES = ("runs", "tool_calls", "approvals")
COPIED = ("pyproject.toml", "alembic.ini", "src", "migrations", "prompts", "data", "ui")
IGNORED = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "*.egg-info", "node_modules", "dist", "test-results",
    "playwright-report", "raw",
)  # fmt: skip


def dump_database() -> None:
    exclude = [f"--exclude-table-data={table}" for table in PRIVATE_TABLES]
    command = ["pg_dump", "-U", "naib", "-d", "naib", "-Fc", "-Z", "9", "--no-owner", *exclude]
    subprocess.run(["docker", "exec", CONTAINER, *command, "-f", "/tmp/naib.dump"], check=True)
    subprocess.run(["docker", "cp", f"{CONTAINER}:/tmp/naib.dump", str(DUMP)], check=True)


def stage_files() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "deploy").mkdir(parents=True)
    for name in COPIED:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, STAGE / name, ignore=IGNORED)
        else:
            shutil.copy2(source, STAGE / name)
    # A Space builds the Dockerfile at its root and shows the README at its root.
    shutil.copy2(ROOT / "deploy" / "Dockerfile", STAGE / "Dockerfile")
    shutil.copy2(ROOT / "deploy" / "space-README.md", STAGE / "README.md")
    shutil.copy2(ROOT / "deploy" / "start.sh", STAGE / "deploy" / "start.sh")
    shutil.copy2(DUMP, STAGE / "deploy" / "naib.dump")


def secrets() -> dict[str, str]:
    settings = get_settings()
    found = {
        "GEMINI_API_KEY": settings.gemini_api_key,
        "LAWYER_ACCESS_CODE": settings.lawyer_access_code,
        "STUDENT_ACCESS_CODE": settings.student_access_code,
    }
    values = {name: value.get_secret_value() for name, value in found.items() if value}
    for required in ("GEMINI_API_KEY", "LAWYER_ACCESS_CODE"):
        if not values.get(required):
            raise SystemExit(f"{required} is not set in the environment or .env")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--space", required=True, help="<user>/<name>")
    parser.add_argument("--skip-dump", action="store_true", help="reuse deploy/naib.dump")
    parser.add_argument("--public", action="store_true", help="make the Space public")
    args = parser.parse_args()

    values = secrets()
    if not args.skip_dump:
        dump_database()
    stage_files()

    api = HfApi()
    api.create_repo(
        args.space, repo_type="space", space_sdk="docker", private=not args.public, exist_ok=True
    )
    for name, value in values.items():
        api.add_space_secret(args.space, name, value)
    api.upload_folder(
        repo_id=args.space,
        repo_type="space",
        folder_path=str(STAGE),
        commit_message="Deploy Naib",
        delete_patterns=["*"],
    )
    print(f"uploaded: https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()
