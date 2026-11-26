import argparse
import codecs
import difflib
import os
import re
import stat
import sys
from importlib.metadata import version
from pathlib import Path
from typing import NoReturn

from .config import Config, ConfigError, load_config, validate_rules
from .fix import apply_fixes, file_fingerprint, write_atomic
from .report import FileReport, render, terminal_text
from .rules import RULES, DirectiveError, Finding, Severity, check_text

_MARKDOWN = {".md", ".markdown", ".mdown"}
_DOCUMENTS = _MARKDOWN | {".txt"}
_SKIP_DIRECTORIES = set(
    ".git .hg .svn node_modules .venv venv .tox .nox __pycache__ .mypy_cache "
    ".ruff_cache .pytest_cache .next dist build target vendor custom_components".split()
)
_MAX_BYTES = 1024 * 1024
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_READ_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ConfigError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="ejaan", description="Periksa ejaan bahasa Indonesia secara offline.")
    parser.add_argument("paths", nargs="*", metavar="PATH", help="berkas atau direktori")
    edit = parser.add_mutually_exclusive_group()
    edit.add_argument("--fix", action="store_true", help="tulis perbaikan otomatis")
    edit.add_argument("--diff", action="store_true", help="tampilkan diff tanpa menulis")
    parser.add_argument("--format", choices=("text", "json", "github"), default="text")
    parser.add_argument("--select", metavar="RULES", help="periksa daftar aturan ini saja")
    parser.add_argument("--ignore", metavar="RULES", help="abaikan daftar aturan ini")
    config = parser.add_mutually_exclusive_group()
    config.add_argument("--config", type=Path, metavar="PATH", help="pilih berkas konfigurasi")
    config.add_argument("--no-config", action="store_true", help="abaikan konfigurasi")
    info = parser.add_mutually_exclusive_group()
    info.add_argument("--list-rules", action="store_true", help="tampilkan daftar aturan")
    info.add_argument("--explain", metavar="RULE", help="jelaskan satu aturan")
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="laporkan berkas yang dilewati"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('ejaan')}")
    return parser


def _selection(args: argparse.Namespace, config: Config) -> dict[str, Severity]:
    select = [name.strip() for name in args.select.split(",")] if args.select is not None else None
    ignore = [name.strip() for name in args.ignore.split(",")] if args.ignore is not None else []
    validate_rules([*(select or []), *ignore])
    return {
        name: (
            "off"
            if name in ignore or (select is not None and name not in select)
            else config.rules.get(name, rule.default)
        )
        for name, rule in RULES.items()
    }


def _error(message: str) -> None:
    print(f"ejaan: {terminal_text(message)}", file=sys.stderr)


def _display(path: Path, cwd: Path) -> str:
    return path.relative_to(cwd).as_posix() if path.is_relative_to(cwd) else path.as_posix()


def _paths(
    args: argparse.Namespace, config: Config, cwd: Path
) -> tuple[list[tuple[Path, Path]], list[str]]:
    chosen: dict[Path, Path] = {}
    errors = []
    roots = (
        [Path(path) for path in args.paths]
        or [config.root / path for path in config.include]
        or [cwd]
    )

    def onerror(error: OSError | RuntimeError) -> None:
        errors.append(str(error))

    def skip(path: Path, why: str) -> None:
        if args.verbose:
            _error(f"lewati {_display(path, cwd)}: {why}")

    for root in roots:
        path = Path(os.path.abspath(root))
        if config.excluded(path):
            skip(path, "exclude")
            continue
        try:
            real = path.resolve(strict=True)
            mode = real.stat().st_mode
        except (OSError, RuntimeError) as error:
            onerror(error)
            continue
        if config.excluded(real):
            skip(path, "target termasuk exclude")
            continue
        if stat.S_ISREG(mode):
            chosen.setdefault(real, path)
            continue
        if not stat.S_ISDIR(mode):
            errors.append(f"{path}: bukan berkas biasa atau direktori")
            continue
        if path.is_symlink():
            skip(path, "symlink direktori")
            continue
        for directory, dirs, files in os.walk(real, onerror=onerror):
            base = Path(directory)
            for name in sorted(dirs):
                subdir = base / name
                if name in _SKIP_DIRECTORIES or config.excluded(subdir) or subdir.is_symlink():
                    skip(subdir, "direktori dikecualikan atau symlink")
                    dirs.remove(name)
            dirs.sort()
            for name in sorted(files):
                item = base / name
                if item.suffix.lower() not in _DOCUMENTS:
                    continue
                if config.excluded(item) or item.is_symlink():
                    skip(item, "berkas dikecualikan atau symlink")
                    continue
                chosen.setdefault(item, item)
    return sorted(chosen.items(), key=lambda item: item[1].as_posix()), errors


def _read(path: Path) -> tuple[bytes, os.stat_result]:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError("bukan berkas biasa")
    if info.st_size > _MAX_BYTES:
        return b"", info
    with os.fdopen(os.open(path, _READ_FLAGS), "rb") as stream:
        opened = os.fstat(stream.fileno())
        # Windows can report different ctime values for a path and its open descriptor.
        if (
            not stat.S_ISREG(opened.st_mode)
            or not os.path.samestat(info, opened)
            or file_fingerprint(path.lstat()) != file_fingerprint(info)
        ):
            raise OSError("berkas berubah sebelum dibaca")
        content = stream.read(_MAX_BYTES + 1)
        if file_fingerprint(os.fstat(stream.fileno())) != file_fingerprint(opened):
            raise OSError("berkas berubah selama dibaca")
        return content, info


def _unified_diff(path: str, before: str, after: str) -> str:
    def lines(text: str) -> list[str]:
        normalized = _LINE_BREAK.sub("\n", text)
        parts = normalized.split("\n")
        return [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])

    display = terminal_text(path)
    delta = difflib.unified_diff(lines(before), lines(after), f"a/{display}", f"b/{display}")
    return "".join(
        "\t".join(map(terminal_text, line.removesuffix("\n").split("\t")))
        + "\n"
        + ("" if line.endswith("\n") else "\\ No newline at end of file\n")
        for line in delta
    )


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_intermixed_args(argv)
        if args.list_rules:
            for name, rule in RULES.items():
                fixable = "tersedia" if rule.fixable else "tidak tersedia"
                print(f"{name:20} {rule.default:5}  auto-fix {fixable}")
            return 0
        if args.explain is not None:
            validate_rules([args.explain])
            rule = RULES[args.explain]
            print(f"{args.explain}: {rule.description}\n{rule.example}\nRujukan: {rule.source}")
            return 0
        if args.diff and args.format != "text":
            raise ConfigError("--diff hanya dapat digabungkan dengan format text")
        cwd = Path.cwd()
        config = load_config(cwd, explicit=args.config, disabled=args.no_config)
        selected = _selection(args, config)
        paths, errors = _paths(args, config, cwd)
    except (OSError, ValueError) as error:
        _error(str(error))
        return 2

    reports = []
    proposed = False
    for real, logical in paths:
        path = _display(logical, cwd)
        try:
            raw, info = _read(real)
            if max(info.st_size, len(raw)) > _MAX_BYTES or b"\0" in raw[:8192]:
                if args.verbose:
                    _error(f"lewati {path}: berkas biner atau lebih besar dari 1 MiB")
                continue
            encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
            text = raw.decode(encoding)

            def check(source: str) -> list[Finding]:
                return check_text(
                    source,
                    markdown=logical.suffix.lower() in _MARKDOWN,
                    severities=selected,
                    ignore_words=config.ignore_words,
                    extra_words=config.extra_words,
                )

            findings = check(text)
            if args.fix or args.diff:
                fixed = apply_fixes(text, findings)
                if fixed != text:
                    if args.diff:
                        print(_unified_diff(path, text, fixed), end="")
                        proposed = True
                    else:
                        remaining = check(fixed)
                        write_atomic(real, fixed.encode(encoding), info)
                        text, findings = fixed, remaining
                        if any(item.replacement is not None for item in remaining):
                            _error(f"{path}: masih ada perbaikan otomatis setelah satu lintasan")
            reports.append(FileReport(path, text, findings))
        except (DirectiveError, OSError, UnicodeError) as error:
            errors.append(f"{path}: {error}")

    if not reports and not errors:
        errors.append("tidak ada berkas teks yang dapat diperiksa")
    for message in errors:
        _error(message)
    if not args.diff:
        color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        color = color and (os.name != "nt" or bool(os.environ.get("TERM")))
        if output := render(reports, args.format, color=color):
            print(output)
    if errors:
        return 2
    return int(proposed or any(report.findings for report in reports))


def run() -> int:
    if os.name == "nt":
        for stream in (sys.stdout, sys.stderr):
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    return main()
