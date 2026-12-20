"""Step 00: download the 2010-13 wildebeest GPS data from the Movebank Data Repository (CC0).

Stabach et al. (2020), 'White-bearded wildebeest in Kenya', handle 10255/move.1095.
Downloads three files (about 49 MB) into data/raw/movebank_wildebeest/ and skips files already there.
The large 'accessory' file (193 MB) is not needed and is not downloaded.
"""
import requests

from common import RAW

DEST = RAW / "movebank_wildebeest"
API = "https://datarepository.movebank.org/server/api"
HANDLE = "hdl:10255/move.1095"
WANT = ("White-bearded wildebeest in Kenya-gps.csv", "White-bearded wildebeest in Kenya-reference-data.csv",
        "README.txt")


def list_files() -> list[dict]:
    """Metadata (name, size, download link) for every file in the dataset's ORIGINAL bundle."""
    item = requests.get(f"{API}/pid/find", params={"id": HANDLE}, timeout=60).json()
    bundles = requests.get(f"{API}/core/items/{item['uuid']}/bundles", timeout=60).json()["_embedded"]["bundles"]
    original = next(b for b in bundles if b["name"] == "ORIGINAL")
    return requests.get(original["_links"]["bitstreams"]["href"], timeout=60).json()["_embedded"]["bitstreams"]


def download(f: dict) -> None:
    """Stream one file to DEST unless a complete copy is already there."""
    out = DEST / f["name"]
    if out.exists() and out.stat().st_size == f["sizeBytes"]:
        print("already have", f["name"])
        return
    print(f"downloading {f['name']} ({f['sizeBytes'] / 1e6:.1f} MB) ...")
    with requests.get(f["_links"]["content"]["href"], stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(out, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    for f in list_files():
        if f["name"] in WANT:
            download(f)
    print("done ->", DEST)


if __name__ == "__main__":
    main()
