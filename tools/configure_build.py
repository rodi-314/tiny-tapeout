#!/usr/bin/env python3
"""Select CPU8 capacity/density before a CI hardening run, without changing its ISA."""
import argparse
from pathlib import Path
import re


def configure(root, words, density):
    if not 8 <= words <= 128 or not 60 <= density <= 99:
        raise ValueError("capacity must be 8..128 bytes and placement density 60..99")
    rtl_path, config_path = root / "src/cpu8.v", root / "src/config.json"
    rtl, count = re.subn(r"(parameter PROG_WORDS=)\d+", lambda m: m[1] + str(words), rtl_path.read_text())
    if count != 1:
        raise ValueError("expected exactly one CPU program-capacity parameter")
    config, count = re.subn(r'("PL_TARGET_DENSITY_PCT": )\d+', lambda m: m[1] + str(density), config_path.read_text())
    if count != 1:
        raise ValueError("expected exactly one placement-density setting")
    info_path = root / "info.yaml"
    if info_path.exists():
        info = re.sub(r"with \d+-byte writable", f"with {words}-byte writable", info_path.read_text())
        info_path.write_text(info)
    rtl_path.write_text(rtl)
    config_path.write_text(config)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--words", type=int, required=True)
    p.add_argument("--density", type=int, required=True)
    args = p.parse_args()
    configure(Path(__file__).resolve().parents[1], args.words, args.density)


if __name__ == "__main__":
    main()
