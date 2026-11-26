import codecs
import json
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from ejaan import Finding
from ejaan.cli import _read, main
from ejaan.fix import write_atomic
from ejaan.report import FileReport, render


@pytest.fixture(autouse=True)
def clean_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()


def test_normal_entrypoint_and_rule_listing():
    process = subprocess.run(
        [sys.executable, "-m", "ejaan", "--list-rules"], capture_output=True, text=True, check=True
    )
    assert len(process.stdout.splitlines()) == 11
    assert "gaya-elipsis" in process.stdout


def test_json_positions_and_order(capsys):
    Path("z.md").write_text("di rumah")
    Path("a.md").write_bytes("😀 Praktek\r\nhasil nya\rijin".encode())
    assert main(["--format", "json"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["version"] == 1
    assert [file["path"] for file in output["files"]] == ["a.md", "z.md"]
    first, second, third = output["files"][0]["findings"]
    assert (first["line"], first["column"], first["end_column"], first["start"]) == (1, 3, 10, 2)
    assert (second["line"], second["column"], third["line"], third["column"]) == (2, 1, 3, 1)
    assert output["summary"] == {"files": 2, "error": 2, "warn": 1, "fixable": 3}


def test_github_escapes_commands_in_paths_and_values():
    result = render(
        [
            FileReport(
                "name,:%.md\r\n",
                "x",
                [Finding("angka", "warn", 0, 1, "10 %\r\n::error::injected\x1b")],
            )
        ],
        "github",
    )
    assert result == (
        "::warning file=name%2C%3A%25.md%0D%0A,line=1,col=1,endLine=1,endColumn=2,"
        "title=ejaan/angka::10 %25%0D%0A::error::injected?"
    )


def test_terminal_text_replaces_controls():
    result = render(
        [FileReport("name\x1b.md", "x", [Finding("angka", "warn", 0, 1, "\u202emessage\n")])],
        "text",
    )
    assert "name?.md:1:1  warn  angka  ?message?" in result


@pytest.mark.parametrize("path", ["::notice::x.md", "  ::notice::x.md"])
def test_text_path_cannot_start_a_github_command(path):
    output = render([FileReport(path, "x", [Finding("angka", "warn", 0, 1, "x")])], "text")
    assert output.startswith(f"./{path}:1:1")


def test_legacy_command_is_neutralized_without_changing_json_data():
    path = "docs/x##[error]payload.md"
    reports = [FileReport(path, "x", [Finding("angka", "warn", 0, 1, "x")])]
    for format_name in ("text", "github", "json"):
        assert "##[" not in render(reports, format_name)
    assert json.loads(render(reports, "json"))["files"][0]["path"] == path


def test_diff_context_does_not_emit_legacy_commands(capsys):
    Path("contoh.txt").write_text("##[error]lampiran\npraktek\n", encoding="utf-8")
    assert main(["--diff"]) == 1
    output = capsys.readouterr().out
    assert "##[" not in output and "+praktik" in output


def test_fix_preserves_bom_line_endings_and_mode():
    path = Path("skripsi ü.md")
    path.write_bytes(codecs.BOM_UTF8 + b"Praktek\r\nhasil nya\nijin\r50 %")
    if os.name != "nt":
        path.chmod(0o640)
    assert main([str(path), "--fix"]) == 0
    assert path.read_bytes() == codecs.BOM_UTF8 + b"Praktik\r\nhasilnya\nizin\r50%"
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert main([str(path), "--fix"]) == 0


def test_warn_remains_after_fix_and_diff_does_not_write(capsys):
    path = Path("contoh.txt")
    path.write_bytes(b"Praktek yang yang")
    assert main([str(path), "--diff"]) == 1
    diff = capsys.readouterr().out
    assert "--- a/contoh.txt\n+++ b/contoh.txt\n" in diff
    assert "+Praktik yang yang\n\\ No newline at end of file\n" in diff
    assert path.read_bytes() == b"Praktek yang yang"
    assert main([str(path), "--fix"]) == 1
    assert path.read_bytes() == b"Praktik yang yang"


def test_diff_preserves_tabs_in_context(capsys):
    Path("test.txt").write_bytes(b"\tkonteks\nPraktek\n")
    assert main(["--diff"]) == 1
    assert " \tkonteks\n" in capsys.readouterr().out


def test_missing_invalid_and_empty_paths(capsys):
    assert main([]) == 2
    assert "tidak ada berkas" in capsys.readouterr().err
    Path("bad.md").write_bytes(b"\xff")
    Path("has-findings.md").write_text("praktek")
    assert main(["bad.md", "missing.txt", "has-findings.md"]) == 2
    output = capsys.readouterr()
    assert "has-findings.md" in output.out
    assert "bad.md" in output.err and "missing.txt" in output.err


def test_directory_discovery_and_explicit_extension(capsys):
    Path("vendor").mkdir()
    Path("vendor/test.md").write_text("praktek")
    Path("skip.md").write_bytes(b"\0praktek")
    Path("big.md").write_bytes(b"a" * (1024 * 1024 + 1))
    Path("other.csv").write_text("praktek")
    assert main(["-v"]) == 2
    output = capsys.readouterr()
    assert all(name in output.err for name in ("vendor", "skip.md", "big.md"))
    assert main(["other.csv"]) == 1


def test_symlink_discovery_and_explicit_file():
    target = Path("target.dat")
    target.write_text("praktek")
    link = Path("link.md")
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlink tidak tersedia")
    assert main([]) == 2
    assert main([str(link), "--fix"]) == 0
    assert link.is_symlink() and target.read_text() == "praktik"


def test_read_only_file_is_not_replaced():
    path = Path("read-only.md")
    path.write_text("praktek")
    path.chmod(0o444)
    try:
        assert main([str(path), "--fix"]) == 2
        assert path.read_text() == "praktek"
    finally:
        path.chmod(0o644)


def test_atomic_write_detects_changed_file():
    path = Path("watched.md")
    path.write_text("praktek")
    _, original = _read(path)
    path.write_text("edited by user")
    with pytest.raises(OSError, match="berkas berubah"):
        write_atomic(path, b"praktik", original)
    assert path.read_bytes() == b"edited by user"
    assert sorted(p.name for p in path.parent.iterdir()) == [".git", "watched.md"]


def test_atomic_write_checks_descriptor_when_path_snapshot_is_unchanged(monkeypatch):
    path = Path("watched.md")
    path.write_bytes(b"praktek")
    _, original = _read(path)
    path.write_bytes(b"edited by user")
    real_lstat = Path.lstat
    monkeypatch.setattr(
        Path, "lstat", lambda item: original.path_stat if item == path else real_lstat(item)
    )
    with pytest.raises(OSError, match="berkas berubah"):
        write_atomic(path, b"praktik", original)
    assert path.read_bytes() == b"edited by user"
    assert sorted(item.name for item in path.parent.iterdir()) == [".git", "watched.md"]


@pytest.mark.parametrize("suffix", [".md", ".cmd"])
def test_fix_accepts_different_path_and_descriptor_metadata(monkeypatch, suffix):
    path = Path("laporan" + suffix)
    path.write_bytes(b"praktek")
    original_fstat = os.fstat

    def descriptor_stat(fd):
        result = original_fstat(fd)
        mode = result.st_mode ^ stat.S_IXUSR if suffix == ".cmd" else result.st_mode
        return os.stat_result(
            (mode, *tuple(result)[1:]),
            {"st_mtime_ns": result.st_mtime_ns, "st_ctime_ns": result.st_ctime_ns + 1_000},
        )

    monkeypatch.setattr(os, "fstat", descriptor_stat)
    assert main(["--no-config", str(path), "--fix"]) == 0
    assert path.read_bytes() == b"praktik"


def test_read_rejects_different_file_at_open(monkeypatch):
    path = Path("watched.md")
    path.write_bytes(b"praktek")
    replacement = Path("replacement.md")
    replacement.write_bytes(b"analisa")
    real_open = os.open

    def replace_then_open(name, flags):
        replacement.replace(name)
        return real_open(name, flags)

    monkeypatch.setattr(os, "open", replace_then_open)
    with pytest.raises(OSError, match="berkas berubah sebelum dibaca"):
        _read(path)
    assert path.read_bytes() == b"analisa"


def test_fix_refuses_to_break_hard_links(capsys):
    source = Path("orig.md")
    alias = Path("alias.md")
    source.write_bytes(b"praktek")
    try:
        os.link(source, alias)
    except OSError:
        pytest.skip("hard link tidak tersedia")
    assert main([str(alias), "--fix"]) == 2
    assert "hard link" in capsys.readouterr().err
    assert source.samefile(alias) and alias.read_bytes() == b"praktek"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="butuh FIFO POSIX")
def test_reader_rejects_fifo_swapped_after_stat(monkeypatch, capsys):
    path = Path("salah.md")
    path.write_bytes(b"praktek")
    real_open = os.open

    def replace_then_open(name, flags):
        name.unlink()
        os.mkfifo(name)
        assert flags & os.O_NONBLOCK
        return real_open(name, flags)

    monkeypatch.setattr(os, "open", replace_then_open)
    assert main([str(path)]) == 2
    assert "berkas berubah sebelum dibaca" in capsys.readouterr().err


def test_invalid_suppression_blocks_edits_even_if_other_files_are_fixed(capsys):
    bad = Path("bad.md")
    bad.write_text("praktek <!-- ejaan: ignore=kata-tipu -->")
    good = Path("good.md")
    good.write_text("praktek")
    assert main(["--fix"]) == 2
    assert good.read_text() == "praktik"
    assert bad.read_text().startswith("praktek")
    assert "baris 1" in capsys.readouterr().err


def test_config_discovery_and_precedence(monkeypatch):
    Path("ejaan.toml").write_text(
        'include = ["docs"]\nexclude = ["docs/arsip", "vendor"]\n'
        '[rules]\n"kata-berulang" = "off"\n'
        '[words]\nignore = ["praktek"]\nextra = { ciluk = "cilukba" }\n'
    )
    Path("docs/arsip").mkdir(parents=True)
    Path("docs/arsip/old.md").write_text("analisa")
    Path("docs/book.md").write_text("praktek yang yang ciluk")
    Path("root.md").write_text("praktek yang yang")
    monkeypatch.chdir("docs")
    assert main(["--select", "kata-baku", "--ignore", "kata-baku"]) == 0
    assert main(["--fix"]) == 0
    assert Path("book.md").read_text() == "praktek yang yang cilukba"
    assert Path("arsip/old.md").read_text() == "analisa"
    assert main(["../root.md", "--no-config"]) == 1
    assert main(["../root.md"]) == 0
    assert main(["arsip/old.md"]) == 2


def test_explicit_config_normalizes_parent_components():
    Path("docs").mkdir()
    Path("old.md").write_text("praktek")
    Path("valid.md").write_text("praktik")
    Path("ejaan.toml").write_text('exclude = ["old.md"]\n')
    assert main(["--config", "docs/../ejaan.toml"]) == 0


def test_options_can_appear_between_paths():
    for name in ("a.md", "b.md"):
        Path(name).write_bytes(b"praktek")
    assert main(["a.md", "--fix", "b.md"]) == 0
    assert Path("a.md").read_bytes() == Path("b.md").read_bytes() == b"praktik"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="butuh FIFO POSIX")
def test_config_rejects_fifo(capsys):
    os.mkfifo("ejaan.toml")
    assert main([]) == 2
    assert "konfigurasi bukan berkas biasa" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("config", "message"),
    [
        ("[rules\n", "ejaan.toml"),
        ('[rules]\n"kata-baku" = "warning"', "error, warn, atau off"),
        ('[rules]\n"kata-bak" = "warn"', "maksud Anda 'kata-baku'"),
        ("foo = 1", "kunci tak dikenal"),
        ('[words]\nextra = { salah = "baik\\nbaru" }', "words.extra.salah"),
    ],
)
def test_invalid_config(config, message, capsys):
    Path("ejaan.toml").write_text(config)
    assert main([]) == 2
    assert message in capsys.readouterr().err


def test_pyproject_can_enable_an_optional_rule_and_no_network(monkeypatch):
    def forbidden(*args, **keywords):
        raise AssertionError("koneksi jaringan tidak diizinkan")

    monkeypatch.setattr(socket, "socket", forbidden)
    Path("pyproject.toml").write_text('[tool.ejaan.rules]\n"gaya-elipsis" = "warn"\n')
    path = Path("test.md")
    path.write_bytes(b"Kalimat...")
    assert main([str(path), "--select", "gaya-elipsis", "--no-config"]) == 0
    assert main([str(path), "--select", "gaya-elipsis", "--fix"]) == 0
    assert path.read_bytes() == "Kalimat…".encode()
