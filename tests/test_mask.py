import random
import re

import pytest

from ejaan.mask import Directive, mask_text


@pytest.mark.parametrize(
    ("text", "protected"),
    [
        ("awal\n````py\nsalah\n```\nsalah\n`````\nakhir", "````py\nsalah\n```\nsalah\n`````"),
        ("awal\r\n> ~~~\rsalah\n> ~~~~\rakhir", "> ~~~\rsalah\n> ~~~~"),
        ("awal\n```text\nsalah", "```text\nsalah"),
        ("awal ``salah `\r\nsalah`` akhir", "``salah `\r\nsalah``"),
        ("awal\n```salah```\nakhir", "```salah```"),
        ("---\r\nsalah: true\n---\nakhir", "---\r\nsalah: true\n---"),
        ("---\r\nsalah: true\n...\nakhir", "---\r\nsalah: true\n..."),
        ("+++\rsalah = true\r+++\rakhir", "+++\rsalah = true\r+++"),
        ("awal <!-- salah\n```\nsalah --> akhir", "<!-- salah\n```\nsalah -->"),
        ('awal <a title="> salah">akhir', '<a title="> salah">'),
        ("awal <code>salah</code> akhir", "<code>salah</code>"),
        ("awal (https://ex.test/a(salah)), akhir", "https://ex.test/a(salah)"),
        ("awal <https://example.com/salah> akhir", "<https://example.com/salah>"),
        ("awal salah@example.com, akhir", "salah@example.com"),
        ('awal "salah"@example.com, akhir', '"salah"@example.com'),
        ("awal +salah@example.com, akhir", "+salah@example.com"),
        ("[awal](dir/a(salah).md) akhir", "](dir/a(salah).md)"),
        (
            '[awal](\r\n  /salah\n  "salah )"\n) akhir',
            '](\r\n  /salah\n  "salah )"\n)',
        ),
        ('[awal](<a)b> "salah ) salah") akhir', '](<a)b> "salah ) salah")'),
        ("[awal](path 'salah ) salah') akhir", "](path 'salah ) salah')"),
        ("[awal](path (salah (salah))) akhir", "](path (salah (salah)))"),
        ("[awal][salah] akhir", "][salah]"),
        ("awal\n[salah]: /url\nakhir", "[salah]: /url"),
        ('awal\n[salah]:\r\n  salah\r\n  "salah"\nakhir', '[salah]:\r\n  salah\r\n  "salah"'),
        ("awal\n| :--- | ---: |\nakhir", "| :--- | ---: |"),
        ("awal $salah$ akhir", "$salah$"),
        ("awal $$\nsalah\n$$ akhir", "$$\nsalah\n$$"),
        (r"awal \[salah\] akhir", r"\[salah\]"),
        (r"awal \(salah\) akhir", r"\(salah\)"),
        (r"awal \href{a{b}}{salah} akhir", r"\href{a{b}}{salah}"),
        (r"awal \cite{salah} akhir", r"\cite{salah}"),
        (r"awal \emph{akhir}", r"\emph"),
        ("awal\n% salah\nakhir", "% salah"),
        (
            "awal \\begin{lstlisting}\nsalah\n\\end{lstlisting} akhir",
            "\\begin{lstlisting}\nsalah\n\\end{lstlisting}",
        ),
        ("awal docs/salah.md akhir", "docs/salah.md"),
        ("awal <salah@example.com> akhir", "<salah@example.com>"),
    ],
)
def test_protected_spans(text, protected):
    replacement = re.sub(r"[^\r\n]", "\0", protected)
    assert mask_text(text).text == text.replace(protected, replacement, 1)


@pytest.mark.parametrize(
    "text", ["---\nBelum ditutup", "Bayar $10 dan $20 saja.", "Ini ` belum ditutup", "50 % valid"]
)
def test_unmatched_delimiters_and_currency_stay_visible(text):
    assert mask_text(text).text == text


def test_directives_only_in_real_comments():
    text = (
        "---\nx: <!-- ejaan: ignore=kata-baku -->\n---\n"
        "`<!-- ejaan: ignore=kata-baku -->`\n"
        "```\n<!-- ejaan: ignore=kata-baku -->\n```\n"
        "<!-- komentar <!-- ejaan: ignore=kata-baku -->\n"
        "salah <!-- ejaan: ignore = kata-baku, angka -->\n"
        "salah <!-- ejaan: ignore= -->"
    )
    assert mask_text(text).directives == (
        Directive(text.index("<!-- ejaan: ignore ="), ("kata-baku", "angka")),
        Directive(text.rindex("<!--"), ()),
    )


def test_plain_text_does_not_use_markdown_masking():
    text = "`salah` <!-- ejaan: ignore=angka --> https://ex.test/salah"
    result = mask_text(text, markdown=False)
    assert result.text == text[: text.index("https")] + "\0" * len("https://ex.test/salah")
    assert not result.directives


def test_preserves_offsets_and_line_endings():
    randomizer = random.Random(31)
    alphabet = " \t\ré\n😀`$%~-<>[]()\\'123"
    for _ in range(50):
        text = "".join(randomizer.choices(alphabet, k=200))
        masked = mask_text(text).text
        assert len(text) == len(masked)
        for original, char in zip(text, masked, strict=True):
            assert char == original or original not in "\r\n" and char == "\0"


def test_deep_quote_prefix_and_unclosed_link():
    prefix = "> " * 5_000
    assert mask_text(prefix + "akhir").text == prefix + "akhir"
    assert mask_text("[awal" + "](" * 10_000 + "\nakhir").text.endswith("\nakhir")


def test_missing_display_math_does_not_hide_subsequent_prose():
    text = "\\[ " * 30_000 + "akhir"
    assert mask_text(text).text == text
