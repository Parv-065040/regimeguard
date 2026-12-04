"""Download SKAB (Skoltech Anomaly Benchmark) CSV files into data/skab/.

Purpose:
    Fetch the official SKAB archive from github.com/waico/SKAB and extract
    the `data/` folder (labeled CSVs across valve1, valve2, other, anomaly-free)
    into `data/skab/`.

Inputs:
    Output directory path (`--out`, default `data/skab`).

Outputs:
    Extracted SKAB CSV files in `--out` and exit code 0 on success.

Usage:
    python scripts/download_skab.py [--out data/skab]
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path
import sys
import zipfile

import requests

SKAB_ARCHIVE_URLS = [
    "https://github.com/waico/SKAB/archive/refs/heads/master.zip",
    "https://github.com/waico/SKAB/archive/refs/heads/main.zip",
]


def download_skab(out_dir: Path, timeout: float = 45.0) -> int:
    """Download SKAB repository zip and extract CSVs into `out_dir`; return file count."""
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = list(out_dir.rglob("*.csv"))
    if len(existing) >= 30:
        print(f"[skab] already present ({len(existing)} CSV files)")
        return len(existing)

    for url in SKAB_ARCHIVE_URLS:
        try:
            resp = requests.get(url, timeout=timeout)
            if resp.status_code != 200:
                continue
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                count = 0
                for member in zf.namelist():
                    if "/data/" in member and member.endswith(".csv"):
                        rel = member.split("/data/", 1)[1]
                        dest = out_dir / rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(member))
                        count += 1
                print(f"[skab] extracted {count} CSV files from {url}")
                return count
        except (requests.RequestException, zipfile.BadZipFile):
            continue
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Download SKAB dataset")
    parser.add_argument("--out", type=Path, default=Path("data/skab"))
    args = parser.parse_args()

    count = download_skab(args.out)
    if count == 0:
        print(
            f"\nFailed to download SKAB automatically. Clone https://github.com/waico/SKAB\n"
            f"and copy its `data/` directory contents into `{args.out}`."
        )
        return 1
    print(f"SKAB ready in {args.out} ({count} CSV files).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
