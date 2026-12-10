"""Build a separate APBD region-code list for each year from 2011 to 2026."""

import argparse
import json
import time
from pathlib import Path

import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent
FIRST_YEAR = 2011
LAST_YEAR = 2026
RETRY_DELAY_SECONDS = 60
SUCCESS_DELAY_SECONDS = 0.25

# These Papua provinces were established in 2022. Their APBD records begin
# with the first full fiscal year, 2023.
NEW_PAPUA_PROVINCES = {"35", "36", "37", "38"}
FIRST_NEW_PAPUA_YEAR = 2023


def fetch_province_regions(session, year, province_code, province_name):
    url = f"https://djpk.kemenkeu.go.id/portal/pemda/{province_code}/{year}"
    while True:
        try:
            response = session.get(url, timeout=45)
            response.raise_for_status()
            try:
                regions = response.json()
            except json.JSONDecodeError:
                regions = json.loads(response.text)
            if not isinstance(regions, dict):
                raise ValueError(f"Respons kode pemda bukan objek untuk {province_name} {year}")
            return [
                {
                    "tahun": str(year),
                    "helper": f"{year}{province_code}{region_code}",
                    "kode_provinsi": province_code,
                    "nama_provinsi": province_name,
                    "kode_pemda": str(region_code),
                    "nama_pemda": str(region_name),
                }
                for region_code, region_name in regions.items()
            ]
        except (requests.RequestException, ValueError, json.JSONDecodeError) as error:
            print(
                f"Gagal mengambil kode {province_name} {year}: {error}. "
                f"Coba lagi dalam {RETRY_DELAY_SECONDS} detik.",
                flush=True,
            )
            time.sleep(RETRY_DELAY_SECONDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=list(range(FIRST_YEAR, LAST_YEAR + 1)),
        help="Tahun yang dibuat; default 2011 sampai 2026",
    )
    parser.add_argument("--overwrite", action="store_true", help="Ganti daftar yang sudah ada")
    args = parser.parse_args()

    province_file = BASE_DIR / "kode_provinsi.csv"
    if not province_file.exists():
        raise FileNotFoundError(f"Jalankan 1-get_kode_provinsi.py terlebih dahulu: {province_file}")
    provinces = pd.read_csv(province_file, dtype=str).fillna("")
    required = {"kode_provinsi", "nama_provinsi"}
    if not required.issubset(provinces.columns):
        raise ValueError("kode_provinsi.csv harus memuat kode_provinsi dan nama_provinsi")

    session = requests.Session()
    for year in args.years:
        output_file = BASE_DIR / f"daftar-pemda-{year}.csv"
        if output_file.exists() and not args.overwrite:
            print(f"{output_file.name} sudah ada; dilewati", flush=True)
            continue

        rows = []
        for _, province in provinces.iterrows():
            province_code = province["kode_provinsi"].strip()
            province_name = province["nama_provinsi"].strip()
            if not province_code or province_code == "--":
                continue
            if year < FIRST_NEW_PAPUA_YEAR and province_code in NEW_PAPUA_PROVINCES:
                continue
            rows.extend(fetch_province_regions(session, year, province_code, province_name))
            time.sleep(SUCCESS_DELAY_SECONDS)

        regions_df = pd.DataFrame(
            rows,
            columns=[
                "tahun", "helper", "kode_provinsi", "nama_provinsi",
                "kode_pemda", "nama_pemda",
            ],
        )
        regions_df.to_csv(output_file, index=False)
        if year == 2024:
            # Preserve the input filename expected by the legacy concurrent scraper.
            regions_df.to_csv(BASE_DIR / "kode_pemda.csv", index=False)
        print(f"{year}: {len(regions_df)} wilayah disimpan ke {output_file.name}", flush=True)


if __name__ == "__main__":
    main()
