import os
import stat
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .rules import Finding

_READ_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
)


@dataclass(frozen=True)
class FileSnapshot:
    path_stat: os.stat_result
    descriptor_stat: os.stat_result


def open_for_read(path: Path) -> BinaryIO:
    return os.fdopen(os.open(path, _READ_FLAGS), "rb")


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


def write_atomic(path: Path, content: bytes, original: FileSnapshot) -> None:
    if original.path_stat.st_nlink > 1 or original.descriptor_stat.st_nlink > 1:
        raise OSError("berkas memiliki hard link")
    path_fingerprint = file_fingerprint(original.path_stat)
    mode = stat.S_IMODE(original.path_stat.st_mode)
    if not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH) or not os.access(path, os.W_OK):
        raise PermissionError("berkas hanya dapat dibaca")

    fd, temporary_name = tempfile.mkstemp(dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
        temporary.chmod(mode)
        if file_fingerprint(path.lstat()) != path_fingerprint:
            raise OSError("berkas berubah selama diperiksa")
        with open_for_read(path) as source:
            current = os.fstat(source.fileno())
            if file_fingerprint(current) != file_fingerprint(original.descriptor_stat):
                raise OSError("berkas berubah selama diperiksa")
        # Close the read handle before replacing the file on Windows.
        if file_fingerprint(path.lstat()) != path_fingerprint:
            raise OSError("berkas berubah selama diperiksa")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
