"""Download the class-balanced subset of UAV-SEAD flight logs listed in data/subset_manifest.json."""
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "subset_manifest.json"
RAW_DIR = ROOT / "data" / "raw"
BASE_URL = "https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset/resolve/main/ulg_files/"


def main():
    picks = json.loads(MANIFEST.read_text())
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ok, failed = 0, []
    for cls, key in picks:
        dest = RAW_DIR / f"{key.replace('/', '__')}.ulg"
        if dest.exists() and dest.stat().st_size > 0:
            ok += 1
            continue
        url = BASE_URL + key + ".ulg"
        try:
            urllib.request.urlretrieve(url, dest)
            size = dest.stat().st_size
            if size == 0:
                raise RuntimeError("empty file")
            ok += 1
            print(f"OK   {cls:20s} {key} ({size/1e6:.1f} MB)")
        except Exception as e:
            failed.append((cls, key, str(e)))
            print(f"FAIL {cls:20s} {key}: {e}", file=sys.stderr)
    print(f"\n{ok} downloaded, {len(failed)} failed")
    if failed:
        (ROOT / "data" / "failed_downloads.json").write_text(json.dumps(failed, indent=2))


if __name__ == "__main__":
    main()
