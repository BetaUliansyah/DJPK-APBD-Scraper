# Info Terbaru
Website DJPK akan otomatis berubah menjadi mode maintenance jika kita melakukan requests terlalu banyak dalam rentang waktu yang singkat. Solusinya, ambil data dari web Jaga.id yang tidak membatasi requests. Selain itu, response sudah dalam bentuk json. Silakan gunakan [jaga-apbd-scraper](https://github.com/BetaUliansyah/jaga-apbd-scraper) atau jaga-tkdd-scraper (under development).

# Sumber data
Data diambil dari halaman [Data APBD DJPK](https://djpk.kemenkeu.go.id/portal/data/apbd) dengan parameter berikut:

```
https://djpk.kemenkeu.go.id/portal/data/apbd?periode={bulan}&tahun={tahun}&provinsi={kode_provinsi}&pemda={kode_pemda}
```

Berbeda dengan data TKDD, data APBD memiliki parameter `periode`, yaitu bulan batas (*cut off*) data realisasi:

| Tahun | Periode yang tersedia | Jumlah periode |
|---|---|---:|
| 2011–2022 | Desember (`12`) | 1 |
| 2023–2026 | Januari (`1`) sampai Desember (`12`) | 12 |

Nilai anggaran sama untuk setiap periode, sedangkan nilai realisasi bersifat kumulatif sampai bulan periode tersebut. Semua nilai dalam miliar rupiah (satuan `M` di situs DJPK).

## Catatan untuk tahun anggaran berjalan
File `data-apbd-{tahun}.csv` untuk tahun berjalan (saat ini 2026) diawali baris komentar `#` berisi sumber, tanggal pengambilan data (tanggal mulai s.d. tanggal terakhir script dijalankan), dan catatan bahwa data periode Desember masih bisa berubah. Tanggal diperbarui otomatis oleh file 5 dan 7 setiap kali dijalankan dan setiap kali selesai. Baca file tersebut dengan:

```python
pd.read_csv("data-apbd-2026.csv", comment="#", dtype=str)
```

# Usage
1. Jalankan `python 1-get_kode_provinsi.py` untuk membentuk `kode_provinsi.csv`.
2. Jalankan `python 2-get_kode_pemda.py` untuk membentuk `daftar-pemda-{tahun}.csv` bagi tahun 2011–2026. Daftar 2024 juga disalin ke `kode_pemda.csv`. File tahunan yang sudah ada akan dilewati.
   - Untuk mengambil tahun tertentu: `python 2-get_kode_pemda.py --years 2024 2025 2026`.
   - Untuk mengganti daftar yang sudah ada: `python 2-get_kode_pemda.py --overwrite`.
3. Jalankan `python 3-get_akun_apbd.py` untuk membentuk daftar akun terpisah `akun-apbd-{tahun}.csv` untuk setiap tahun 2011–2026. File yang sudah ada akan dilewati.
   - Untuk mengambil tahun tertentu: `python 3-get_akun_apbd.py --years 2024 2025 2026`.
   - Untuk mengganti file yang sudah ada: `python 3-get_akun_apbd.py --overwrite`.
4. Jalankan `python 4-build_target_fetch_apbd.py` untuk membentuk `daftar_target_fetch_apbd.csv`, yaitu satu baris untuk setiap kombinasi tahun × periode × pemda. Periode yang tersedia dibaca dari pilihan periode di situs DJPK untuk setiap tahun.
   - Status `status_fetch` yang sudah ada dipertahankan, sehingga script aman dijalankan ulang.
   - Untuk tahun tertentu: `python 4-build_target_fetch_apbd.py --years 2026`.
   - Tanpa mengakses situs DJPK (memakai aturan periode di atas): `--offline`.
   - Untuk mengulang semua status menjadi `belum`: `--reset-status`.
5. Jalankan `python 5-fetch_apbd_resumable.py` untuk mengambil data satu per satu dan melanjutkan target yang belum selesai. Hasil disimpan terpisah ke `data-apbd-{tahun}.csv`, dengan kolom `periode` untuk membedakan bulan cut off.
6. Alternatif dengan 10 worker: jalankan `python 7-fetch_apbd_concurrent.py`. Script ini mendahulukan tahun terbaru, dan dalam satu tahun mendahulukan periode Desember lalu mundur ke Januari. Gunakan `--workers 5` untuk mengubah jumlah koneksi, `--limit 20` untuk membatasi jumlah target, atau `--years 2024 2025` untuk memproses tahun tertentu saja.
7. Pasang `tqdm` jika belum tersedia: `python -m pip install tqdm`.
8. Jalankan `python 6-monitor_apbd_fetch_progress.py` di terminal lain untuk memantau progress. Nama tahun tampil pada baris tersendiri dan progress bar diperbarui di baris berikutnya. Tambahkan `--once` untuk menampilkan status satu kali.

## Struktur file

| File | Isi |
|---|---|
| `kode_provinsi.csv` | Kode dan nama provinsi |
| `daftar-pemda-{tahun}.csv` | Kode dan nama pemda per tahun |
| `akun-apbd-{tahun}.csv` | Daftar kolom akun per tahun, masing-masing `(Anggaran)` dan `(Realisasi)` |
| `daftar_target_fetch_apbd.csv` | Daftar target fetch beserta `status_fetch` (`belum` / `sudah berhasil`) |
| `data-apbd-{tahun}.csv` | Hasil scraping: `tahun`, `periode`, `kode_provinsi`, `kode_pemda`, `nama_provinsi`, `nama_pemda`, lalu kolom akun |

## Jumlah target fetch

| Tahun | Jumlah entri pemda | Periode | Jumlah target |
|---:|---:|---:|---:|
| 2011–2022 | 576 | 1 | 6.912 |
| 2023–2026 | 584 | 12 | 28.032 |
| **Total** | | | **34.944** |

## Perbandingan daftar pemda 2011–2026

Perbandingan memakai kode provinsi, kode pemda, dan nama dari setiap `daftar-pemda-{tahun}.csv`.

| Tahun | Jumlah entri | Perubahan dari tahun sebelumnya | Kode dan nama sama? |
|---:|---:|---:|:---|
| 2011 | 576 | — | Acuan |
| 2012 | 576 | 0 | Ya |
| 2013 | 576 | 0 | Ya |
| 2014 | 576 | 0 | Ya |
| 2015 | 576 | 0 | Ya |
| 2016 | 576 | 0 | Ya |
| 2017 | 576 | 0 | Ya |
| 2018 | 576 | 0 | Ya |
| 2019 | 576 | 0 | Ya |
| 2020 | 576 | 0 | Ya |
| 2021 | 576 | 0 | Ya |
| 2022 | 576 | 0 | Ya |
| 2023 | 584 | +8 | Tidak; 75 entri baru dan 67 entri lama berubah/hilang |
| 2024 | 584 | 0 | Ya |
| 2025 | 584 | 0 | Ya |
| 2026 | 584 | 0 | Ya |

Jumlah entri adalah jumlah baris pada daftar, termasuk entri provinsi dan agregat `Semua pemda` jika tersedia; jadi angka ini menunjukkan jumlah target fetch per periode, bukan hanya kabupaten/kota.
