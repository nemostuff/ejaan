# Batasan v0.1

- Pemeriksaan bersifat deterministik. Tidak ada analisis tata bahasa, deteksi
  bahasa, stemming, atau koneksi jaringan.
- Markdown diperiksa sebagai teks dengan rentang sintaks yang dilindungi.
  Blok kode berindentasi belum dikenali sepenuhnya; baris yang mirip blok kode
  berindentasi boleh dilaporkan, tetapi tidak diubah otomatis. Untuk kode yang
  tidak boleh diperiksa, gunakan fence.
- Tujuan tautan dan ID referensi dilindungi. Teks dalam kurung siku yang bisa
  menjadi ID referensi dilewati. Judul Markdown yang dikenali hanya
  dilaporkan agar anchor yang dibuat renderer tetap berlaku.
- Sintaks LaTeX sederhana di Markdown dilindungi. Dokumen `.tex` utuh belum
  didukung. Tanda `%` yang mengawali baris Markdown dianggap komentar TeX.
- Ejaan tidak dideteksi berdasarkan bahasa dokumen. Kutipan, nama, atau istilah
  khusus yang sama dengan salah satu bentuk terdaftar dapat ikut ditandai.
  Gunakan `--diff` atau tambahkan pengecualian sebelum menerapkan perubahan.
- Bentuk dengan huruf besar dan kecil yang bercampur, misalnya `prakTek`,
  dilaporkan tanpa perbaikan. Kata berulang juga hanya dilaporkan, karena
  pengulangan bisa disengaja.
- Tulis contoh kode dan data teknis dengan backtick atau fence. Tanda baca
  dalam CSV, ekspresi yang ditulis sebagai prosa, atau nama teknis yang mirip
  kata biasa bisa dianggap temuan.
- Auto-fix menolak hard link dan mendeteksi perubahan berkas sebelum
  penggantian atomik. Pemeriksaan ini bukan penguncian terhadap proses lain;
  hindari menulis berkas yang sama secara bersamaan.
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
