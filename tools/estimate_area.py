#!/usr/bin/env python3
"""Map the complete prototype to a supplied GF180 7t5v0 Liberty library."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TILE_AREA = 346.64 * 160.72


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--liberty", type=Path, required=True)
    p.add_argument("--yosys", default="yosys")
    p.add_argument("--abc", default="yosys-abc")
    p.add_argument("--words", type=int, choices=range(8,129), default=64)
    args = p.parse_args()
    liberty = args.liberty.resolve()
    lib_data = liberty.read_bytes()
    if b"gf180mcu_fd_sc_mcu7t5v0__dffq_1" not in lib_data:
        p.error("supply a complete GF180 MCU 7-track library, including cells")
    abc = shutil.which(args.abc)
    if abc is None:
        p.error("ABC executable not found")
    name = f"gf180-{args.words}-raw-sevenseg"
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    q = lambda path: json.dumps(str(path))
    commands = [
        f"read_liberty -lib {q(liberty)}",
        f"read_verilog {q(ROOT/'src/cpu8.v')}",
        "hierarchy -top tt_um_rodi314_cpu8 "
        f"-chparam PROG_WORDS {args.words}",
        "synth -top tt_um_rodi314_cpu8 -flatten -noabc",
        f"dfflibmap -liberty {q(liberty)}",
        f"techmap -map {q(ROOT/'src/gf180_latch_map.v')}",
        f"abc -exe {q(abc)} -liberty {q(liberty)}",
        "check -assert",
        "select -assert-none t:$_*",
        f"stat -liberty {q(liberty)}",
    ]
    script = build / f"{name}.ys"
    script.write_text("\n".join(commands) + "\n")
    with (build / f"{name}.log").open("w") as log:
        result = subprocess.run([args.yosys, "-Q", "-T", "-s", str(script)],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    result.check_returncode()
    log_text = (build / f"{name}.log").read_text()
    matches = re.findall(r"Chip area for module .*?:\s*([0-9.]+)", log_text)
    if not matches:
        raise RuntimeError("synthesis did not produce a mapped area report")
    area = float(matches[-1])
    report = dict(words=args.words, display="raw-sevenseg", area_um2=area,
                  tile_gross_um2=TILE_AREA, fraction_of_gross_tile=area / TILE_AREA,
                  within_60_percent_gross=area < TILE_AREA * .6,
                  liberty_sha256=hashlib.sha256(lib_data).hexdigest(),
                  yosys_version=subprocess.check_output([args.yosys, "-V"], text=True).strip(),
                  physical_fit_verified=False)
    (build / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
