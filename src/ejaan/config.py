import os
import stat
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import get_close_matches
from pathlib import Path
from typing import get_args

from .data import WORD_FORM
from .rules import RULES, Severity


class ConfigError(ValueError):
    pass


def validate_rules(names: Iterable[str]) -> None:
    for name in names:
        if name not in RULES:
            matches = get_close_matches(name, RULES, n=1)
            hint = f"; maksud Anda {matches[0]!r}?" if matches else ""
            raise ConfigError(f"aturan tak dikenal: {name!r}{hint}")


@dataclass(frozen=True)
class Config:
    root: Path
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    rules: dict[str, Severity] = field(default_factory=dict)
    ignore_words: frozenset[str] = frozenset()
    extra_words: dict[str, str] = field(default_factory=dict)

    def excluded(self, path: Path) -> bool:
        try:
            relative = path.relative_to(self.root)
        except ValueError:
            return False
        return any(
            Path(entry) in map(Path, relative.parts)
            if len(Path(entry).parts) == 1
            else relative.is_relative_to(entry)
            for entry in self.exclude
        )


def _table(value: object, label: str, allowed: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{label} harus berupa tabel TOML")
    if allowed is not None and (unknown := value.keys() - allowed):
        raise ConfigError(f"kunci tak dikenal pada {label}: {', '.join(sorted(unknown))}")
    return value


def _strings(value: object, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() and item.isprintable() for item in value
    ):
        raise ConfigError(f"{label} harus berupa daftar teks tak kosong")
    return tuple(value)


def _paths(value: object, label: str) -> tuple[str, ...]:
    entries = _strings(value, label)
    for entry in entries:
        path = Path(entry)
        if path.anchor or ".." in path.parts:
            raise ConfigError(f"{label} hanya menerima path relatif di bawah direktori config")
        if label == "exclude" and not path.parts:
            raise ConfigError("exclude tidak menerima direktori config itu sendiri")
    return tuple(str(Path(entry)) for entry in entries)


def _words(value: str, label: str) -> str:
    if not isinstance(value, str) or not WORD_FORM.fullmatch(value):
        raise ConfigError(
            f"{label} harus berupa kata atau frasa tanpa tanda baca selain tanda hubung"
        )
    return value.lower()


def _read_config(path: Path, *, pyproject: bool) -> Config | None:
    try:
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ConfigError("konfigurasi bukan berkas biasa")
            document = tomllib.load(stream)
        if pyproject:
            table = document.get("tool", {})
            if not isinstance(table, dict) or "ejaan" not in table:
                return None
            document = table["ejaan"]
        data = _table(document, "config ejaan", {"include", "exclude", "rules", "words"})
        rules = _table(data.get("rules", {}), "rules")
        validate_rules(tuple(rules))
        for name, value in rules.items():
            if value not in get_args(Severity):
                raise ConfigError(f"rules.{name} harus bernilai error, warn, atau off")
        words = _table(data.get("words", {}), "words", {"ignore", "extra"})
        ignore = _strings(words.get("ignore", []), "words.ignore")
        extra = {}
        for wrong, right in _table(words.get("extra", {}), "words.extra").items():
            key = _words(wrong, "kunci words.extra")
            if key in extra:
                raise ConfigError(f"kunci words.extra berulang: {key!r}")
            extra[key] = _words(right, f"words.extra.{key}")
        return Config(
            root=path.parent,
            include=_paths(data.get("include", []), "include"),
            exclude=_paths(data.get("exclude", []), "exclude"),
            rules=rules,
            ignore_words=frozenset(_words(word, "words.ignore") for word in ignore),
            extra_words=extra,
        )
    except (OSError, UnicodeError, ValueError) as error:
        raise ConfigError(f"{path}: {error}") from error


def load_config(cwd: Path, *, explicit: Path | None = None, disabled: bool = False) -> Config:
    if disabled:
        return Config(cwd)
    if explicit is not None:
        path = Path(os.path.abspath(explicit))
        config = _read_config(path, pyproject=path.name == "pyproject.toml")
        if config is None:
            raise ConfigError(f"{path}: tabel [tool.ejaan] tidak ditemukan")
        return config
    for directory in (cwd, *cwd.parents):
        for filename in ("ejaan.toml", "pyproject.toml"):
            candidate = directory / filename
            if candidate.exists():
                if config := _read_config(candidate, pyproject=filename == "pyproject.toml"):
                    return config
        if (directory / ".git").exists():
            break
    return Config(cwd)
