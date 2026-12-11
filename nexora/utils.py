import hashlib
from pathlib import Path

from .config import (
    CHUNK_BYTES,
    PROGRESS_INTERVAL,
)


def _notify(progress, message: str) -> None:
    if progress is not None:
        progress(message)


def _hash_file(path: Path, progress=None, label: str = "Verifying") -> str:
    digest = hashlib.sha256()
    size, read = path.stat().st_size, 0
    next_report = PROGRESS_INTERVAL
    with path.open("rb") as stream:
        while block := stream.read(CHUNK_BYTES):
            digest.update(block)
            read += len(block)
            if read >= next_report:
                _notify(progress, f"{label}: {path.name} ({min(100, read * 100 // max(size, 1))}%)")
                next_report += PROGRESS_INTERVAL
    return digest.hexdigest()
