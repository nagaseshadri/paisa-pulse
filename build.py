#!/usr/bin/env python3
"""Run the tests, then build dist/paisa-pulse.zip (the installable skill)."""
import py_compile
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
SKILL = ROOT / "skills" / "paisa-pulse"
DIST = ROOT / "dist"
SKIP = {"__pycache__", ".DS_Store", ".pytest_cache"}


def main():
    for f in (SKILL / "scripts").glob("*.py"):
        py_compile.compile(str(f), doraise=True)
    for t in sorted((ROOT / "tests").glob("test_*.py")):
        r = subprocess.run([sys.executable, str(t)], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout, r.stderr)
            sys.exit(f"{t.name} failed; not building.")
    DIST.mkdir(exist_ok=True)
    out = DIST / "paisa-pulse.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(SKILL.rglob("*")):
            if f.is_file() and not SKIP & set(f.parts):
                z.write(f, Path("paisa-pulse") / f.relative_to(SKILL))
    print(f"Built {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
