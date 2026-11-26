import os
import stat
import tempfile
from collections.abc import Iterable
from pathlib import Path

from .rules import Finding


def apply_fixes(text: str, findings: Iterable[Finding]) -> str:
    chunks = []
    offset = 0
    for finding in sorted(findings, key=lambda item: (item.start, -item.end, item.rule)):
        if finding.replacement is None or finding.start < offset:
            continue
        chunks.extend((text[offset : finding.start], finding.replacement))
        offset = finding.end
    return "".join([*chunks, text[offset:]])


def file_fingerprint(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def write_atomic(path: Path, content: bytes, original: os.stat_result) -> None:
    if original.st_nlink > 1:
        raise OSError("berkas memiliki hard link")
    mode = stat.S_IMODE(original.st_mode)
    if not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH) or not os.access(path, os.W_OK):
        raise PermissionError("berkas hanya dapat dibaca")

    fd, temporary_name = tempfile.mkstemp(dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
        temporary.chmod(mode)
        if file_fingerprint(path.lstat()) != file_fingerprint(original):
            raise OSError("berkas berubah selama diperiksa")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
