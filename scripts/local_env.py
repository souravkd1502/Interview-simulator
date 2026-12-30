"""Create a private Compose environment once per deployment machine."""

import secrets
import sys
from pathlib import Path


def initialize(path: Path) -> None:
    template = Path(__file__).resolve().parents[1] / ".env.example"
    lines = [
        line.replace("generate-locally", secrets.token_hex(32))
        for line in template.read_text().splitlines()
    ]
    with path.open("x", encoding="utf-8") as output:
        output.write("\n".join(lines) + "\n")
    path.chmod(0o600)


if __name__ == "__main__":
    initialize(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".env.local"))
