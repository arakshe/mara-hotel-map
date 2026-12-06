"""Step 3 (data): download the 2010-13 wildebeest GPS data from the Movebank Data Repository (CC0).

Stabach et al. (2020), 'White-bearded wildebeest in Kenya', handle 10255/move.1095.
Downloads three files (about 49 MB) into data/raw/movebank_wildebeest/; skips files already there.
The large 'accessory' file (193 MB) is not needed and is not downloaded.
"""
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "raw" / "movebank_wildebeest"
BASE = "https://datarepository.movebank.org/server/api"
WANT = ("White-bearded wildebeest in Kenya-gps.csv", "White-bearded wildebeest in Kenya-reference-data.csv", "README.txt")

DEST.mkdir(parents=True, exist_ok=True)
item = requests.get(f"{BASE}/pid/find", params={"id": "hdl:10255/move.1095"}, timeout=60).json()
bundles = requests.get(f"{BASE}/core/items/{item['uuid']}/bundles", timeout=60).json()["_embedded"]["bundles"]
original = next(b for b in bundles if b["name"] == "ORIGINAL")
files = requests.get(original["_links"]["bitstreams"]["href"], timeout=60).json()["_embedded"]["bitstreams"]

for f in files:
    if f["name"] not in WANT:
        continue
    out = DEST / f["name"]
    if out.exists() and out.stat().st_size == f["sizeBytes"]:
        print("already have", f["name"])
        continue
    print(f"downloading {f['name']} ({f['sizeBytes'] / 1e6:.1f} MB) ...")
    with requests.get(f["_links"]["content"]["href"], stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(out, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
print("done ->", DEST)
