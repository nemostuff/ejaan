# Changelog

## 0.1.1 (belum dirilis)

- Perbaiki pemeriksaan metadata berkas pada Windows. Pemeriksaan sebelum
  auto-fix membandingkan metadata path dan descriptor secara terpisah agar
  perubahan berkas tetap terdeteksi.

## 0.1.0

- Pemeriksaan ejaan untuk Markdown dan teks UTF-8.
- Sembilan aturan aktif, dua aturan gaya pilihan, serta pengecualian per baris.
- Pratinjau diff, auto-fix satu lintasan, dan keluaran teks, JSON, serta GitHub.
- Auto-fix mempertahankan anchor judul Markdown dan menolak berkas dengan hard link.
