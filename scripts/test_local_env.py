from pathlib import Path

import pytest
from local_env import initialize


def test_local_credentials(tmp_path: Path) -> None:
    path = tmp_path / ".env.local"
    initialize(path)
    original = path.read_text()
    passwords = [
        line.split("=", 1)[1]
        for line in original.splitlines()
        if line.startswith(("POSTGRES_", "MONGO_", "MINIO_", "RABBITMQ_", "LIVEKIT_"))
    ]
    assert len(set(passwords)) == 5
    assert all(len(value) == 64 for value in passwords)
    with pytest.raises(FileExistsError):
        initialize(path)
    assert path.read_text() == original
