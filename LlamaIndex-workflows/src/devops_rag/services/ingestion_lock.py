import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir
from typing import BinaryIO

from devops_rag.utils.hashing import sha256_text


class IngestionLockError(RuntimeError):
    pass


def _acquire(handle: BinaryIO) -> None:
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def collection_ingestion_lock(url: str, collection: str) -> Iterator[None]:
    digest = sha256_text(f"{url.rstrip('/')}:{collection}")
    path = Path(gettempdir()) / f"devops-rag-{digest}.lock"
    with path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        try:
            _acquire(handle)
        except OSError as error:
            raise IngestionLockError(
                f"Ingestion is already running for {collection}."
            ) from error
        yield
