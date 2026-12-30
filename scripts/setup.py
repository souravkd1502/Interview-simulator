"""Install workspace dependencies and Git hooks from a fresh checkout."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    uv = shutil.which("uv")
    pnpm = shutil.which("pnpm")
    if not uv or not pnpm:
        sys.exit("Install uv and pnpm and make sure both are on PATH. See README.md.")

    subprocess.run([uv, "sync", "--locked", "--all-packages"], cwd=ROOT, check=True)
    subprocess.run([pnpm, "install", "--frozen-lockfile"], cwd=ROOT, check=True)
    subprocess.run(
        [uv, "run", "--locked", "--all-packages", "pre-commit", "install"],
        cwd=ROOT,
        check=True,
    )

    try:
        with (ROOT / ".env").open("xb") as env:
            env.write((ROOT / ".env.example").read_bytes())
    except FileExistsError:
        pass


if __name__ == "__main__":
    main()
