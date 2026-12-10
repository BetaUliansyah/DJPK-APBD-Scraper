"""Build daftar_target_fetch_apbd.csv: one row per tahun × periode × pemda.

Periode yang tersedia dibaca dari pilihan ``sel_periode`` di halaman APBD DJPK
untuk setiap tahun. Tahun 2011–2022 hanya menyediakan Desember (12); sejak 2023
tersedia Januari (1) sampai Desember (12). Aturan ini dipakai sebagai cadangan
jika halaman tidak bisa dibaca atau jika dijalankan dengan ``--offline``.

Jika daftar target sudah ada, status_fetch yang lama dipertahankan sehingga
script ini aman dijalankan ulang (misalnya setelah periode baru tersedia).
"""

import argparse
import os
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


BASE_DIR = Path(__file__).resolve().parent
TARGET_FILE = BASE_DIR / "daftar_target_fetch_apbd.csv"
APBD_URL = "https://djpk.kemenkeu.go.id/portal/data/apbd"
FIRST_YEAR = 2011
LAST_YEAR = 2026
FIRST_MONTHLY_YEAR = 2023
REQUEST_TIMEOUT_SECONDS = 45
RETRY_DELAY_SECONDS = 60
MAX_ATTEMPTS = 3
COLUMNS = [
    "tahun", "periode", "nama_periode", "helper", "kode_provinsi",
    "nama_provinsi", "kode_pemda", "nama_pemda", "status_fetch",
]
MONTH_NAMES = {
    1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei", 6: "Juni",
    7: "Juli", 8: "Agustus", 9: "September", 10: "Oktober", 11: "November",
    12: "Desember",
}


def default_periods(year):
    if year < FIRST_MONTHLY_YEAR:
        return [12]
    return list(range(1, 13))


def fetch_periods(session, year):
    """Return the periode values offered by DJPK for ``year``."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(
                APBD_URL,
                params={"periode": 12, "tahun": year, "provinsi": "--", "pemda": "--"},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            select = BeautifulSoup(response.text, "html.parser").find(
                "select", {"id": "sel_periode"}
            )
            if select is None:
                raise ValueError("pilihan periode tidak ditemukan")
            periods = sorted(
                {int(option["value"]) for option in select.find_all("option")
                 if option.get("value", "").strip().isdigit()}
            )
            if not periods:
                raise ValueError("pilihan periode kosong")
            return periods
        except (requests.RequestException, ValueError) as error:
            print(f"Gagal membaca periode {year} (percobaan {attempt}/{MAX_ATTEMPTS}): {error}", flush=True)
            if attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)
    fallback = default_periods(year)
    print(f"{year}: memakai periode cadangan {fallback}", flush=True)
    return fallback


def load_regions(year):
    region_file = BASE_DIR / f"daftar-pemda-{year}.csv"
    if not region_file.exists():
        raise FileNotFoundError(f"Jalankan 2-get_kode_pemda.py terlebih dahulu: {region_file}")
    regions = pd.read_csv(region_file, dtype=str).fillna("")
    required = {"kode_provinsi", "nama_provinsi", "kode_pemda", "nama_pemda"}
    missing = required.difference(regions.columns)
    if missing:
        raise ValueError(f"{region_file.name} tidak memuat kolom: {', '.join(sorted(missing))}")
    regions["kode_provinsi"] = regions["kode_provinsi"].str.strip().str.zfill(2)
    regions["kode_pemda"] = regions["kode_pemda"].str.strip().str.zfill(2)
    return regions


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=list(range(FIRST_YEAR, LAST_YEAR + 1)),
        help=f"Tahun yang dimasukkan; default {FIRST_YEAR} sampai {LAST_YEAR}",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Jangan cek situs DJPK; pakai aturan periode (≤2022: Desember, ≥2023: Januari–Desember)",
    )
    parser.add_argument(
        "--reset-status",
        action="store_true",
        help="Abaikan status_fetch lama; semua target menjadi 'belum'",
    )
    args = parser.parse_args()

    session = requests.Session()
    rows = []
    for year in sorted(set(args.years)):
        regions = load_regions(year)
        periods = default_periods(year) if args.offline else fetch_periods(session, year)
        for period in periods:
            for region in regions.itertuples(index=False):
                rows.append({
                    "tahun": str(year),
                    "periode": str(period),
                    "nama_periode": MONTH_NAMES.get(period, str(period)),
                    "helper": f"{year}{period:02d}{region.kode_provinsi}{region.kode_pemda}",
                    "kode_provinsi": region.kode_provinsi,
                    "nama_provinsi": region.nama_provinsi,
                    "kode_pemda": region.kode_pemda,
                    "nama_pemda": region.nama_pemda,
                    "status_fetch": "belum",
                })
        print(f"{year}: {len(periods)} periode × {len(regions)} pemda = {len(periods) * len(regions)} target", flush=True)
        if not args.offline:
            time.sleep(1)

    targets = pd.DataFrame(rows, columns=COLUMNS)

    # Keep earlier progress, including rows for years not rebuilt in this run.
    if TARGET_FILE.exists() and not args.reset_status:
        previous = pd.read_csv(TARGET_FILE, dtype=str).fillna("")
        if {"helper", "status_fetch"}.issubset(previous.columns):
            status_by_helper = dict(zip(previous["helper"], previous["status_fetch"]))
            known = targets["helper"].map(status_by_helper)
            targets["status_fetch"] = known.fillna(targets["status_fetch"])
            rebuilt_years = {str(year) for year in args.years}
            kept = previous[~previous["tahun"].isin(rebuilt_years)].reindex(columns=COLUMNS).fillna("")
            targets = pd.concat([kept, targets], ignore_index=True)

    targets["_tahun"] = targets["tahun"].astype(int)
    targets["_periode"] = targets["periode"].astype(int)
    targets = (
        targets.sort_values(["_tahun", "_periode", "kode_provinsi", "kode_pemda"], kind="stable")
        .drop(columns=["_tahun", "_periode"])
        .drop_duplicates("helper")
        .reset_index(drop=True)
    )

    temp_file = TARGET_FILE.with_suffix(TARGET_FILE.suffix + ".tmp")
    targets.to_csv(temp_file, index=False)
    os.replace(temp_file, TARGET_FILE)

    done = targets["status_fetch"].str.strip().str.lower().isin({"sudah berhasil", "sudah"}).sum()
    print(
        f"\n{len(targets)} target disimpan ke {TARGET_FILE.name} "
        f"(sudah berhasil: {done}, belum: {len(targets) - done})",
        flush=True,
    )


if __name__ == "__main__":
    main()
