#!/usr/bin/env python3
"""Reproduce the pinned minimum-drive GF180 library used for area exploration."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.request

REPO = "google/globalfoundries-pdk-libs-gf180mcu_fd_sc_mcu7t5v0"
REVISION = "43beb45e4d323a76239de436db2df6732e9a689b"
EXPECTED_SHA256 = "9a186d84b0c7d7e4d5c3285b458053bbacdd9b355a2a57f6843226e0b9b5721b"
ROOT = Path(__file__).resolve().parents[1]


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def main():
    output = ROOT / "build/gf180-min.lib"
    if output.exists() and hashlib.sha256(output.read_bytes()).hexdigest() == EXPECTED_SHA256:
        print(output)
        return
    tree = json.loads(fetch(f"https://api.github.com/repos/{REPO}/git/trees/{REVISION}?recursive=1"))
    if tree.get("truncated"):
        raise RuntimeError("GitHub returned an incomplete library tree")
    paths = sorted(x["path"] for x in tree["tree"]
                   if x["path"].startswith("cells/") and x["path"].endswith("_1__tt_025C_5v00.lib"))
    if len(paths) != 62:
        raise RuntimeError("unexpected number of minimum-drive cell libraries")
    raw = f"https://raw.githubusercontent.com/{REPO}/{REVISION}/"
    header = fetch(raw + "liberty/gf180mcu_fd_sc_mcu7t5v0__tt_025C_5v00.lib").decode().rstrip()
    if not header.endswith("}"):
        raise RuntimeError("malformed Liberty header")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        cells = list(pool.map(lambda path: fetch(raw + path).decode(), paths))
    library = (header[:-1] + "\n" + "\n".join(cells) + "\n}\n").encode()
    if hashlib.sha256(library).hexdigest() != EXPECTED_SHA256:
        raise RuntimeError("assembled library checksum does not match the evaluated version")
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(library)
    print(output)


if __name__ == "__main__":
    main()
