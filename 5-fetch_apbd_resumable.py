"""Fetch APBD records one target at a time and resume from the target CSV."""

import argparse
import os
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


BASE_DIR = Path(__file__).resolve().parent
TARGET_FILE = BASE_DIR / "daftar_target_fetch_apbd.csv"
APBD_URL = "https://djpk.kemenkeu.go.id/portal/data/apbd"
REQUEST_TIMEOUT_SECONDS = 45
RETRY_DELAY_SECONDS = 60
# DJPK sometimes returns an empty table under load. Retry an all-empty
# result a few times before accepting it (some pemda truly have no data,
# e.g. regions formed after the fiscal year).
EMPTY_RETRIES = 3
EMPTY_RETRY_DELAY_SECONDS = 20
SUCCESS_DELAY_SECONDS = 1
OUTPUT_PREFIX = "data-apbd-"
DONE_STATUSES = {"sudah berhasil", "sudah"}
REQUIRED_COLUMNS = {
    "tahun", "periode", "kode_provinsi", "kode_pemda", "helper",
    "nama_provinsi", "nama_pemda", "status_fetch",
}


def save_targets(targets):
    temp_file = TARGET_FILE.with_suffix(TARGET_FILE.suffix + ".tmp")
    targets.to_csv(temp_file, index=False)
    os.replace(temp_file, TARGET_FILE)


def clean_number(text):
    value = text.strip().replace(" M", "").replace("\xa0", "")
    if value in {"", "-", "—"}:
        return ""
    return value.replace(".", "").replace(",", ".")


def load_account_columns(year):
    account_file = BASE_DIR / f"akun-apbd-{year}.csv"
    if not account_file.exists():
        raise FileNotFoundError(f"Daftar akun tidak ditemukan: {account_file}")
    return (
        pd.read_csv(account_file, usecols=["Akun"], dtype=str)["Akun"]
        .dropna()
        .str.strip()
        .drop_duplicates()
        .tolist()
    )


def scrape_target(session, target, account_columns):
    response = session.get(
        APBD_URL,
        params={
            "periode": target["periode"],
            "tahun": target["tahun"],
            "provinsi": target["kode_provinsi"],
            "pemda": target["kode_pemda"],
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    table = BeautifulSoup(response.text, "html.parser").find("div", {"id": "tbl_data"})
    if table is None:
        raise ValueError("Tabel APBD tidak ditemukan; halaman mungkin maintenance atau respons berubah")

    # The APBD table nests each <tr> inside the previous one, so read the <td>
    # cells as one flat sequence: [no, label, anggaran, realisasi, %] per akun.
    account_names = {
        column[: -len(" (Anggaran)")]
        for column in account_columns
        if column.endswith(" (Anggaran)")
    }
    values = {column: "" for column in account_columns}
    texts = [" ".join(cell.get_text(" ", strip=True).split()) for cell in table.find_all("td")]
    for position, label in enumerate(texts[:-2]):
        if label in account_names:
            values[label + " (Anggaran)"] = clean_number(texts[position + 1])
            values[label + " (Realisasi)"] = clean_number(texts[position + 2])

    return {
        "tahun": target["tahun"],
        "periode": target["periode"],
        "kode_provinsi": target["kode_provinsi"],
        "kode_pemda": target["kode_pemda"],
        "nama_provinsi": target["nama_provinsi"],
        "nama_pemda": target["nama_pemda"],
        **values,
    }


def is_empty_row(row, account_columns):
    return all(row.get(column, "") == "" for column in account_columns)


def read_output_keys(output_file):
    if not output_file.exists() or output_file.stat().st_size <= 1:
        return set()
    try:
        existing = pd.read_csv(
            output_file,
            usecols=["periode", "kode_provinsi", "kode_pemda"],
            dtype=str,
            comment="#",
        )
    except (pd.errors.EmptyDataError, ValueError):
        return set()
    return set(zip(existing["periode"], existing["kode_provinsi"], existing["kode_pemda"]))


# ---------------------------------------------------------------------------
# Catatan pengambilan data untuk tahun anggaran berjalan.
# File data-apbd-{tahun}.csv untuk tahun berjalan diawali baris komentar "#"
# berisi tanggal pengambilan dan peringatan bahwa data periode Desember masih
# bisa berubah. Baca file dengan pd.read_csv(path, comment="#").
# ---------------------------------------------------------------------------
DATE_LINE_PATTERN = re.compile(r"^# Tanggal pengambilan data: (\d{4}-\d{2}-\d{2})")


def is_provisional_year(year):
    return int(year) >= date.today().year


def provenance_lines(year, start, end):
    period = start if start == end else f"{start} s.d. {end}"
    return [
        f"# Data APBD DJPK tahun {year}; sumber: {APBD_URL}\n",
        f"# Tanggal pengambilan data: {period}\n",
        f"# Catatan: data periode Desember (periode=12) tahun {year} diambil sebelum tahun anggaran "
        "berakhir sehingga masih bisa berubah.\n",
        "# Baca dengan pandas: pd.read_csv(path, comment='#', dtype=str)\n",
    ]


def update_provenance(output_file, year):
    """Insert or refresh the comment block so it shows start–today dates."""
    if not is_provisional_year(year) or not output_file.exists():
        return
    lines = output_file.read_text(encoding="utf-8").splitlines(keepends=True)
    today = date.today().isoformat()
    start = today
    body_start = 0
    while body_start < len(lines) and lines[body_start].startswith("#"):
        match = DATE_LINE_PATTERN.match(lines[body_start])
        if match:
            start = match.group(1)
        body_start += 1
    new_lines = provenance_lines(year, start, today) + lines[body_start:]
    if new_lines == lines:
        return
    temp_file = output_file.with_suffix(output_file.suffix + ".tmp")
    temp_file.write_text("".join(new_lines), encoding="utf-8")
    os.replace(temp_file, output_file)


def append_output_row(output_file, row, year):
    frame = pd.DataFrame([row])
    has_header = False
    if output_file.exists() and output_file.stat().st_size > 1:
        try:
            has_header = len(pd.read_csv(output_file, nrows=0, comment="#").columns) > 0
        except pd.errors.EmptyDataError:
            has_header = False
    if has_header:
        frame.to_csv(output_file, mode="a", header=False, index=False)
        return
    with open(output_file, "w", encoding="utf-8", newline="") as handle:
        if is_provisional_year(year):
            today = date.today().isoformat()
            handle.writelines(provenance_lines(year, today, today))
        frame.to_csv(handle, index=False)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Proses maksimal sejumlah target yang belum selesai")
    args = parser.parse_args()

    if not TARGET_FILE.exists():
        raise FileNotFoundError(
            f"Daftar target tidak ditemukan: {TARGET_FILE}. Jalankan 4-build_target_fetch_apbd.py dulu."
        )
    targets = pd.read_csv(TARGET_FILE, dtype=str).fillna("")
    missing = REQUIRED_COLUMNS.difference(targets.columns)
    if missing:
        raise ValueError(f"Kolom daftar target tidak lengkap: {', '.join(sorted(missing))}")

    account_columns_by_year = {
        year: load_account_columns(year) for year in targets["tahun"].drop_duplicates()
    }

    session = requests.Session()
    total = len(targets)
    saved_keys_by_year = {}
    pending_indices = [
        index for index in targets.index
        if targets.at[index, "status_fetch"].strip().lower() not in DONE_STATUSES
    ]
    if args.limit is not None:
        pending_indices = pending_indices[: max(args.limit, 0)]

    for index in pending_indices:
        target = targets.loc[index].to_dict()
        year = target["tahun"]
        output_file = BASE_DIR / f"{OUTPUT_PREFIX}{year}.csv"
        account_columns = account_columns_by_year[year]

        # Recover safely if the previous run appended a row but stopped before
        # saving the corresponding status change.
        if year not in saved_keys_by_year:
            saved_keys_by_year[year] = read_output_keys(output_file)

        target_key = (target["periode"], target["kode_provinsi"], target["kode_pemda"])
        if target_key in saved_keys_by_year[year]:
            targets.at[index, "status_fetch"] = "sudah berhasil"
            save_targets(targets)
            continue

        empty_attempts = 0
        while True:
            try:
                row = scrape_target(session, target, account_columns)
                if is_empty_row(row, account_columns) and empty_attempts < EMPTY_RETRIES:
                    empty_attempts += 1
                    print(
                        f"Tabel kosong untuk {target['nama_pemda']} ({year}, periode {target['periode']}); "
                        f"cek ulang {empty_attempts}/{EMPTY_RETRIES} dalam {EMPTY_RETRY_DELAY_SECONDS} detik.",
                        flush=True,
                    )
                    time.sleep(EMPTY_RETRY_DELAY_SECONDS)
                    continue
                append_output_row(output_file, row, year)
                saved_keys_by_year[year].add(target_key)
                targets.at[index, "status_fetch"] = "sudah berhasil"
                save_targets(targets)
                print(
                    f"[{index + 1}/{total}] {target['nama_pemda']} ({year}, periode {target['periode']}) "
                    f"berhasil; data ditambahkan ke {output_file.name}",
                    flush=True,
                )
                time.sleep(SUCCESS_DELAY_SECONDS)
                break
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                print(
                    f"Fetch gagal untuk {target['nama_pemda']} ({year}, periode {target['periode']}): "
                    f"{error}. Coba lagi dalam {RETRY_DELAY_SECONDS} detik.",
                    flush=True,
                )
                time.sleep(RETRY_DELAY_SECONDS)

    print("Semua target yang diproses berstatus sudah berhasil.", flush=True)


def refresh_provenance_notes():
    for output_file in sorted(BASE_DIR.glob(f"{OUTPUT_PREFIX}*.csv")):
        year = output_file.stem[len(OUTPUT_PREFIX):]
        if year.isdigit():
            update_provenance(output_file, year)


def main():
    refresh_provenance_notes()
    try:
        run()
    finally:
        # Record the latest retrieval date even when the run is interrupted.
        refresh_provenance_notes()


if __name__ == "__main__":
    main()
