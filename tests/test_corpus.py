from pathlib import Path

import pytest

from ejaan import check_text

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
