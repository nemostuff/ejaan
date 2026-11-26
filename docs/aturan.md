# Aturan v0.1

| ID | Default | Auto-fix | Contoh |
| --- | --- | --- | --- |
| `kata-baku` | `error` | Ya | `praktek` → `praktik` |
| `kata-depan` | `error` | Ya | `dirumah` → `di rumah` |
| `partikel-pun` | `warn` | Ya | `meski pun` → `meskipun` |
| `akhiran-nya` | `warn` | Ya | `hasil nya` → `hasilnya` |
| `spasi-tanda` | `error` | Ya | `kata , ini` → `kata, ini` |
| `spasi-sesudah` | `error` | Ya | `satu,dua` → `satu, dua` |
| `spasi-ganda` | `warn` | Ya | `dua  kata` → `dua kata` |
| `kata-berulang` | `warn` | Tidak | `yang yang` dilaporkan untuk ditinjau |
| `angka` | `warn` | Ya | `50 %` → `50%`; `1990'an` → `1990-an`; `3x lebih` → `3 kali lebih` |
| `gaya-tanda-pisah` | `off` | Tidak | Menandai tanda pisah panjang |
| `gaya-elipsis` | `off` | Ya | `Nanti...` → `Nanti…` |

Jalankan `ejaan --explain ID` untuk penjelasan dan rujukan setiap aturan.
Aturan kata depan, akhiran `-nya`, dan partikel `pun` memakai daftar terbatas
berdasarkan [EYD V](https://ejaan.kemendikdasmen.go.id/eyd/). Bentuk seperti
`sekali pun`, `mau pun`, dan `adapun` tidak ditebak dari konteks. Aturan angka
tidak merapikan semua format bilangan, dan `spasi-sesudah` hanya menambah
spasi setelah koma atau titik koma yang langsung mengapit sekurangnya dua
huruf pada tiap sisi agar notasi seperti `x,y` tetap utuh. Opsi gaya
tidak menandakan bahwa bentuk asli dilarang oleh EYD.

## Menambah pasangan kata

Daftar ada di `src/ejaan/data/kata-baku.tsv`. Setiap pasangan menyimpan
baris `salah`, `baku`, `jenis`, `sumber`, dan `catatan`. `KBBI:<lema>` berarti
entri `/entri/<lema>` di [KBBI Daring](https://kbbi.kemendikdasmen.go.id/);
`catatan` memuat tanggal verifikasi.

Tambahkan pasangan hanya jika entri resmi merujuk ke bentuk baku tersebut.
Sertakan tautan dan tanggal verifikasi saat mengusulkan perubahan. Hindari
homograf atau bentuk yang sah dalam konteks lain, misalnya `rubah` dan `sarat`.
Bentuk berimbuhan harus diverifikasi dan ditulis eksplisit. Gunakan huruf
kecil; variasi kapitalisasi dideteksi saat pemeriksaan. Daftar ini tidak menyalin
isi definisi KBBI. Proyek ini tidak berafiliasi dengan Badan Bahasa.
