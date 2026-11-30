#!/usr/bin/env python3
"""
sr_rates.py - per-layer MAPS hit rates for a WEIGHTED BIB sample (synchrotron
radiation core / halo), from a merged *_extended.csv.

For SR one input file is not one bunch crossing: each file carries 200,000
macro-particles of one beam and the sample ReadMe gives a per-file weight W
that is valid when all NTOT files are run. Processing N files therefore gives

    per BX  =  counts  x  W  x  NTOT / N

(statistical error: Poisson on the raw counts, scaled the same way).

    python3 analysis/sr_rates.py outputs/BIB/pixesl_sr_halo_extended.csv \
            --weight 0.47 --ntot 21641 --nfiles 21475 [--qin-min 278] [--bx-rate-mhz 37.04]

--nfiles is the number of files that were actually processed, INCLUDING the
ones with no MAPS hit (take it from the harvest "snapshot" line, not from the
distinct BX ids in the CSV). Areas are cylinder areas 2*pi*r*2L from the
geometry YAML (the convention of the first IPC numbers, BIB_STUDIES.md section 8).
hits_per_layer.py divides by the sensitive silicon instead, 2% (L3) and 7% (L4)
different; quote its per-cm2 numbers.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", help="merged extended PixESL CSV (layer column needed)")
    ap.add_argument("--weight", type=float, required=True, help="per-file weight from the sample ReadMe (all files)")
    ap.add_argument("--ntot", type=int, required=True, help="number of files the weight refers to (sample ReadMe)")
    ap.add_argument("--nfiles", type=int, required=True, help="files processed, including empty ones (harvest snapshot)")
    ap.add_argument("--qin-min", type=float, default=None, help="drop rows below this charge [e-] (278 = 1 keV)")
    ap.add_argument("--geometry", default=str(Path(__file__).resolve().parents[1] / "conversion" / "geometry_config.yaml"))
    ap.add_argument("--bx-rate-mhz", type=float, default=None, help="also print rates per second (e.g. 37.04 at the Z)")
    ap.add_argument("--beams", type=int, default=1, help="multiply by 2 if the sample describes one beam and both count (ask the sample authors)")
    args = ap.parse_args(argv)

    try:
        import pandas as pd
        import yaml
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"ERROR: pandas + pyyaml needed ({exc}); source setup_MAPS.sh")

    df = pd.read_csv(args.csv)
    need = {"BX", "COL", "ROW", "qin", "layer", "module", "sensor"}
    if not need.issubset(df.columns):
        sys.exit(f"ERROR: need the *_extended.csv with columns {sorted(need)}; got {list(df.columns)}")
    if args.qin_min is not None:
        df = df[df["qin"] >= args.qin_min]

    with open(args.geometry) as fh:
        geo = yaml.safe_load(fh)
    areas = {int(l["id"]): 2 * math.pi * (l["radius_mm"] / 10.0) * 2 * (l["half_length_mm"] / 10.0)
             for l in geo.get("layers", [])}

    scale = args.weight * args.ntot / args.nfiles * args.beams
    print(f"sample: {args.csv}")
    print(f"files processed {args.nfiles} of {args.ntot}; weight {args.weight}; beams x{args.beams} "
          f"-> per-BX scale factor {scale:.4g}" + (f"; qin >= {args.qin_min}" if args.qin_min is not None else ""))
    print(f"files with >=1 MAPS hit: {df['BX'].nunique()}  ({100.0 * df['BX'].nunique() / args.nfiles:.2f} %)")
    hdr = f"{'layer':>5} {'rows':>8} {'px':>8} {'rows/BX':>12} {'px/BX':>12} {'+-':>8} {'px/BX/cm2':>12}"
    if args.bx_rate_mhz:
        hdr += f" {'px MHz/cm2':>12}"
    print(hdr)
    tot_rows = tot_px = 0
    for layer, g in sorted(df.groupby("layer")):
        rows = len(g)
        px = len(g.drop_duplicates(["BX", "layer", "module", "sensor", "COL", "ROW"]))
        tot_rows += rows; tot_px += px
        area = areas.get(int(layer), float("nan"))
        line = f"{int(layer):>5} {rows:>8} {px:>8} {rows * scale:>12.3f} {px * scale:>12.3f} {math.sqrt(px) * scale:>8.3f} {px * scale / area:>12.3e}"
        if args.bx_rate_mhz:
            line += f" {px * scale / area * args.bx_rate_mhz:>12.3e}"
        print(line)
    print(f"{'all':>5} {tot_rows:>8} {tot_px:>8} {tot_rows * scale:>12.3f} {tot_px * scale:>12.3f} {math.sqrt(tot_px) * scale:>8.3f}")
    print("rows = raw SimTrackerHit rows (step-split, Auger duplicates); px = fired 20 um pixels per file, use for occupancy")


if __name__ == "__main__":
    main()
