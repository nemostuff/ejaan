from pathlib import Path

import pytest

from ejaan import check_text
from ejaan.cli import main

_CORPUS = Path(__file__).parent / "korpus"


@pytest.mark.parametrize("path", sorted((_CORPUS / "bersih").glob("*.md")))
def test_clean_corpus(path):
    assert not check_text(path.read_text(encoding="utf-8"))


def test_dirty_corpus_diagnostics():
    text = (_CORPUS / "kotor.md").read_text(encoding="utf-8")
    assert [(finding.rule, text[finding.start : finding.end]) for finding in check_text(text)] == [
        ("kata-baku", "Praktek"),
        ("spasi-tanda", " ,"),
        ("kata-depan", "dirumah"),
        ("spasi-sesudah", ","),
        ("partikel-pun", "meski pun"),
        ("akhiran-nya", "hasil nya"),
        ("spasi-ganda", "  "),
        ("kata-berulang", "yang yang"),
        ("angka", " %"),
    ]


def test_practical_report_cli_fixes_prose_and_leaves_structure(tmp_path):
    source = (_CORPUS / "praktikum.md").read_bytes()
    path = tmp_path / "praktikum.md"
    path.write_bytes(source)
    expected = (
        source.replace(b"Praktek pengukuran", b"Praktik pengukuran")
        .replace(b"dikantor", b"di kantor")
        .replace(b"Meski pun", b"Meskipun")
        .replace(b"10 %", b"10%")
        .replace(b"hasil nya", b"hasilnya")
    )
    assert main(["--no-config", str(path), "--diff"]) == 1
    assert path.read_bytes() == source
    assert main(["--no-config", str(path), "--fix"]) == 0
    assert path.read_bytes() == expected
    assert main(["--no-config", str(path), "--fix"]) == 0
    assert path.read_bytes() == expected
