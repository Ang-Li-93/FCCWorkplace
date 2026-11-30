#!/usr/bin/env python3
"""stage_bib_lcc.py - assemble the share-site tree FCC/MAPS/BIB_LCC/{SR_Halo,SR_Core,IPC,qq,compare} in a local
staging folder from outputs/BIB/hits_per_layer (per-layer plots, tables, maps, scan data) and the PixESL CSVs in
outputs/BIB, with a README.md per folder (the site renders README.md). Then publish_bib_lcc.sh uploads it.

  python3 fcc_maps_wrapper_pixesl/analysis/stage_bib_lcc.py [--out outputs/BIB/BIB_LCC_site]
"""
import argparse
import shutil
from pathlib import Path

WS = Path("/gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace")
H = WS / "outputs/BIB/hits_per_layer"
CSV = WS / "outputs/BIB"
URL = "https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/"
# site folder, local tag, PixESL CSV stem (None = not yet available), description
SAMPLES = [
    ("SR_Halo", "sr_halo", "pixesl_sr_halo_LCC_V106p2",
     "Synchrotron radiation of the beam tails (halo = 1 % of the bunch charge, exponential model) in the final-focus "
     "quadrupoles QC1/QC2. Central BDSIM sample: 21,644 files × 200,000 electrons, weight 0.47 per file; the sum over all "
     "files is one bunch passage of ONE beam. Photons recorded at z = −2.4 m (E > 2 keV)."),
    ("SR_Core", "sr_core", "pixesl_sr_core_LCC_V106p2",
     "Synchrotron radiation of the bunch core (99 % of the charge) in the last soft dipoles. Central BDSIM sample: 65,184 "
     "files × 200,000 electrons, weight 15.34 per file (all files = 6.5 % of one bunch, so per-sensor numbers are "
     "statistics-limited). 98 % of the fan is absorbed on the tungsten two-jaw mask at z = −2.3 m."),
    ("IPC", "ipc", "pixesl_ipc_LCC_V106p2",
     "Incoherent pair creation: GuineaPig e⁺e⁻ pairs from beamstrahlung at the IP, central sample, one file = one bunch "
     "crossing. 19,641 of the 20,501 crossings simulated (860 hung in the CAD geometry, listed in the failed_bx file). "
     "With a 1 keV threshold this reproduces the central ALLEGRO production to +5 % (L3) / +9 % (L4)."),
    ("qq", "qq", "pixesl_qq_ecm91p2_bibcfg",
     "Physics signal e⁺e⁻ → qq̄ at 91.2 GeV (WHIZARD 3 with ISR), 10,000 events, simulated with the same settings as the "
     "backgrounds. Numbers are per event; the average per bunch crossing is per event × 1.15·10⁻³ (one hadronic Z every "
     "870 crossings for L = 1.4·10³⁶ cm⁻²s⁻¹, σ = 30.44 nb, 37.04 MHz — the luminosity of the LCC lattice is to be confirmed)."),
]
COMMON = """
All samples: own ddsim (DD4hep/Geant4) on the BNL_MAPS detector (ALLEGRO with 20 µm MAPS on vertex layers 3-4),
mdi_v2 CAD beam pipe and SR masks, FTFP_BERT_EMZ, 50 µm range cut, **no energy threshold** on tracker hits,
15 mrad crossing-angle boost. Layers 0-2 are the inner vertex barrel (25 µm pixels), 3-4 the MAPS layers (20 µm).

Files
- `h_avg_hits_x_layer`, `h_avg_firing_cells_x_layer` (.png/.pdf): SimTrackerHits and fired pixels per {unit} per layer (bib-studies format)
- `..._thresholds`: the same with the thresholds none / 100 / 278 / 500 electrons overlaid
- `h_hits_per_{unit}_per_cm2_x_layer`, `h_fired_pixels_per_{unit}_per_cm2_x_layer`: per cm², layer average, 10-90 % range of the sensors, hottest sensor
- `map_fired_pixels_per_{unit}_per_cm2`: every sensor in z and φ relative to its layer average (where the statistics allow)
- `hits_per_layer.md` / `.csv`: all numbers for ten thresholds (0-1000 electrons), per cm², per sensor, per module
- `pixesl_*.csv`: PixESL table `BX,COL,ROW,h_time,qin` on the 20 µm grid of the MAPS layers (h_time in ps, qin in electrons,
  no threshold); `_extended` adds layer, module, sensor, r_mm, z_mm{csvnote}
- `counts.npz`: the scan data (`analysis/hits_per_layer.py`)

Made with `fcc_maps_wrapper_pixesl/analysis/hits_per_layer.py` (FCCWorkplace, branch MAPS-BIB-SR); history and numbers in
[BIB_SR_LCC/walkthrough/BIB_STUDIES.md](../../BIB_SR_LCC/walkthrough/BIB_STUDIES.md) §12.
"""
CSVNOTE = {"SR_Halo": "; the BX column is the generator file id (one macro-event per file, weight 0.47)",
           "SR_Core": "; the BX column is the generator file id (one macro-event per file, weight 15.34)",
           "IPC": "", "qq": "; the BX column is the event number (one physics event, not a crossing)"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(WS / "outputs/BIB/BIB_LCC_site"))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for site, tag, csv, desc in SAMPLES:
        d = out / site
        shutil.copytree(H / tag, d)
        unit = "event" if tag == "qq" else "BX"
        have_csv = []
        if csv:
            for suf in (".csv", "_extended.csv", ".metadata.json", ".failed_bx.txt", ".missing_bx.txt"):
                f = CSV / (csv + suf)
                if f.exists():
                    shutil.copy2(f, d / f.name); have_csv.append(f.name)
        title = {"SR_Halo": "SR halo", "SR_Core": "SR core", "IPC": "IPC", "qq": "Z → qq̄"}[site]
        md = [f"# {title} — LCC V106.2 at the Z, own ddsim", "", desc, "",
              COMMON.replace("{unit}", unit).replace("{csvnote}", CSVNOTE[site])]
        if not have_csv:
            md.append("\n(PixESL CSV of this sample not uploaded yet.)\n")
        (d / "README.md").write_text("\n".join(md))
    # comparisons: the generated README with all tables, paths adjusted to the site layout
    c = out / "compare"
    shutil.copytree(H / "compare", c)
    readme = (H / "README.md").read_text()
    for tag, site in (("sr_halo", "SR_Halo"), ("sr_core", "SR_Core"), ("ipc", "IPC"), ("qq", "qq")):
        readme = readme.replace(f"`{tag}/", f"`../{site}/").replace(f"`<tag>/", "`../<sample>/")
    readme = readme.replace("`compare/", "`").replace("- `../<sample>/", "- `../<sample>/")
    (c / "README.md").write_text(readme)
    shutil.copy2(H / "sensor_positions.npz", out / "sensor_positions.npz")
    print(f"staged {sum(1 for _ in out.rglob('*') if _.is_file())} files under {out}")


if __name__ == "__main__":
    main()
