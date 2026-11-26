# Kontribusi

Untuk melaporkan false positive, sertakan ID aturan, versi `ejaan`, dan contoh
pendek yang bisa dijalankan tanpa menyertakan dokumen pribadi. Tunjukkan
bagian yang semestinya dibiarkan utuh.

Untuk menambah pasangan kata, ikuti [panduan data](docs/aturan.md#menambah-pasangan-kata).
Sertakan rujukan resmi dan tanggal verifikasi. Jika bentuk itu sah dalam
konteks lain, utamakan menghindari false positive.

```sh
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked ejaan
```

Tambahkan tes regresi saat memperbaiki perilaku. Sebutkan aturan yang terkait
dan pisahkan perubahan yang tidak bergantung satu sama lain.
