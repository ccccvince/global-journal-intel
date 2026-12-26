"""Small cross-process lock shared by scheduled and manually triggered sync jobs."""

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def try_exclusive_file_lock(path: Path) -> Iterator[bool]:
    """Yield True when a non-blocking POSIX flock was acquired.

    The lock is intentionally held by the caller across its async work. All
    production deployments run on Linux; platforms without ``fcntl`` retain
    the previous lock behavior rather than failing startup.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+", encoding="utf-8")
    try:
        try:
            import fcntl
        except ImportError:
            yield True
            return

        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return

        try:
            yield True
        finally:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    finally:
        handle.close()
