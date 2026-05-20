#!/usr/bin/env python3
"""Build automation: install dependencies and package with PyInstaller."""

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).parent


def run(cmd: list[str], desc: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {desc}")
    print(f"{'='*60}\n")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        print(f"\nERROR: {desc} failed (exit code {result.returncode})")
        sys.exit(result.returncode)


def main():
    # Install dependencies
    run(
        [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
        "Installing dependencies"
    )

    # Run PyInstaller
    run(
        [sys.executable, "-m", "PyInstaller", "word2md.spec", "--clean", "--noconfirm"],
        "Building with PyInstaller"
    )

    dist = ROOT / "dist" / "Word2MD"
    app = ROOT / "dist" / "Word2MD.app"

    if dist.exists():
        print(f"\n Build complete: {dist}")
    elif app.exists():
        print(f"\n Build complete: {app}")
    else:
        print("\n Build finished. Check dist/ for output.")


if __name__ == "__main__":
    main()
