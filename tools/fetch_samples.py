"""Re-download any public sample document listed in samples/MANIFEST.json that is missing or corrupt.

Usage:  python tools/fetch_samples.py

Each file is checked against its SHA-256. Hosts (SEBI, NSE, BSE, lead managers) may block scripts or change
links; if a download fails, open the source_url in a browser, save the file at the listed path and run
tools/verify_kit.py. Uses only the Python standard library.
"""
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    with open(os.path.join(ROOT, "samples", "MANIFEST.json"), encoding="utf-8") as f:
        files = json.load(f)["files"]
    bad = 0
    for item in files:
        path = os.path.join(ROOT, item["path"])
        if os.path.isfile(path) and sha256(path) == item["sha256"]:
            print("ok       " + item["path"])
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            req = urllib.request.Request(item["source_url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as resp, open(path, "wb") as out:
                out.write(resp.read())
            if sha256(path) == item["sha256"]:
                print("fetched  " + item["path"])
            else:
                print("CHANGED  " + item["path"] + "  (host file differs from the recorded checksum; review before use)")
                bad += 1
        except Exception as exc:  # network, TLS, or host blocking
            print(f"FAILED   {item['path']}: {exc}")
            bad += 1
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
