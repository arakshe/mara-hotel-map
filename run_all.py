"""Run the whole pipeline in order, stopping at the first step that fails.

    python run_all.py                 # every step
    python run_all.py --from 04       # start at step 04 (e.g. after changing the map)
    python run_all.py --only 05 06    # just these steps
    python run_all.py --list          # show the steps

Two downloads are manual (see README): the WDPA reserve boundary (needed by 01b) and the
2019-23 Dryad GPS data (needed by 03b). Download steps skip files that are already present.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
STEPS = [
    ("00", "00_download_movebank.py", "download 2010-13 GPS from Movebank (~49 MB)"),
    ("01", "01_hotel_location.py", "save the hotel pin"),
    ("01b", "01b_wdpa_reserve.py", "extract the reserve boundary (needs manual WDPA download)"),
    ("02", "02_osm_layers.py", "download OSM roads, rivers, lodges, airstrips (slow)"),
    ("03", "03_clean.py", "clean 2010-13 GPS"),
    ("03b", "03b_clean_dryad.py", "clean 2019-23 GPS (needs manual Dryad download)"),
    ("04", "04_map.py", "build the date map"),
    ("05", "05_overlap.py", "overlap analysis and charts"),
    ("06", "06_optimizer.py", "site-suitability optimizer"),
]
IDS = [s[0] for s in STEPS]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--from", dest="start", choices=IDS, help="start at this step")
    g.add_argument("--only", nargs="+", choices=IDS, help="run only these steps")
    p.add_argument("--list", action="store_true", help="list the steps and exit")
    args = p.parse_args()

    if args.list:
        for sid, script, what in STEPS:
            print(f"{sid:>4}  {script:24s} {what}")
        return

    steps = STEPS
    if args.start:
        steps = STEPS[IDS.index(args.start):]
    elif args.only:
        steps = [s for s in STEPS if s[0] in args.only]

    for sid, script, what in steps:
        print(f"\n===== {sid}: {what} =====", flush=True)
        t0 = time.time()
        if subprocess.run([sys.executable, str(SRC / script)]).returncode != 0:
            sys.exit(f"\nStep {sid} ({script}) failed. Fix it, then resume with: python run_all.py --from {sid}")
        print(f"----- {sid} done in {time.time() - t0:.0f}s", flush=True)
    print("\nAll steps finished. Copy outputs/map.html, optimizer.html and the PNGs into docs/ to refresh the site.")


if __name__ == "__main__":
    main()
