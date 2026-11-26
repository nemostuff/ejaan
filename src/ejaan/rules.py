import re
from bisect import bisect_right
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Literal
from unicodedata import category

from .data import standard_words
from .mask import INDENTED_CODE, mask_text

FindingSeverity = Literal["error", "warn"]
Severity = Literal[FindingSeverity, "off"]
EYD = "https://ejaan.kemendikdasmen.go.id/eyd/"
_KATA = EYD + "penulisan-kata/"
_TANDA = EYD + "penggunaan-tanda-baca/"
_WORD = r"[^\W\d_]"
_BEFORE = r"(?<![\w@/#'\u2019-])"
_AFTER = r"(?![\w@/#'\u2019-])"
_NEWLINE = re.compile(r"\r\n|\r|\n")
_QUOTE = r"(?> {0,3}>[ \t]?)*"
_ATX_HEADING = re.compile(
    rf"{_QUOTE} {{0,3}}(?:(?:[-+*]|\d+[.)])[ \t]+)?\#{{1,6}}(?=[ \t]|\r|\n|\Z)"
)
_SETEXT_UNDERLINE = re.compile(rf"{_QUOTE} {{0,3}}(?:=+|-+)[ \t]*(?=[\r\n]|\Z)")


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: FindingSeverity
    start: int
    end: int
    message: str
    replacement: str | None = None


@dataclass(frozen=True)
class Rule:
    default: Severity
    example: str
    description: str
    source: str
    fixable: bool = True


class DirectiveError(ValueError):
    pass


RULES = {
    "kata-baku": Rule(
        "error",
        "praktek → praktik",
        "Cocokkan bentuk tak baku dari daftar terverifikasi.",
        "https://kbbi.kemendikdasmen.go.id/",
    ),
    "kata-depan": Rule(
        "error",
        "dirumah → di rumah",
        "Pisahkan kata depan pada bentuk yang terdaftar.",
        _KATA + "kata-depan/",
    ),
    "partikel-pun": Rule(
        "warn",
        "meski pun → meskipun",
        "Rangkaikan kata penghubung yang tidak ambigu.",
        _KATA + "partikel/",
    ),
    "akhiran-nya": Rule(
        "warn",
        "buku nya → bukunya",
        "Rangkaikan kata ganti -nya pada bentuk yang terdaftar.",
        _KATA + "kata-ganti/",
    ),
    "spasi-tanda": Rule(
        "error",
        "kata , ini → kata, ini",
        "Hapus spasi sebelum tanda baca dalam prosa.",
        _TANDA + "tanda-koma/",
    ),
    "spasi-sesudah": Rule(
        "error",
        "satu,dua → satu, dua",
        "Tambahkan spasi setelah koma atau titik koma antar kata.",
        _TANDA + "tanda-koma/",
    ),
    "spasi-ganda": Rule(
        "warn",
        "dua  kata → dua kata",
        "Rapikan spasi ganda di antara kata pada satu baris.",
        "Konvensi tipografi",
    ),
    "kata-berulang": Rule(
        "warn",
        "yang yang → yang",
        "Laporkan kata berurutan yang sama, tanpa auto-fix.",
        "Heuristik untuk mendeteksi salah ketik",
        False,
    ),
    "angka": Rule(
        "warn",
        "50 % / 1990'an / 3x lebih → 50% / 1990-an / 3 kali lebih",
        "Periksa spasi persen, akhiran -an, dan singkatan kali sebelum kata lebih.",
        _KATA + "angka-dan-bilangan/",
    ),
    "gaya-tanda-pisah": Rule(
        "off",
        "Tanda pisah panjang → tinjau pilihan tanda baca",
        "Laporkan tanda pisah panjang jika gaya dokumen menghindarinya.",
        "Pilihan gaya; tanda pisah sah menurut EYD V.",
        False,
    ),
    "gaya-elipsis": Rule(
        "off",
        "... → …",
        "Gunakan satu karakter elipsis sebagai pilihan tipografi.",
        "Pilihan gaya; lihat juga " + _TANDA + "tanda-elipsis/",
    ),
}

_LITERALS = {
    "kata-depan": {
        "dirumah": "di rumah",
        "kesekolah": "ke sekolah",
        "dikantor": "di kantor",
        "kekantor": "ke kantor",
        "dilemari": "di lemari",
        "darirumah": "dari rumah",
    },
    "partikel-pun": {
        "andai pun": "andaipun",
        "biar pun": "biarpun",
        "jika pun": "jikapun",
        "kalau pun": "kalaupun",
        "kendati pun": "kendatipun",
        "meski pun": "meskipun",
        "sementang pun": "sementangpun",
        "walau pun": "walaupun",
    },
    "akhiran-nya": {
        "buku nya": "bukunya",
        "hasil nya": "hasilnya",
        "nama nya": "namanya",
        "rumah nya": "rumahnya",
        "tujuan nya": "tujuannya",
        "waktu nya": "waktunya",
    },
}

Replacement = Callable[[re.Match[str]], str | None]

_PATTERNS: dict[str, tuple[tuple[re.Pattern[str], Replacement], ...]] = {
    "spasi-tanda": (
        (re.compile(rf"(?<={_WORD})[ \t]+([,;:.!?])(?![,;:.!?])(?=[ \t\r\n]|\Z)"), lambda m: m[1]),
    ),
    "spasi-sesudah": (
        (re.compile(rf"(?<={_WORD}{{2}})[,;](?={_WORD}{{2}})"), lambda m: m[0] + " "),
    ),
    "spasi-ganda": ((re.compile(rf"(?<={_WORD}) {{2,}}(?={_WORD})"), lambda _: " "),),
    "kata-berulang": (
        (
            re.compile(
                rf"{_BEFORE}(?!(?:had|that)[ \t])({_WORD}{{2,}})[ \t]+\1{_AFTER}", re.IGNORECASE
            ),
            lambda _: None,
        ),
    ),
    "angka": (
        (re.compile(rf"(?<=\d)[ \t]+%(?!\w|[ \t]+(?:\d|{_WORD}(?!\w)))"), lambda _: "%"),
        (
            re.compile(rf"{_BEFORE}([12]\d{{3}})['\u2019]([aA][nN]){_AFTER}"),
            lambda m: f"{m[1]}-{m[2]}",
        ),
        (
            re.compile(rf"{_BEFORE}([1-9]\d*)x(?=[ \t]+lebih{_AFTER})", re.IGNORECASE),
            lambda m: f"{m[1]} kali",
        ),
    ),
    "gaya-tanda-pisah": ((re.compile("\u2014"), lambda _: None),),
    "gaya-elipsis": ((re.compile(rf"(?<={_WORD})\.{{3}}(?![\d.])"), lambda _: "…"),),
}


def _adapt_case(value: str, replacement: str) -> str | None:
    if value.islower():
        return replacement
    if value.isupper():
        return replacement.upper()
    if value[0].isupper() and value[1:].islower():
        return replacement[0].upper() + replacement[1:]
    return None


@cache
def _literal_pattern(keys: tuple[str, ...]) -> re.Pattern[str]:
    choices = [
        re.escape(word).replace(r"\ ", "[ \t]+")
        for word in sorted(keys, key=lambda w: (-len(w), w))
    ]
    return re.compile(rf"{_BEFORE}(?<!\w\.)(?:{'|'.join(choices)}){_AFTER}(?!\.\w)", re.IGNORECASE)


def _literal_findings(
    text: str, words: Mapping[str, str], ignored: frozenset[str] = frozenset()
) -> Iterator[tuple[int, int, str, str | None]]:
    if not words:
        return
    for match in _literal_pattern(tuple(sorted(words))).finditer(text):
        if any(
            0 <= index < len(text) and category(text[index]).startswith("M")
            for index in (match.start() - 1, match.end())
        ):
            continue
        spelling = match[0]
        key = " ".join(spelling.lower().split())
        target = words.get(key)
        if target is not None and key not in ignored and key != target:
            yield *match.span(), f"{spelling!r} → {target!r}", _adapt_case(spelling, target)


def check_text(
    text: str,
    *,
    markdown: bool = True,
    severities: Mapping[str, Severity] | None = None,
    ignore_words: frozenset[str] = frozenset(),
    extra_words: Mapping[str, str] | None = None,
) -> list[Finding]:
    """Return findings ordered by source position; offsets are Unicode code points."""
    masked = mask_text(text, markdown=markdown)
    suppressed: set[tuple[int, str]] = set()
    breaks = [match.end() for match in _NEWLINE.finditer(text)]
    for directive in masked.directives:
        line = bisect_right(breaks, directive.offset)
        unknown = set(directive.rules) - RULES.keys()
        if not directive.rules or unknown:
            detail = ", ".join(sorted(unknown)) if unknown else "format tidak valid"
            raise DirectiveError(f"baris {line + 1}: pengecualian ejaan: {detail}")
        suppressed.update((line, rule) for rule in directive.rules)

    findings = []
    for name, rule in RULES.items():
        severity = severities.get(name, rule.default) if severities is not None else rule.default
        if severity == "off":
            continue
        if name == "kata-baku":
            candidates = _literal_findings(
                masked.text, dict(standard_words()) | (extra_words or {}), ignore_words
            )
        elif name in _LITERALS:
            candidates = _literal_findings(masked.text, _LITERALS[name])
        else:
            candidates = (
                (*match.span(), rule.description, replace(match))
                for pattern, replace in _PATTERNS[name]
                for match in pattern.finditer(masked.text)
            )
        for start, end, message, replacement in candidates:
            line = bisect_right(breaks, start)
            if (line, name) in suppressed:
                continue
            line_start = breaks[line - 1] if line else 0
            if markdown and replacement is not None:
                if (
                    INDENTED_CODE.match(text, line_start)
                    or _ATX_HEADING.match(text, line_start)
                    or (line < len(breaks) and _SETEXT_UNDERLINE.match(text, breaks[line]))
                ):
                    replacement = None
            findings.append(Finding(name, severity, start, end, message, replacement))
    return sorted(findings, key=lambda finding: (finding.start, finding.end, finding.rule))
