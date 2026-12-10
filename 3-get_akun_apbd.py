"""Create one APBD account list per year (2011–2026)."""

import argparse
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


BASE_DIR = Path(__file__).resolve().parent
FIRST_YEAR = 2011
LAST_YEAR = 2026
RETRY_DELAY_SECONDS = 60


def get_accounts(session, year):
    response = session.get(
        "https://djpk.kemenkeu.go.id/portal/data/apbd",
        params={"tahun": year, "provinsi": "--", "pemda": "--"},
        timeout=45,
    )
    response.raise_for_status()
    table = BeautifulSoup(response.text, "html.parser").find("div", {"id": "tbl_data"})
    if table is None:
        raise ValueError(f"Tabel akun DJPK tidak ditemukan untuk tahun {year}")

    labels = []
    for cell in table.find_all("td"):
        label = cell.get_text(" ", strip=True)
        if label and "text-right" not in str(cell) and label not in labels:
            labels.append(label)
    if not labels:
        raise ValueError(f"Tidak ada label akun pada respons tahun {year}")

    return [
        value
        for label in labels
        for value in (f"{label} (Anggaran)", f"{label} (Realisasi)")
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=list(range(FIRST_YEAR, LAST_YEAR + 1)),
        help="Tahun yang diambil; default 2011 sampai 2026",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Ganti file akun yang sudah ada",
    )
    args = parser.parse_args()

    session = requests.Session()
    for year in args.years:
        output_file = BASE_DIR / f"akun-apbd-{year}.csv"
        if output_file.exists() and not args.overwrite:
            print(f"{output_file.name} sudah ada; dilewati", flush=True)
            continue

        while True:
            try:
                accounts = get_accounts(session, year)
                pd.DataFrame({"Akun": accounts}).to_csv(output_file, index=False)
                print(f"{year}: {len(accounts) // 2} akun disimpan ke {output_file.name}", flush=True)
                time.sleep(1)
                break
            except (requests.RequestException, ValueError) as error:
                print(
                    f"Gagal mengambil akun tahun {year}: {error}. "
                    f"Coba lagi dalam {RETRY_DELAY_SECONDS} detik.",
                    flush=True,
                )
                time.sleep(RETRY_DELAY_SECONDS)


if __name__ == "__main__":
    main()
