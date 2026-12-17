"""Create a deterministic, SHA-256-hashed Pre-KLA release snapshot & manifest.

Usage:
    python scripts/freeze_pre_kla_release.py

Verifies all pytest unit/integration tests pass, packages a clean source archive
excluding cache/build directories, and writes `dist/RELEASE_MANIFEST_SHA256.json`
providing an immutable cryptographic inventory of all pre-employment source files.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {".git", ".pytest_cache", ".ruff_cache", "__pycache__", "dist", "build", ".venv"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".egg-info"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def collect_source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = set(path.relative_to(root).parts)
        if rel_parts & EXCLUDE_DIRS:
            continue
        if any(part.endswith(".egg-info") for part in path.relative_to(root).parts):
            continue
        if path.suffix in EXCLUDE_SUFFIXES:
            continue
        files.append(path)
    return files


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")

    print("1. Running full pytest verification suite...")
    test_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    print(test_proc.stdout.strip())
    if test_proc.returncode != 0:
        print(test_proc.stderr, file=sys.stderr)
        print("ABORTED: Tests failed. Fix failures before freezing release.", file=sys.stderr)
        return test_proc.returncode

    dist_dir = REPO_ROOT / "dist"
    dist_dir.mkdir(exist_ok=True)
    archive_path = dist_dir / "photonqual-core-v0.2.0-pre-kla-snapshot.zip"
    manifest_path = dist_dir / "RELEASE_MANIFEST_SHA256.json"

    files = collect_source_files(REPO_ROOT)
    file_hashes: dict[str, str] = {}

    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            rel = path.relative_to(REPO_ROOT).as_posix()
            file_hashes[rel] = sha256_file(path)
            info = zipfile.ZipInfo(filename=rel, date_time=(2026, 12, 17, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, path.read_bytes())

    archive_sha256 = sha256_file(archive_path)
    manifest = {
        "package": "photonqual-core",
        "version": "0.2.0",
        "license": "Apache-2.0",
        "author": "Romika Sharma",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Pre-employment clean-room source snapshot & cryptographic timestamp",
        "pytest_summary": test_proc.stdout.strip(),
        "archive_filename": archive_path.name,
        "archive_sha256": archive_sha256,
        "file_count": len(file_hashes),
        "files_sha256": file_hashes,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"2. Created snapshot: {archive_path}")
    print(f"   Archive SHA-256:  {archive_sha256}")
    print(f"3. Wrote manifest:   {manifest_path} ({len(file_hashes)} tracked files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
