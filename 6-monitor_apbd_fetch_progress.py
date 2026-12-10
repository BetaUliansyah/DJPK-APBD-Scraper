"""Show a live terminal progress bar based on the APBD target status column."""

import argparse
import time
from pathlib import Path

import pandas as pd
from tqdm import tqdm


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_TARGET_FILE = BASE_DIR / "daftar_target_fetch_apbd.csv"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-file", type=Path, default=DEFAULT_TARGET_FILE)
    parser.add_argument("--interval", type=float, default=2.0, help="Jeda refresh dalam detik")
    parser.add_argument("--once", action="store_true", help="Tampilkan satu kali lalu keluar")
    args = parser.parse_args()

    if not args.target_file.exists():
        raise FileNotFoundError(f"Daftar target tidak ditemukan: {args.target_file}")
    targets = pd.read_csv(args.target_file, dtype=str).fillna("")
    if "status_fetch" not in targets:
        raise ValueError("Kolom 'status_fetch' tidak ditemukan di daftar target")
    years = ", ".join(targets["tahun"].drop_duplicates().tolist()) if "tahun" in targets else "-"
    statuses = targets["status_fetch"].str.strip().str.lower()
    completed = int(statuses.isin({"sudah berhasil", "sudah"}).sum())
    total = len(targets)

    print(f"APBD {years}", flush=True)
    try:
        with tqdm(
            total=total,
            initial=completed,
            desc="Progress",
            unit="target",
            dynamic_ncols=True,
            bar_format="{desc}: {percentage:3.0f}%|{bar}| {n_fmt}/{total_fmt} target{postfix}",
        ) as progress:
            while True:
                targets = pd.read_csv(args.target_file, dtype=str).fillna("")
                if "status_fetch" not in targets:
                    raise ValueError("Kolom 'status_fetch' tidak ditemukan di daftar target")
                statuses = targets["status_fetch"].str.strip().str.lower()
                completed = int(statuses.isin({"sudah berhasil", "sudah"}).sum())
                total = len(targets)
                progress.total = total
                progress.n = completed
                progress.set_postfix_str(
                    f"sudah={completed}, belum={total - completed}",
                    refresh=True,
                )
                if args.once or completed >= total:
                    break
                time.sleep(max(args.interval, 0.2))
    except KeyboardInterrupt:
        print("\nPemantauan dihentikan.")


if __name__ == "__main__":
    main()
