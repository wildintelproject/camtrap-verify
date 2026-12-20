"""Files written whole or not at all, also when two requests write the same one at once."""
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

_replacing = threading.Lock()       # Windows refuses two replacements of one file at the same moment


@contextmanager
def replacing(target: Path) -> Iterator[Path]:
    """A temporary file next to ``target``, of this writer alone, that takes its place when the block ends well."""
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        yield tmp
        with _replacing:
            tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
