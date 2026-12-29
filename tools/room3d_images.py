"""Textures of the room being built, held in memory until they are final.

A room's 4096 px textures pass through several steps. Writing each step as a
PNG and decoding it again was most of a rebuild, so inside `deferred()` the
steps `save` and `load` in memory and `flush` writes the final set once, in
parallel. Outside it, `save` writes the file at once. PNG is only the
hand-over to the packer: level 1 is several times faster than the default.
"""
import contextlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

_pending, _deferring = {}, False


def _key(path):
    return Path(os.path.abspath(path))


@contextlib.contextmanager
def deferred():
    """Hold saves until `flush`; whatever a failed build left is dropped."""
    global _deferring
    _deferring = True
    try:
        yield
    finally:
        _deferring = False
        _pending.clear()


def save(image, path):
    if _deferring:
        _pending[_key(path)] = image
    else:
        image.save(path)


def exists(path):
    return _key(path) in _pending or Path(path).exists()


def load(path):
    """The image last saved under this name; do not modify it in place."""
    image = _pending.get(_key(path))
    return image if image is not None else Image.open(path)


def discard(path):
    _pending.pop(_key(path), None)
    Path(path).unlink(missing_ok=True)


def flush(folder, superseded=()):
    """Write every texture waiting for `folder`, except the superseded names."""
    folder, drop = _key(folder), {_key(Path(folder) / name) for name in superseded}
    jobs = {path: _pending.pop(path) for path in [p for p in _pending if p.parent == folder]}
    for path in drop:
        path.unlink(missing_ok=True)
    jobs = {path: image for path, image in jobs.items() if path not in drop}
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:   # zlib runs outside the GIL
        list(pool.map(lambda job: job[1].save(job[0], compress_level=1), jobs.items()))
    return len(jobs)
