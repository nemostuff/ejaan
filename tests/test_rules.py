import csv
from datetime import date
from importlib.resources import files

import pytest

from ejaan import Finding, check_text
from ejaan.data import WORD_FORM, standard_words
from ejaan.fix import apply_fixes
from ejaan.rules import RULES, DirectiveError


@pytest.mark.parametrize(
    ("rule", "wrong", "right"),
    [
        ("kata-baku", "Praktek ANALISA", "Praktik ANALISIS"),
        ("kata-depan", "dirumah", "di rumah"),
        ("partikel-pun", "meski pun", "meskipun"),
        ("akhiran-nya", "hasil nya", "hasilnya"),
        ("spasi-tanda", "kata , ini", "kata, ini"),
        ("spasi-sesudah", "satu,dua", "satu, dua"),
        ("spasi-ganda", "dua  kata", "dua kata"),
        ("kata-berulang", "yang yang", "yang"),
        ("angka", "50 % dan 1990'an, 3x lebih", "50% dan 1990-an, 3 kali lebih"),
        ("gaya-tanda-pisah", "Ini\u2014itu.", "Ini: itu."),
        ("gaya-elipsis", "Nanti...", "Nanti…"),
    ],
)
def test_rules(rule, wrong, right):
    settings = {name: "warn" if name == rule else "off" for name in RULES}
    findings = check_text(wrong, severities=settings)
    assert findings and all(finding.rule == rule for finding in findings)
    assert not check_text(right, severities=settings)
    fixed = apply_fixes(wrong, findings)
    assert fixed == (right if RULES[rule].fixable else wrong)


def test_default_rule_count():
    assert sum(rule.default != "off" for rule in RULES.values()) == 9
    assert {name for name, rule in RULES.items() if rule.default == "off"} == {
        "gaya-tanda-pisah",
        "gaya-elipsis",
    }


def test_literal_data():
    data_file = files("ejaan").joinpath("data", "kata-baku.tsv")
    with data_file.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    assert len(rows) == len(standard_words()) >= 60
    for row in rows:
        wrong, right = row["salah"], row["baku"]
        assert row.keys() == {"salah", "baku", "jenis", "sumber", "catatan"}
        assert row["jenis"] in {"kata", "frasa"}
        assert row["sumber"] == f"KBBI:{wrong}"
        assert date.fromisoformat(row["catatan"])
        assert all(WORD_FORM.fullmatch(form) and form.islower() for form in (wrong, right))
        assert right not in standard_words()
        assert apply_fixes(wrong, check_text(wrong)) == right
        assert not check_text(right)


def test_false_positives_and_markdown_syntax():
    text = (
        "Rubah itu bisa hidup di lahan yang sarat semak.\n"
        "Aku belum pernah mendengar apa pun, sekali pun. Ia mau pun kita belum tentu.\n"
        "Nilainya 7,5, pukul 09:30, Rp5.000,00, 3x4, 9 % 2 dan tahun 1990-an.\n"
        "The survey results are in. Read the README for details.\n"
        "[Teks](https://site.test/praktek) dan `Praktek`.\n"
        "[Praktek][] dan [Praktek] serta &copy;berlaku.\n"
        "[Praktek]: /arsip\n"
        "### Judul\n> kutipan\n| --- | --- |\n- item  \n"
        "Ini\u2014itu... dan panduan-menulis-praktek."
    )
    assert not check_text(text)


def test_visible_link_label_and_combining_mark():
    text = "[Praktek](dokumen.md) dan praktek\u0301"
    assert apply_fixes(text, check_text(text)) == "[Praktik](dokumen.md) dan praktek\u0301"


def test_suppression_stays_on_line_and_does_not_enable_a_rule():
    text = (
        "Praktek , ini <!-- ejaan: ignore=kata-baku -->\r\n"
        "Praktek , ini <!-- ejaan: ignore=kata-baku --> <!-- ejaan: ignore=spasi-tanda -->\r"
        "Praktek `<!-- ejaan: ignore=kata-baku -->`\n"
    )
    findings = check_text(text)
    assert [finding.rule for finding in findings] == ["spasi-tanda", "kata-baku"]
    assert apply_fixes(text, findings) == text.replace("Praktek , ini", "Praktek, ini", 1).replace(
        "Praktek `", "Praktik `"
    )


@pytest.mark.parametrize("body", ["ignore=typo", "ignore=", "ignore=angka,", "skip=angka"])
def test_bad_suppression(body):
    with pytest.raises(DirectiveError, match="baris 2"):
        check_text(f"judul\r\npraktek <!-- ejaan: {body} -->")


def test_mixed_case_and_indented_markdown_are_report_only():
    text = "prakTek\n    praktek\n-     praktek\n>     praktek"
    findings = check_text(text)
    assert len(findings) == 4 and all(item.replacement is None for item in findings)
    assert check_text("    praktek", markdown=False)[0].replacement == "praktik"


@pytest.mark.parametrize("heading", ["# Praktek", "Praktek\n======", "> ## Praktek", "- # Praktek"])
def test_fix_preserves_heading_anchors(heading):
    text = f"{heading}\n\n[Tautan](#praktek)\n\nPraktek dilanjutkan besok."
    findings = check_text(text)
    assert [item.replacement for item in findings] == [None, "Praktik"]
    assert apply_fixes(text, findings) == text.replace("Praktek dilanjutkan", "Praktik dilanjutkan")


def test_programming_modulo_operand_is_not_a_percentage():
    assert not check_text("Hitung 10 % x atau 10 % 3.")
    assert apply_fixes("Galat 10 % dari nilai.", check_text("Galat 10 % dari nilai.")) == (
        "Galat 10% dari nilai."
    )


def test_notation_and_grammatical_english_repetition():
    assert not check_text("Koordinat x,y,z memakai komponen R,G,B.")
    assert not check_text("They had had the same setup. We know that that will work.")


def test_literal_rules_do_not_rewrite_dotted_identifiers_or_filenames():
    text = "Baca praktek.csv dari modul arsip.praktek. Praktek selesai."
    assert apply_fixes(text, check_text(text)) == (
        "Baca praktek.csv dari modul arsip.praktek. Praktik selesai."
    )


def test_fix_prefers_leftmost_then_longest():
    findings = [
        Finding("a", "warn", 0, 1, "", "x"),
        Finding("b", "warn", 0, 3, "", "abc"),
        Finding("a", "warn", 1, 4, "", "y"),
        Finding("a", "warn", 4, 5, "", "z"),
    ]
    assert apply_fixes("12345", findings) == "abc4z"


def test_fix_idempotent_on_combined_findings():
    text = "Praktek , meski  pun hasil nya cukup,baik dan 50 % benar."
    fixed = apply_fixes(text, check_text(text))
    assert fixed == "Praktik, meskipun hasilnya cukup, baik dan 50% benar."
    assert apply_fixes(fixed, check_text(fixed)) == fixed
