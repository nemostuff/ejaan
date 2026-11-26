# Batasan v0.1

- Pemeriksaan bersifat deterministik. Tidak ada analisis tata bahasa, deteksi
  bahasa, stemming, atau koneksi jaringan.
- Markdown diperiksa sebagai teks dengan rentang sintaks yang dilindungi.
  Blok kode berindentasi belum dikenali. Untuk kode yang tidak boleh diperiksa,
  gunakan fence.
- Sintaks LaTeX sederhana di Markdown dilindungi. Dokumen `.tex` utuh belum
  didukung. Tanda `%` yang mengawali baris Markdown dianggap komentar TeX.
- Baris dan kolom dihitung mulai dari satu. Kolom dihitung dalam code point
  Unicode; editor yang memakai UTF-16 dapat menghitungnya berbeda.

## Pengecualian per baris

Di Markdown, tambahkan komentar satu baris dengan daftar ID aturan yang
dipisahkan koma. Komentar berikut hanya berlaku pada baris tempatnya ditulis:

```markdown
Judul arsip: Praktek Kerja. <!-- ejaan: ignore=kata-baku,spasi-tanda -->
```

Temuan yang dimulai pada baris tersebut dikeluarkan dari laporan dan auto-fix.
Beberapa komentar pada satu baris digabung. Tidak ada wildcard atau
pengecualian untuk baris berikutnya. Spasi di sekitar koma dan `=` opsional.
Komentar di dalam kode, frontmatter, matematika, atau komentar lain tidak
berlaku. Directive yang salah format atau memuat ID tak dikenal dilaporkan
sebagai kesalahan input dan berkas itu tidak diubah. Di `.txt`, gunakan
konfigurasi atau `--ignore`.
