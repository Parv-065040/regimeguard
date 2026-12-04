"""Download CWRU 12 kHz drive-end bearing vibration dataset into data/cwru/.

Purpose:
    Fetch normal baselines (0-3 hp, MATLAB files 97-100) and representative
    0.007 in fault files (inner race, ball, outer race) from the official CWRU
    Bearing Data Center or public mirrors.

Inputs:
    Output directory path (`--out`, default `data/cwru`) and optional
    `--synthetic-if-blocked` flag to generate offline fixtures if downloads fail.

Outputs:
    `.mat` files saved inside `--out` and exit code 0 if complete.

Usage:
    python scripts/download_cwru.py [--out data/cwru] [--synthetic-if-blocked]
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import requests

# Official CWRU Bearing Data Center direct .mat links (12 kHz Drive-End).
CWRU_FILES: dict[str, list[str]] = {
    "normal_0hp.mat": [
        "https://engineering.case.edu/sites/default/files/97.mat",
        "https://csegroups.case.edu/sites/default/files/97.mat",
    ],
    "normal_1hp.mat": [
        "https://engineering.case.edu/sites/default/files/98.mat",
        "https://csegroups.case.edu/sites/default/files/98.mat",
    ],
    "normal_2hp.mat": [
        "https://engineering.case.edu/sites/default/files/99.mat",
        "https://csegroups.case.edu/sites/default/files/99.mat",
    ],
    "normal_3hp.mat": [
        "https://engineering.case.edu/sites/default/files/100.mat",
        "https://csegroups.case.edu/sites/default/files/100.mat",
    ],
    "fault_ir007_0hp.mat": [
        "https://engineering.case.edu/sites/default/files/105.mat",
        "https://csegroups.case.edu/sites/default/files/105.mat",
    ],
    "fault_b007_0hp.mat": [
        "https://engineering.case.edu/sites/default/files/118.mat",
        "https://csegroups.case.edu/sites/default/files/118.mat",
    ],
    "fault_or007_0hp.mat": [
        "https://engineering.case.edu/sites/default/files/130.mat",
        "https://csegroups.case.edu/sites/default/files/130.mat",
    ],
}

# Public GitHub mirror of CWRU 12 kHz Drive-End MATLAB files as fallback.
GITHUB_MIRROR_BASE = "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/master/12k_Drive_End_Bearing_Fault_Data"
GITHUB_MIRROR_PATHS: dict[str, str] = {
    "normal_0hp.mat": "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/master/Normal/97.mat",
    "normal_1hp.mat": "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/master/Normal/98.mat",
    "normal_2hp.mat": "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/master/Normal/99.mat",
    "normal_3hp.mat": "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/master/Normal/100.mat",
    "fault_ir007_0hp.mat": f"{GITHUB_MIRROR_BASE}/IR/007/105.mat",
    "fault_b007_0hp.mat": f"{GITHUB_MIRROR_BASE}/B/007/118.mat",
    "fault_or007_0hp.mat": f"{GITHUB_MIRROR_BASE}/OR/007/@6/130.mat",
}


def _try_download(url: str, dest: Path, timeout: float = 20.0) -> bool:
    """Attempt to download a binary `.mat` file; verify non-empty MATLAB header."""
    try:
        resp = requests.get(url, timeout=timeout)
        if resp.status_code == 200 and len(resp.content) > 1000 and b"MATLAB" in resp.content[:128]:
            dest.write_bytes(resp.content)
            return True
    except requests.RequestException:
        return False
    return False


def download_cwru(out_dir: Path) -> tuple[int, int]:
    """Download CWRU `.mat` files into `out_dir`; return `(downloaded, total)`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ok_count = 0
    for target_name, urls in CWRU_FILES.items():
        dest = out_dir / target_name
        if dest.exists() and dest.stat().st_size > 1000:
            ok_count += 1
            continue
        candidates = list(urls)
        if target_name in GITHUB_MIRROR_PATHS:
            candidates.append(GITHUB_MIRROR_PATHS[target_name])
        if any(_try_download(u, dest) for u in candidates):
            print(f"[cwru] downloaded {target_name}")
            ok_count += 1
        else:
            print(f"[cwru] failed to download {target_name}")
    return ok_count, len(CWRU_FILES)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download CWRU bearing dataset")
    parser.add_argument("--out", type=Path, default=Path("data/cwru"))
    parser.add_argument(
        "--synthetic-if-blocked",
        action="store_true",
        help="Generate synthetic CWRU fixtures if download fails.",
    )
    args = parser.parse_args()

    ok, total = download_cwru(args.out)
    if ok == total:
        print(f"CWRU ready in {args.out} ({ok}/{total} files).")
        return 0

    if args.synthetic_if_blocked:
        from regimeguard.data.loaders import generate_synthetic_fixture_suite

        generate_synthetic_fixture_suite(args.out.parent)
        print(f"Generated synthetic fallback fixtures under {args.out}.")
        return 0

    print(
        "\nSome CWRU files could not be downloaded automatically.\n"
        f"Place MATLAB .mat files in {args.out} with filenames:\n"
        "  normal_0hp.mat (97.mat), normal_1hp.mat (98.mat), normal_2hp.mat (99.mat),\n"
        "  normal_3hp.mat (100.mat), fault_ir007_0hp.mat (105.mat),\n"
        "  fault_b007_0hp.mat (118.mat), fault_or007_0hp.mat (130.mat).\n"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
