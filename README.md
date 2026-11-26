# ejaan

Pemeriksa ejaan bahasa Indonesia untuk Markdown dan teks biasa. Berjalan
offline, tanpa dependensi runtime, dengan aturan yang bisa diperiksa sumbernya.

## Instal dari PyPI

Butuh Python 3.11+. Paket tersedia di [PyPI](https://pypi.org/project/ejaan/);
catatan dan berkas rilis tersedia di [GitHub Releases](https://github.com/nemostuff/ejaan/releases).

```sh
uvx ejaan laporan.md
```

Untuk memasang command `ejaan`, pilih `uv tool install ejaan` atau
`pipx install ejaan`, lalu jalankan:

```sh
ejaan laporan.md
```

Contoh: jika `laporan.md` berisi `Praktek dilakukan dirumah.`, hasilnya:

```text
laporan.md:1:1  error  kata-baku  'Praktek' → 'praktik'
laporan.md:1:19  error  kata-depan  'dirumah' → 'di rumah'
2 masalah (2 error, 0 warn) dalam 1 berkas.
2 temuan dapat diperbaiki dengan ejaan --fix.
```

```sh
ejaan laporan.md --diff
ejaan laporan.md --fix
ejaan --list-rules
ejaan --explain kata-depan
```

## Coba dari repo

Dari checkout repo, gunakan [uv](https://docs.astral.sh/uv/) untuk memasang
dependensi pengembangan dan menjalankan `ejaan` dari source:

```sh
uv sync --locked
uv run --locked ejaan README.md docs
```

## Aturan dan konfigurasi

Ada [sembilan aturan aktif](docs/aturan.md) untuk bentuk baku, penulisan kata,
spasi, pengulangan kata, dan angka. Dua aturan gaya bersifat pilihan.
Gunakan `--ignore kata-berulang` untuk mematikan sebuah aturan atau
`--select kata-baku,kata-depan` untuk membatasi pemeriksaan.

Contoh `ejaan.toml`:

```toml
include = ["README.md", "docs"]
exclude = ["docs/arsip", "vendor"]

[rules]
kata-berulang = "off"
gaya-elipsis = "warn"

[words]
ignore = ["praktek"]
extra = { ciluk = "cilukba" }
```

Konfigurasi dicari dari direktori kerja ke atas sampai batas repo Git.
`ejaan.toml` diutamakan atas `[tool.ejaan]` dalam `pyproject.toml` di
direktori yang sama. `include` hanya dipakai jika tidak ada path di command
line. `exclude` berlaku juga pada path eksplisit dan menerima nama komponen
atau awalan path relatif terhadap direktori konfigurasi, tanpa glob.
`--config PATH` memilih berkas tertentu dan `--no-config` menonaktifkannya.
`--ignore` menang atas `--select`; `--select` tidak mengaktifkan aturan `off`.
Gunakan [pengecualian Markdown](docs/batasan.md#pengecualian-per-baris)
untuk kutipan atau nama yang perlu dipertahankan pada satu baris.

## Berkas dan exit code

Tanpa path atau `include`, `ejaan` mulai dari direktori kerja. Pemindaian
direktori mencari `.md`, `.markdown`, `.mdown`, dan `.txt`. Berkas eksplisit
dengan ekstensi lain diperiksa sebagai teks biasa. Berkas harus berformat
UTF-8; berkas biner dan berkas di atas 1 MiB dilewati. Gunakan `-v` untuk
melihat alasannya. Symlink tidak dipindai saat menelusuri direktori. Symlink
ke berkas yang disebut eksplisit diikuti; `--fix` menulis targetnya.

| Exit code | Arti |
| --- | --- |
| `0` | Tidak ada temuan |
| `1` | Ada temuan, termasuk peringatan; pada `--diff` juga jika ada perubahan yang diusulkan |
| `2` | Argumen, konfigurasi, pengecualian, atau pembacaan/penulisan gagal; juga jika tidak ada berkas yang dapat diperiksa |

`--fix` melakukan satu lintasan dan memeriksa hasilnya kembali. UTF-8 BOM,
line ending, dan mode berkas dipertahankan. `--diff` membuat pratinjau tanpa
menulis berkas. Lihat [batasan auto-fix](docs/batasan.md).

## Integrasi dan kontribusi

Untuk anotasi GitHub Actions, jalankan `uv run --locked ejaan --format github README.md docs`
setelah menyiapkan uv dan menjalankan `uv sync --locked`. `--format json`
menghasilkan keluaran terstruktur versi 1. Hook `pre-commit` yang
disediakan bernama `ejaan` dan `ejaan-fix`; gunakan URL repo ini dan sebuah tag
sebagai `rev`.

```sh
uv run ruff check
uv run ruff format --check
uv run pytest
uv build
```

Untuk melaporkan false positive atau mengusulkan pasangan kata, lihat
[panduan kontribusi](CONTRIBUTING.md).
Lisensi: [MIT](LICENSE).

Rilis memakai workflow `Release` yang dijalankan manual dari `main` untuk
tag versi yang sudah ada, setelah CI untuk commit rilis lulus. Publikasi
memakai Trusted Publishing dengan environment `pypi`. Setelah publikasi,
jalankan workflow `PyPI smoke` dengan nomor versi tanpa awalan `v` untuk
menguji paket yang terbit di Linux, Windows, dan macOS.
