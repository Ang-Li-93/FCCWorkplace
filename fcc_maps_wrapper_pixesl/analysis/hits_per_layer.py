#!/usr/bin/env python3
"""
hits_per_layer.py - hits and fired pixels per bunch crossing in the five vertex-barrel
layers of one of our own ddsim productions (IPC or SR): the bib-studies drawhits
histograms h_avg_hits_x_layer / h_avg_firing_cells_x_layer, plus the same per cm2 and
per sensor, for a ladder of energy thresholds.

  hit          one SimTrackerHit of VertexBarrelCollection
  fired pixel  one distinct cellID per event (25 um pixels in L0-2, 20 um MAPS in L3-4)
  layer        'layer' field of the cellID (0-2 inner barrel, 3-4 MAPS)
  sensor       (layer, module, sensor) fields; L0-2 one sensor per module, L3-4 four
  threshold    hits: eDep of the hit >= threshold;
               fired pixels: energy summed over the hits of the pixel in the event >= threshold

Without threshold the numbers are those of drawhits (identical on chunk_100047_101110 of
the SR halo production; drawhits needs 16 s per 20-event chunk, this reader 0.2 s).

Normalisation to one bunch crossing (BX)
  IPC  one event = one bunch crossing             per BX = total / events
  SR   one event = one generator file; all NTOT files weighted with W are one bunch
       passage of ONE beam                        per BX = total x W x NTOT / events
  beam losses (beam-gas, Touschek)  one event = one lost particle drawn in proportion to its
       rate; a source is the sum of several productions p (regions along the beam line, the two
       beams), each standing for w_p lost particles per BX:
                                                  per BX = sum_p total_p x w_p / events_p   ('combine')
Errors: spread of the per-event counts for the layer totals, sqrt(raw count) for the
hottest sensor (which is biased high when it holds few raw counts).

  STORE=/gpfs/mnt/gpfs01/usfcc/MAPS_storage
  # 1) count, once per production (minutes; writes OUTDIR/<tag>/counts.npz)
  python3 hits_per_layer.py scan $STORE/BIB_derived/sim/SR_halo_LCC_V106p2/sim --tag sr_halo
  # 2) tables and plots of one production (no threshold and --thr-kev)
  python3 hits_per_layer.py plot --tag sr_halo --weight 0.47 --ntot 21641 \\
          --short "SR halo" --subtitle "LCC V106.2 @ Z, one beam" \\
          --label "SR halo @ Z, LCC V106.2, own ddsim (mdi_v2), one beam"
  # 3) several productions on one log axis for every threshold, and README.md with all numbers
  python3 hits_per_layer.py compare --tags sr_halo sr_core ipc
  # physics signal (one event is not a bunch crossing): --events-per-bx = luminosity x cross-section / BX rate;
  # its own plots are per event, the comparison shows one event (solid) and the average per BX (dashed)
  python3 hits_per_layer.py plot --tag qq --events-per-bx 1.15e-3 --short "Z to qq" --subtitle "ee to qq at 91.2 GeV" --label "..."
  # 4) where the hot sensors are: sensor positions once (from a sample that hits every sensor), then z-phi maps
  python3 hits_per_layer.py sensors $STORE/BIB_derived/sim/SR_halo_LCC_V106p2/sim
  python3 hits_per_layer.py map --tag sr_halo
  # 5) beam losses: scan every production, sum them with their weights, then plot the sum like any other tag
  #    (analysis/loss_per_layer.sh does this for all sources, weights from the generation logs)
  python3 hits_per_layer.py combine --tag touschek --parts loss_parts/touschek_eplus_up_LCC_V106p2=0.001682 ...
  python3 hits_per_layer.py plot --tag touschek --short "Touschek" --subtitle "LCC V106.2 @ Z, both beams"
Figures are written as PNG, PDF and SVG with a transparent background unless --opaque is given.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

COLL = "VertexBarrelCollection"
CID = f"{COLL}/{COLL}.cellID"
EDEP = f"{COLL}/{COLL}.eDep"
DEFAULT_ENCODING = "system:5,side:-2,layer:5,module:12,sensor:8,x:32:-16,y:-16"
NL = 5                                        # vertex-barrel layers 0-4
# scan ladder: 0/50/100/150/200/278/400/500/700/1000 electrons (realistic thresholds), then 5-100 keV to show where the
# deposits end (typical deposit 10-35 keV; SR has nothing above 100-200 keV), about seven points per decade. The index
# of a threshold is part of the plot file names: keep the first ten (the electron range) where they are.
THRESHOLDS_KEV = (0.0, 0.18, 0.36, 0.54, 0.72, 1.0, 1.44, 1.8, 2.52, 3.6,
                  5.0, 7.0, 10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 70.0, 100.0)
STD_MAX_KEV = 3.6                             # 'scan_*' plots and the common axis of the standard comparison plots stop here
PLOT_THRESHOLDS_KEV = (0.0, 0.36, 1.0, 1.8)   # thresholds overlaid in the '_thresholds' plot of one sample (none, 100, 278, 500 electrons)
COMPARE_THRESHOLDS_KEV = (0.0,)               # per-layer comparison plots: no threshold only; the scan plots show the rest
EV_PER_PAIR = 3.6
BX_RATE_MHZ = 37.04                           # bunch-crossing rate, LCC V106 at the Z (11,200 bunches x 3307 Hz)
LOW32 = np.uint64(0xFFFFFFFF)                 # system, side, layer, module, sensor = one sensor
INK, GRID = "#0b0b0b", "#d9d8d2"
# categorical slots 1-6 in the fixed order of the dataviz reference palette (blue, orange, aqua, yellow, magenta, green);
# validated for lines (adjacent pairs) on white. Not separable by colour alone for all pairs: every curve of the
# comparison plots also has its direct label, and the samples are listed in the order they lie on the plot.
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#f2a600", "#ee7fac", "#008a17")
SIGNAL = "#52514e"                            # physics signal: neutral ink, solid = one event, dashed = average per BX
ORDINAL = ("#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b")  # one hue, light -> dark
THR_COLORS = ("#52514e", "#2a78d6", "#eb6834", "#1baf7a")   # up to four thresholds: ink for 'no threshold', then the three validated hues
# five thresholds: five hues, light -> dark with the threshold; every pair is separable on white, also with a colour
# vision deficiency (validate_palette --pairs all: worst pair dE 18.4 simulated, 19.7 normal)
THR_COLORS5 = ("#00addc", "#eb6834", "#b72467", "#6a4ce2", "#0b0b0b")
# six: green before the last one. Neighbours in the threshold order stay separable (validate_palette, adjacent pairs: worst
# dE 19.0 simulated); green and orange are not separable with a protan deficiency, but they are never neighbours in the stack
THR_COLORS6 = THR_COLORS5[:4] + ("#008a17",) + THR_COLORS5[4:]


def avg_label(m) -> str:
    """Legend text of the per-crossing average of a physics sample: how many crossings per event."""
    return f"{m['short']}, BX average (1 per {1.0 / m['events_per_bx']:,.0f} BX)"


def thr_colors(n: int):
    """Colours for n overlaid thresholds: distinct hues up to six, the one-hue ramp beyond."""
    if n <= len(THR_COLORS):
        return list(THR_COLORS[:n])
    if n in (len(THR_COLORS5), len(THR_COLORS6)):
        return list(THR_COLORS5 if n == len(THR_COLORS5) else THR_COLORS6)
    return [ORDINAL[int(round(i * (len(ORDINAL) - 1) / max(n - 1, 1)))] for i in range(n)]
LAYER_AXIS = "vertex-barrel layer (0-2 inner barrel, 3-4 MAPS)"
# MAPS_o1_v01 vertex barrel: sensors per layer, sensitive area per sensor [cm2], pixels per sensor
# (L0-2: 6.4 x 32 mm, 25 um pixels; L3-4: 18.6 x 19.8 mm, 20 um MAPS pixels; as in plot_bib_truth.py)
SENSORS = (90, 240, 540, 736, 3264)
SENSOR_CM2 = (0.64 * 3.2,) * 3 + (1.86 * 1.98,) * 2
SENSOR_PIX = (256 * 1280,) * 3 + (930 * 990,) * 2
AREA_CM2 = tuple(n * a for n, a in zip(SENSORS, SENSOR_CM2))
NPIX = tuple(n * p for n, p in zip(SENSORS, SENSOR_PIX))
MIN_RAW_PEAK = 20                             # a hottest-sensor dot is drawn only above this raw count
MIN_RAW_BAND = 10                             # the 10-90% band is drawn only above this mean raw count per sensor
QNAME = ("hits", "fired pixels")
QAXIS = ("SimTrackerHits", "fired pixels")


# ---------------------------------------------------------------- cellID
def field(encoding: str, name: str) -> tuple[int, int]:
    """(offset, width) of a field of a DD4hep BitField64 description."""
    off = 0
    for item in encoding.split(","):
        p = item.strip().split(":")
        if len(p) == 3:
            off, width = int(p[1]), abs(int(p[2]))
        else:
            width = abs(int(p[1]))
        if p[0] == name:
            return off, width
        off += width
    raise KeyError(name)


def bits(a, off_width):
    off, width = off_width
    return ((a >> np.uint64(off)) & np.uint64((1 << width) - 1)).astype(np.int64)


def read_encoding(path: str) -> str:
    """cellID encoding of the collection from the file metadata, or the MAPS_o1_v01 default."""
    import uproot
    try:
        with uproot.open(path) as f:
            for tree in ("metadata", "podio_metadata"):
                if tree not in f:
                    continue
                t = f[tree]
                kb = [b for b in t.keys() if b.endswith("GPStringKeys")]
                vb = [b for b in t.keys() if b.endswith("GPStringValues")]
                if not kb or not vb:
                    continue
                keys, vals = t[kb[0]].array(library="np")[0], t[vb[0]].array(library="np")[0]
                for k, v in zip(keys, vals):
                    if str(k) == f"{COLL}__CellIDEncoding":
                        v = v[0] if not isinstance(v, str) else v
                        return str(v)
    except Exception:                                    # noqa: BLE001
        pass
    return DEFAULT_ENCODING


# ---------------------------------------------------------------- scan
_CFG: dict = {}


def _init(layer_field, thr_gev):
    _CFG.update(layer=layer_field, thr=tuple(thr_gev))


def scan_file(path: str):
    """Per-layer and per-sensor counts of one file for every threshold: [threshold, hits|pixels, layer]."""
    import uproot
    try:
        with uproot.open(path) as f:
            a = f["events"].arrays([CID, EDEP], library="np")
    except Exception as exc:                             # noqa: BLE001
        return path, None, f"{type(exc).__name__}: {exc}"
    thr = _CFG["thr"]; nk = len(thr)
    s = np.zeros((nk, 2, NL)); s2 = np.zeros((nk, 2, NL)); other = 0
    hit = np.zeros(NL + 1)                               # events with a hit in layer 0..4, and in any layer
    sens: dict[int, np.ndarray] = {}
    for cid, ed in zip(a[CID], a[EDEP]):
        if len(cid) == 0:
            continue
        lay = bits(cid, _CFG["layer"])
        other += int((lay >= NL).sum())
        pix, inv = np.unique(cid, return_inverse=True)
        esum = np.bincount(inv, weights=ed, minlength=len(pix))        # energy collected by each fired pixel
        play = bits(pix, _CFG["layer"])
        c = np.zeros((nk, 2, NL))
        for k, t in enumerate(thr):
            for q, (layers, keys) in enumerate(((lay[ed >= t], (cid & LOW32)[ed >= t]),
                                                (play[esum >= t], (pix & LOW32)[esum >= t]))):
                c[k, q] = np.bincount(layers, minlength=NL)[:NL]
                u, n = np.unique(keys, return_counts=True)
                for key, cnt in zip(u.tolist(), n.tolist()):
                    row = sens.get(key)
                    if row is None:
                        row = sens[key] = np.zeros((nk, 2))
                    row[k, q] += cnt
        s += c; s2 += c * c
        hit[:NL] += c[0, 0] > 0; hit[NL] += 1
    keys = np.fromiter(sens.keys(), dtype=np.uint64, count=len(sens))
    vals = np.stack(list(sens.values())) if sens else np.zeros((0, nk, 2))
    return path, (len(a[CID]), s, s2, other, keys, vals, hit), None


def cmd_scan(args):
    from multiprocessing import Pool
    src = Path(args.simdir)
    files = [str(src)] if src.is_file() else sorted(str(p) for p in src.glob("*.edm4hep.root"))
    if args.limit:
        files = files[: args.limit]
    if not files:
        sys.exit(f"no *.edm4hep.root under {src}")
    thr = sorted(set(args.thresholds_kev) | {0.0})
    enc = read_encoding(files[0])
    lf = field(enc, "layer")
    out = Path(args.outdir) / args.tag
    out.mkdir(parents=True, exist_ok=True)
    print(f"[scan] {len(files)} files, encoding '{enc}', thresholds {thr} keV, {args.workers} workers")
    nk = len(thr)
    nev = np.zeros(len(files), dtype=np.int64)
    tot = np.zeros((nk, 2, NL)); s2 = np.zeros((nk, 2, NL)); failed = []; other = 0; hit = np.zeros(NL + 1)
    sens: dict[int, np.ndarray] = {}
    index = {p: i for i, p in enumerate(files)}
    with Pool(args.workers, initializer=_init, initargs=(lf, [t * 1e-6 for t in thr])) as pool:
        for n, (path, res, err) in enumerate(pool.imap_unordered(scan_file, files, chunksize=4), 1):
            if res is None:
                failed.append(f"{path}  {err}")
            else:
                nev[index[path]] = res[0]
                tot += res[1]; s2 += res[2]; other += res[3]; hit += res[6]
                for key, row in zip(res[4].tolist(), res[5]):
                    acc = sens.get(key)
                    if acc is None:
                        sens[key] = row.copy()
                    else:
                        acc += row
            if n % 1000 == 0 or n == len(files):
                print(f"[scan] {n}/{len(files)} files, {int(nev.sum())} events", flush=True)
    keys = np.array(sorted(sens), dtype=np.uint64)
    np.savez_compressed(out / "counts.npz", files=np.array([Path(p).name for p in files]), events=nev, total=tot, sum2=s2,
                        thresholds_kev=np.array(thr), sensor_keys=keys,
                        sensor_counts=np.stack([sens[int(k)] for k in keys]) if len(keys) else np.zeros((0, nk, 2)),
                        other_layers=other, encoding=enc, simdir=str(src), events_hit=hit)
    (out / "failed_files.txt").write_text("\n".join(failed) + ("\n" if failed else ""))
    print(f"[scan] events {int(nev.sum())}, unreadable files {len(failed)}, hits outside layers 0-4: {other}, sensors hit: {len(keys)}")
    print(f"[scan] events with a hit: {int(hit[NL])} (" + "  ".join(f"L{l}={int(v)}" for l, v in enumerate(hit[:NL])) + ")")
    for k, t in enumerate(thr):
        for q in range(2):
            print(f"[scan] thr {t:4g} keV {QNAME[q]:12s} " + "  ".join(f"L{l}={int(v)}" for l, v in enumerate(tot[k, q])))
    print(f"[scan] -> {out / 'counts.npz'}")


# ---------------------------------------------------------------- numbers
def load(outdir: Path, tag: str):
    d = np.load(outdir / tag / "counts.npz", allow_pickle=False)
    if "sensor_keys" not in d:
        sys.exit(f"{outdir / tag / 'counts.npz'} was written by an older version: run 'scan' again")
    n = int(d["events"].sum()); tot = d["total"]; enc = str(d["encoding"])
    comb = "sensor_var" in d                              # written by 'combine': already per BX, events = 1
    if comb:
        with np.errstate(divide="ignore", invalid="ignore"):
            neff = np.where(d["total_var"] > 0, tot * tot / d["total_var"], 0.0)
    return {"events": n, "total": tot,
            "err": d["err"] if comb else np.sqrt(np.clip(d["sum2"] - tot * tot / max(n, 1), 0, None)),
            "neff": neff if comb else tot,                # equivalent raw counts (binomial and sqrt(N) errors)
            "thr": [float(t) for t in d["thresholds_kev"]], "simdir": str(d["simdir"]),
            "s_layer": bits(d["sensor_keys"], field(enc, "layer")), "s_module": bits(d["sensor_keys"], field(enc, "module")),
            "s_counts": d["sensor_counts"], "s_var": d["sensor_var"] if comb else d["sensor_counts"],
            "parts": int(d["n_parts"]) if comb else 0, "events_raw": int(d["events_raw"]) if comb else n}


def peaks(r, k: int, q: int):
    """Raw count of the hottest sensor and of the hottest module of each layer."""
    sensor, module = np.zeros(NL), np.zeros(NL)
    for l in range(NL):
        m = r["s_layer"] == l
        c = r["s_counts"][m][:, k, q]
        if c.size:
            sensor[l] = c.max()
            module[l] = np.bincount(r["s_module"][m], weights=c).max()
    return sensor, module


def peak_stat(r, k: int, q: int):
    """Statistical error (in count units) and equivalent raw count of the hottest sensor of each layer:
    sqrt(count) and the count for one production, from the weighted variance of that sensor for a combination."""
    err, neff = np.zeros(NL), np.zeros(NL)
    for l in range(NL):
        m = r["s_layer"] == l
        c = r["s_counts"][m][:, k, q]
        if c.size and c.max() > 0:
            i = int(c.argmax()); var = float(r["s_var"][m][i, k, q])
            err[l] = math.sqrt(var); neff[l] = c[i] ** 2 / var
    return err, neff


def spread(r, k: int, q: int):
    """10th and 90th percentile of the raw count per sensor in each layer (sensors never hit count as zero)."""
    lo, hi = np.zeros(NL), np.zeros(NL)
    for l in range(NL):
        c = r["s_counts"][r["s_layer"] == l][:, k, q]
        lo[l], hi[l] = np.percentile(np.concatenate([c, np.zeros(max(0, SENSORS[l] - len(c)))]), [10, 90])
    return lo, hi


def kthr(r, thr_kev: float) -> int:
    for k, t in enumerate(r["thr"]):
        if abs(t - thr_kev) < 1e-9:
            return k
    sys.exit(f"threshold {thr_kev} keV was not scanned; available: {r['thr']}")


def scale_of(n_events: int, weight, ntot):
    return weight * ntot / n_events if weight else 1.0 / n_events


def thr_text(t: float) -> str:
    return "no threshold" if t == 0 else f"threshold {t:g} keV ({t * 1000 / EV_PER_PAIR:.0f} electrons)"


def thr_slug(k: int, t: float) -> str:
    return f"thr{k}_" + ("none" if t == 0 else f"{t:g}keV".replace(".", "p"))


def sig(v: float, n: int = 3) -> str:
    if v == 0:
        return "0"
    r = float(f"{v:.{n}g}")
    if abs(r) >= 1000:
        return f"{r:,.0f}"
    return f"{r:.{max(0, n - 1 - int(math.floor(math.log10(abs(r)))))}f}"


def full(v: float) -> str:
    """Bin label of the plots: two decimal places (scientific with two decimals below 0.1)."""
    return f"{v:,.2f}" if v == 0 or abs(v) >= 0.1 else f"{v:.2e}"


def pm(v: float, e: float) -> str:
    if v == 0:
        return "0"
    if e <= 0:
        return sig(v, 4)
    d = max(0, 1 - int(math.floor(math.log10(e))))            # two significant digits of the error
    if d > 4:
        return f"{v:.2e} ± {e:.1e}"
    return f"{v:,.{d}f} ± {e:,.{d}f}"


# ---------------------------------------------------------------- drawing
def setup():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica", "Arial", "Liberation Sans", "Nimbus Sans", "DejaVu Sans"],
        "pdf.fonttype": 42, "svg.fonttype": "path", "axes.linewidth": 1.0, "text.color": INK, "axes.labelcolor": INK,
        "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK,
    })
    return plt


def frame(plt, title, sample, right=0.93):
    """Canvas in the layout of the labelled bib-studies plots: title, grey sample line, ticks on all sides."""
    fig = plt.figure(figsize=(9.0, 6.5))
    ax = fig.add_axes([0.15, 0.14, right - 0.15, 0.72])
    ax.tick_params(which="both", direction="in", top=True, right=True, labelsize=14)
    ax.tick_params(which="major", length=9); ax.tick_params(which="minor", length=4.5)
    ax.set_xlim(-0.5, NL - 0.5); ax.set_xticks(range(NL))
    ax.set_xlabel(LAYER_AXIS, fontsize=15, loc="right", labelpad=10)
    for txt, y, size, kw in ((title, 0.945, 15.5, {"fontweight": "bold"}),
                            (sample, 0.895, 10.5, {"fontweight": "bold", "color": "#6f6e6a"})):
        t = fig.text(0.15, y, txt, fontsize=size, **kw)
        fig.canvas.draw()
        width = t.get_window_extent().width / fig.bbox.width
        if width > 0.93 - 0.15:
            t.set_fontsize(size * (0.93 - 0.15) / width)
    return fig, ax


def save(fig, stem: Path, opaque: bool):
    """PNG (slides, web), PDF (print) and SVG (vector for PowerPoint) of every figure."""
    stem.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf", "svg"):
        fig.savefig(stem.with_suffix("." + ext), dpi=150, transparent=not opaque,
                    facecolor="white" if opaque else "none")


def log_axis(ax, lo, hi):
    from matplotlib.ticker import LogLocator
    ax.set_yscale("log")
    ax.set_ylim(10 ** math.floor(math.log10(lo) - 0.3), 10 ** (math.ceil(math.log10(hi)) + 1))
    ax.yaxis.set_major_locator(LogLocator(base=10, numticks=15))
    ax.yaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=100))
    ax.grid(axis="y", which="major", color=GRID, lw=0.8); ax.set_axisbelow(True)


def one_plot(plt, vals, errs, title, sample, ylabel, stem, opaque):
    """One sample, linear axis: the bib-studies per-layer histogram."""
    from matplotlib.ticker import AutoMinorLocator, FuncFormatter
    fig, ax = frame(plt, title, sample)
    edges = np.arange(-0.5, NL + 0.5, 1.0); x = np.arange(NL)
    ax.stairs(vals, edges, baseline=None, color=SERIES[0], lw=2.2)
    ax.errorbar(x, vals, yerr=errs, fmt="none", ecolor=INK, elinewidth=1.1, capsize=3.5)
    top = float(np.max(vals + errs)) if np.max(vals) > 0 else 1.0
    ax.set_ylim(0, top * 1.16)
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if top >= 20 else f"{v:g}"))
    ax.set_ylabel(ylabel, fontsize=15, loc="top", labelpad=12)
    for xi, v, e in zip(x, vals, errs):
        ax.annotate(full(v), (xi, v + e), xytext=(0, 6), textcoords="offset points",
                    ha="center", va="bottom", fontsize=13, color=INK)
    save(fig, stem, opaque); plt.close(fig)


def drawable_band(r, k, q, factor):
    """10-90% range of the sensors in plot units, zeroed (= not drawn) in the layers where the sensors hold fewer
    than MIN_RAW_BAND raw counts on average: there the range is counting noise and its lower edge is often zero."""
    lo, hi = spread(r, k, q)
    ok = lo > 0                                          # a zero lower edge cannot be drawn on the log axis
    return np.where(ok, lo, 0.0) * factor, np.where(ok, hi, 0.0) * factor


def draw_band(ax, lo, hi, color, label=None):
    """Shaded 10-90% range of the sensors of each layer (layers with a zero edge are skipped)."""
    for l in range(NL):
        if hi[l] <= 0 or lo[l] <= 0:
            continue
        ax.fill_between([l - 0.5, l + 0.5], lo[l], hi[l], color=color, alpha=0.18, lw=0, label=label, zorder=1)
        label = None


def threshold_overlay(plt, r, scale, ks, q, title, sample, ylabel, stem, opaque, ntot_thr=None):
    """One sample, linear axis: the per-layer counts for several thresholds in one figure.
    ks: list of (position in the plotted threshold list, index in the sample's ladder)."""
    from matplotlib.lines import Line2D
    from matplotlib.ticker import AutoMinorLocator, FuncFormatter
    fig, ax = frame(plt, title, sample)
    edges = np.arange(-0.5, NL + 0.5, 1.0); x = np.arange(NL)
    cols = thr_colors(ntot_thr or len(ks))
    handles, labels = [], []
    vals = [(r["total"][k, q] * scale, r["err"][k, q] * scale) for _, k in ks]
    top = max(float(np.max(v + e)) for v, e in vals)
    for (i, k), (v, e) in zip(ks, vals):
        ax.stairs(v, edges, baseline=None, color=cols[i], lw=2.2)
        ax.errorbar(x, v, yerr=e, fmt="o", ms=4.5, color=cols[i], ecolor=INK, elinewidth=1.0, capsize=3)
        t = r["thr"][k]
        handles.append(Line2D([], [], color=cols[i], lw=2.2, marker="o", ms=4.5))
        labels.append("no threshold" if t == 0 else f"{t * 1000 / EV_PER_PAIR:.0f} e ({t:g} keV)")
    v0, e0 = vals[0]; v1, e1 = vals[-1]                 # numbers on the first and the last line only
    for xi in x:
        ax.annotate(full(v0[xi]), (xi, v0[xi] + e0[xi]), xytext=(0, 6), textcoords="offset points", ha="center", va="bottom",
                    fontsize=11.5, color=INK)
        if len(ks) > 1:
            if v1[xi] - e1[xi] > 0.12 * top:              # room below the line
                ax.annotate(full(v1[xi]), (xi, v1[xi] - e1[xi]), xytext=(0, -7), textcoords="offset points", ha="center", va="top",
                            fontsize=11.5, color=INK)
            else:                                         # too close to the axis: stack it above the first label
                ax.annotate(full(v1[xi]), (xi, v0[xi] + e0[xi]), xytext=(0, 22), textcoords="offset points", ha="center", va="bottom",
                            fontsize=11.5, color="#6f6e6a")
    ax.set_ylim(0, top * 1.25)
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if top >= 20 else f"{v:g}"))
    ax.set_ylabel(ylabel, fontsize=15, loc="top", labelpad=12)
    ax.legend(handles, labels, loc="upper right", ncol=2, frameon=False, fontsize=12, handlelength=1.8, columnspacing=1.4, labelcolor=INK)
    save(fig, stem, opaque); plt.close(fig)


def density_plot(plt, mean, mean_err, peak, peak_err, band, title, sample, ylabel, stem, opaque, peak_raw=None):
    """One sample, log axis: layer average per cm2, 10-90% range of the sensors, hottest sensor
    (its raw count is printed when it is below MIN_RAW_PEAK: such a point is counting noise)."""
    fig, ax = frame(plt, title, sample)
    edges = np.arange(-0.5, NL + 0.5, 1.0); x = np.arange(NL)
    ax.stairs(np.where(mean > 0, mean, np.nan), edges, baseline=None, color=SERIES[0], lw=2.2, label="layer average")
    ax.errorbar(x, mean, yerr=np.minimum(mean_err, 0.999 * mean), fmt="none", ecolor=INK, elinewidth=1.0, capsize=3)
    ok = peak > 0
    if ok.any():
        ax.errorbar(x[ok], peak[ok], yerr=np.minimum(peak_err, 0.6 * peak)[ok], fmt="o", ms=8.5, color=SERIES[1],
                    mec="white", mew=1.5, ecolor=INK, elinewidth=1.0, capsize=3, label="hottest sensor", zorder=3)
    pos = np.concatenate([mean[mean > 0], peak[ok], band[0][band[0] > 0]])
    log_axis(ax, pos.min(), pos.max())
    ax.set_ylim(pos.min() / 4.0, pos.max() * 60.0)            # room for the labels below and the legend above
    draw_band(ax, band[0], band[1], SERIES[0], label="10-90% of sensors")
    ax.set_ylabel(ylabel, fontsize=15, loc="top", labelpad=12)
    for xi, m, p in zip(x, mean, peak):
        if m > 0:
            ax.annotate(full(m), (xi, m), xytext=(0, -7), textcoords="offset points", ha="center", va="top", fontsize=12.5, color=INK)
        if p > 0:
            ax.annotate(full(p), (xi, p), xytext=(0, 13), textcoords="offset points", ha="center", va="bottom", fontsize=12.5, color=INK)
            if peak_raw is not None and peak_raw[xi] < MIN_RAW_PEAK:
                ax.annotate(f"({int(peak_raw[xi])} raw)", (xi, p), xytext=(0, 29), textcoords="offset points", ha="center", va="bottom",
                            fontsize=10, color="#6f6e6a")
    if not (band[1] > 0).any():
        ax.text(0.02, 0.86, "10-90% band not drawn: more than a tenth of the sensors\nof every layer have no hit in this sample",
                transform=ax.transAxes, fontsize=10.5, color="#6f6e6a", va="top")
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(n) for n in ("layer average", "10-90% of sensors", "hottest sensor") if n in labels]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc="upper right", frameon=False, fontsize=12.5,
              handlelength=1.6, labelcolor=INK)
    save(fig, stem, opaque); plt.close(fig)


def compare_plot(plt, curves, title, sample, ylabel, ylim, stem, opaque, style_keys=False):
    """Several curves on one log axis, legend rows plus direct labels in the right gutter.
    curve: dict(label, v, e, color, ls, group, peak=(values, errors)|None, band=(10%, 90%)|None);
    group 0 = backgrounds (one colour each), group 1 = physics signal (ink; solid one event, dashed average per BX)."""
    from matplotlib.legend import Legend
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    has_signal = any(c["group"] == 1 for c in curves)
    fig, ax = frame(plt, title, sample, right=0.795 if has_signal else 0.86)
    edges = np.arange(-0.5, NL + 0.5, 1.0); x = np.arange(NL)
    gutter = []
    for c in curves:
        v, e = c["v"], c["e"]
        if not np.isfinite(v).any():
            continue
        y = np.where(v > 0, v, np.nan)
        ax.stairs(y, edges, baseline=None, color=c["color"], lw=2.2, ls=c["ls"])
        ax.errorbar(x, y, yerr=np.minimum(e, 0.999 * v), fmt="none", ecolor=INK, elinewidth=1.0, capsize=3)
        if c.get("band") is not None:
            draw_band(ax, c["band"][0], c["band"][1], c["color"])
        if c.get("peak") is not None:
            pv, pe, praw = c["peak"]
            for weak in (False, True):                   # hollow marker = fewer than MIN_RAW_PEAK raw counts
                ok = (pv > 0) & ((praw < MIN_RAW_PEAK) == weak)
                if ok.any():
                    ax.errorbar(x[ok], pv[ok], yerr=np.minimum(pe, 0.6 * pv)[ok], fmt="o", ms=8, color=c["color"],
                                mfc="white" if weak else c["color"], mec=c["color"] if weak else "white", mew=1.5,
                                ecolor=INK, elinewidth=1.0, capsize=3, zorder=3)
        if v[NL - 1] > 0:                                # direct label in the right gutter (placed below, once the axis is set)
            gutter.append([c.get("gutter", c["label"]), math.log10(v[NL - 1])])
    groups = [g for g in ([c for c in curves if c["group"] == 0], [c for c in curves if c["group"] == 1]) if g]
    groups = [g[i:i + 3] for g in groups for i in range(0, len(g), 3)]      # legend rows of at most three entries
    nrow = len(groups) + (1 if style_keys else 0)
    log_axis(ax, *ylim)
    lo_ax = 10 ** math.floor(math.log10(ylim[0]) - 0.3)
    head = 0.078 * nrow + 0.075                          # fraction of the axis height kept free for the legend rows
    ax.set_ylim(lo_ax, ylim[1] * 10 ** (math.log10(ylim[1] / lo_ax) * head / (1 - head)))
    ax.set_ylabel(ylabel, fontsize=15, loc="top", labelpad=12)
    # gutter labels: text in ink at the last bin of each curve, pushed apart (order kept) where two curves end close together
    gutter.sort(key=lambda g: g[1])
    lo_l, hi_l = (math.log10(t) for t in ax.get_ylim())
    gap = 0.047 * (hi_l - lo_l)
    pos = [g[1] for g in gutter]
    for _ in range(200):
        moved = False
        for i in range(len(pos) - 1):
            d = gap - (pos[i + 1] - pos[i])
            if d > 1e-9:
                pos[i] -= d / 2; pos[i + 1] += d / 2; moved = True
        if not moved:
            break
    shift = max(0.0, lo_l + 0.3 * gap - pos[0]) if pos else 0.0          # keep the lowest label on the axis
    for (text, _), y_ in zip(gutter, pos):
        ax.annotate(text, xy=(1.0, 10 ** (y_ + shift)), xycoords=("axes fraction", "data"), xytext=(8, 0),
                    textcoords="offset points", ha="left", va="center", fontsize=12, color=INK, annotation_clip=False)
    kw = dict(loc="upper left", frameon=False, fontsize=12.5, handlelength=1.6, columnspacing=1.1, borderaxespad=0.9, labelcolor=INK)
    ypos = 1.0
    for g in groups:
        ax.add_artist(Legend(ax, [Line2D([], [], color=c["color"], ls=c["ls"], lw=2.2) for c in g],
                             [c["label"] + (": 0" if np.isfinite(c["v"]).all() and not (c["v"] > 0).any() else "") for c in g],
                             bbox_to_anchor=(0.0, ypos), ncol=len(g), **kw))
        ypos -= 0.078
    if style_keys:                                       # last row: what the dots and the shading are
        ax.add_artist(Legend(ax, [Line2D([], [], marker="o", ls="none", ms=8, color="#6f6e6a", mec="white", mew=1.5),
                                  Patch(color="#6f6e6a", alpha=0.25, lw=0)], ["hottest sensor", "10-90% of sensors"],
                             bbox_to_anchor=(0.0, ypos), ncol=2, **kw))
    save(fig, stem, opaque); plt.close(fig)


def capped(r, tmax):
    """The sample with its ladder cut at tmax [keV] (for the plots of the standard threshold range)."""
    k = [i for i, t in enumerate(r["thr"]) if t <= tmax + 1e-9]
    return {**r, "thr": [r["thr"][i] for i in k], "total": r["total"][k], "err": r["err"][k], "neff": r["neff"][k]}


def scan_plots(plt, rows, outdir, sample, opaque, prefix="scan"):
    """Counts against threshold: one panel per layer, one curve per sample (signal: one event solid, BX average dashed);
    'absolute' on a log axis and 'fraction' = relative to the sample's no-threshold value. A ladder beyond STD_MAX_KEV
    is drawn in keV on a log axis, with a triangle on the axis where a sample has no count left."""
    from matplotlib.lines import Line2D
    wide = max(max(r["thr"]) for _, _, r in rows) > STD_MAX_KEV + 1e-9  # ladder beyond 1000 electrons: keV on a log axis
    for q in (1, 0):
        for mode, per_area in (("absolute", False), ("fraction", False), ("absolute", True)):
            fig = plt.figure(figsize=(15.0, 5.8))
            left, gap, total = 0.055, 0.022, 0.925
            w = (total - (NL - 1) * gap) / NL
            handles, labels = [], []
            any_drop = False
            for l in range(NL):
                ax = fig.add_axes([left + l * (w + gap), 0.13, w, 0.62 if len(rows) <= 4 else 0.58])
                ci = 0
                drops = []                                   # (x, y of the last non-zero point, x of the first zero, colour)
                for tag, m, r in rows:
                    thr = r["thr"]; xe = np.array(thr) * (1.0 if wide else 1000 / EV_PER_PAIR)   # each sample on its own ladder
                    v, e = r["total"][:, q, l] * m["scale"], r["err"][:, q, l] * m["scale"]
                    if per_area:
                        v, e = v / AREA_CM2[l], e / AREA_CM2[l]
                    valid = np.array(thr) >= m.get("valid_from_kev", 0.0) - 1e-9     # a sample simulated with a step cut
                    sig = bool(m.get("events_per_bx"))
                    color = SIGNAL if sig else SERIES[ci % len(SERIES)]
                    if mode == "fraction":                       # binomial error from the raw counts (the scale cancels)
                        raw = r["total"][:, q, l]
                        ok = valid.any() and raw[valid][0] > 0
                        ref = raw[valid][0] if ok else np.nan
                        v = raw / ref
                        e = np.sqrt(np.clip(v * (1 - v), 0, None) / (r["neff"][:, q, l][valid][0] if ok else np.nan))
                    y = np.where(valid, v, np.nan)
                    nz = np.flatnonzero(np.nan_to_num(y) > 0)
                    if mode == "absolute" and len(nz) and nz[-1] < len(y) - 1 and not np.isnan(y[nz[-1] + 1:]).any():
                        drops.append((xe[nz[-1]], y[nz[-1]], xe[nz[-1] + 1], color))
                    if mode == "absolute":                       # zeros are not on a log axis: end the line at the last count
                        y = np.where(np.nan_to_num(y) > 0, y, np.nan)
                    curves = [(y, e, "-", f"{m['short']}, one event" if sig else m["short"])]
                    if sig and mode == "absolute":
                        curves.append((y * m["events_per_bx"], e * m["events_per_bx"], (0, (4, 2)), avg_label(m)))
                    for yy, ee, ls, lab in curves:
                        ax.errorbar(xe, yy, yerr=np.minimum(ee, 0.999 * np.nan_to_num(yy, nan=1.0)) if mode == "absolute" else ee,
                                    color=color, marker="o", ms=5, lw=1.8, ls=ls, capsize=2, ecolor=INK, elinewidth=0.8)
                        if l == 0:
                            handles.append(Line2D([], [], color=color, marker="o", ms=5, lw=1.8, ls=ls)); labels.append(lab)
                    if not sig:
                        ci += 1
                ax.set_title(f"L{l}", fontsize=12.5, loc="left", pad=6)
                ax.tick_params(direction="in", top=True, right=True, labelsize=11)
                if wide:                                     # 0 = no threshold stays on the axis (linear below 0.1 keV)
                    top = max(max(r["thr"]) for _, _, r in rows)
                    ticks = [t for t in (0, 1, 10, 100, 1000) if t <= top * 1.001]
                    ax.set_xscale("symlog", linthresh=0.1, linscale=0.45); ax.set_xlim(-0.04, top * 2)
                    ax.set_xticks(ticks); ax.set_xticklabels([f"{t:g}" for t in ticks]); ax.minorticks_off()
                    ax.set_xlabel("threshold [keV]", fontsize=12)
                else:
                    ax.set_xlim(-40, 1050); ax.set_xlabel("threshold [electrons]", fontsize=12)
                if mode == "absolute":
                    ax.set_yscale("log"); ax.grid(axis="y", which="major", color=GRID, lw=0.8); ax.set_axisbelow(True)
                    lo_y, hi_y = ax.get_ylim()
                    for x1, y1, x0, col in drops:            # zero counts from x0 on: dotted drop to a triangle on the axis
                        ax.plot([x1, x0], [y1, lo_y], ls=(0, (1, 1.5)), lw=1.6, color=col, zorder=2)
                        ax.plot([x0], [lo_y], marker="v", ms=9, color=col, mec="white", mew=1.2, clip_on=False, zorder=6)
                    ax.set_ylim(lo_y, hi_y); any_drop = any_drop or bool(drops)
                else:
                    ax.set_ylim(0, 1.15); ax.axhline(1.0, color=GRID, lw=0.8, zorder=0)
                if l == 0:
                    ax.set_ylabel(("SimTrackerHits" if q == 0 else "fired pixels") +
                                  (" per BX per cm²" if per_area else " per BX (whole layer)" if mode == "absolute" else ", fraction of the no-threshold value"), fontsize=12)
            if any_drop:
                handles.append(Line2D([], [], color="#6f6e6a", marker="v", ms=8, mec="white", mew=1.2, ls=(0, (1, 1.5)), lw=1.6))
                labels.append("no count from this threshold on")
            fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(left, 0.89), ncol=min(len(handles), 4), frameon=False,
                       fontsize=12, handlelength=1.8, columnspacing=1.6, labelcolor=INK, labelspacing=0.3)
            fig.text(left, 0.945, f"{QNAME[q].capitalize()}" + (" per BX per cm²" if per_area else "") + " against threshold"
                     + (", relative to no threshold" if mode == "fraction" else ""), fontsize=15.5, fontweight="bold")
            fig.text(left, 0.905, f"{sample}; thresholds on the energy summed in the pixel (hits: energy of the hit)",
                     fontsize=10.5, fontweight="bold", color="#6f6e6a")
            save(fig, outdir / f"{prefix}_{'fired_pixels' if q else 'hits'}_{'per_BX_per_cm2' if per_area else 'per_layer'}_{mode}", opaque); plt.close(fig)


def threshold_panels(plt, rows, idx, tlist, q, per_area, outdir, sample, opaque, cols=0):
    """One panel per sample, the plotted thresholds overlaid (light = low, dark = high); per cm2 panels on a log axis.
    cols > 0: compact grid of that many columns for a slide (larger type, no numbers on the lines, legend in the free cell;
    one row when cols >= the number of samples: taller panels, legend in a row above them)."""
    from matplotlib.lines import Line2D
    from matplotlib.ticker import AutoMinorLocator, FuncFormatter
    n = len(rows)
    compact = cols > 0
    ncol = min(cols, n) if compact else n
    nrow = math.ceil(n / ncol)
    strip = compact and nrow == 1                       # one wide row for the full width of a slide
    if strip:
        fig = plt.figure(figsize=(2.3 * ncol + 0.9, 5.0))
        left, gap, bottom, vgap, h, fs = 0.055, 0.036, 0.125, 0.0, 0.59, 13.0
    elif compact:
        fig = plt.figure(figsize=(2.75 * ncol + 0.9, 2.55 * nrow + 1.25))
        left, gap, bottom, vgap = 0.085, 0.052, 0.085, 0.105
        h = (0.86 - bottom - vgap * (nrow - 1)) / nrow
        fs = 13.0
    else:
        fig = plt.figure(figsize=(4.6 * n + 1.0, 6.0))
        left, gap, bottom, vgap, h, fs = 0.06, 0.035, 0.12, 0.0, 0.63, 12.0
    w = (0.98 - left - gap * (ncol - 1)) / ncol
    edges = np.arange(-0.5, NL + 0.5, 1.0); x = np.arange(NL)
    cols = thr_colors(len(tlist))
    handles, labels = [], []
    for j, (tag, m, r) in enumerate(rows):
        rj, cj = divmod(j, ncol)
        ax = fig.add_axes([left + cj * (w + gap), bottom + (nrow - 1 - rj) * (h + vgap), w, h])
        unit = m.get("unit", "BX")
        vals = []
        for i, t in enumerate(tlist):
            k = idx(r, t)
            if k is None or t < m.get("valid_from_kev", 0.0) - 1e-9:
                continue
            v, e = r["total"][k, q] * m["scale"], r["err"][k, q] * m["scale"]
            if per_area:
                v, e = v / AREA_CM2, e / AREA_CM2
            vals.append((i, v, e))
            # compact: the low thresholds are drawn first and wider, so lines that coincide stay visible under the later ones
            lw = 3.6 - 1.8 * i / max(len(tlist) - 1, 1) if compact else 2.0
            ax.stairs(np.where(v > 0, v, np.nan) if per_area else v, edges, baseline=None, color=cols[i], lw=lw)
            ax.errorbar(x, v, yerr=np.minimum(e, 0.999 * v) if per_area else e, fmt="o", ms=4, color=cols[i], ecolor=INK, elinewidth=0.9, capsize=2.5)
            if j == 0 or len(handles) < len(tlist):
                if not any(l_ == ("no threshold" if t == 0 else f"{t * 1000 / EV_PER_PAIR:.0f} e ({t:g} keV)") for l_ in labels):
                    handles.append(Line2D([], [], color=cols[i], lw=lw, marker="o", ms=4))
                    labels.append("no threshold" if t == 0 else f"{t * 1000 / EV_PER_PAIR:.0f} e ({t:g} keV)")
        if not vals:
            continue
        top = max(float(np.max(v + e)) for _, v, e in vals)
        if per_area:
            pos = np.concatenate([v[v > 0] for _, v, _ in vals])
            log_axis(ax, pos.min(), pos.max()); ax.set_ylim(pos.min() / 3.0, top * 6.0)
        else:
            ax.set_ylim(0, top * 1.28); ax.yaxis.set_minor_locator(AutoMinorLocator())
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v_, _: f"{v_:,.0f}" if top >= 20 else f"{v_:g}"))
        _, v0, e0 = vals[0]; _, v1, e1 = vals[-1]
        for xi in ([] if compact else x):                 # numbers on the lightest and the darkest line
            ax.annotate(full(v0[xi]), (xi, v0[xi] + e0[xi]), xytext=(0, 5), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, color=INK)
            if len(vals) > 1:
                below = (v1[xi] > 0) and ((v1[xi] / 3 > ax.get_ylim()[0]) if per_area else (v1[xi] - e1[xi] > 0.12 * top))
                if below:
                    ax.annotate(full(v1[xi]), (xi, v1[xi] - e1[xi]), xytext=(0, -6), textcoords="offset points", ha="center", va="top", fontsize=8.5, color=INK)
                else:
                    ax.annotate(full(v1[xi]), (xi, v0[xi] + e0[xi]), xytext=(0, 17), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, color="#6f6e6a")
        ax.set_xlim(-0.5, NL - 0.5); ax.set_xticks(range(NL))
        ax.tick_params(which="both", direction="in", top=True, right=True, labelsize=fs - 1)
        ax.set_title(m["short"] + (f" (per {unit})" if unit != "BX" else ""), fontsize=fs + 0.5, loc="left", pad=6)
        if rj == nrow - 1 or j + ncol >= n:               # lowest panel of its column
            ax.set_xlabel("layer", fontsize=fs)
        if cj == 0:
            ax.set_ylabel((QAXIS[q] if per_area or q == 0 else "distinct fired pixels") + (" per BX per cm²" if per_area else " per BX (whole layer)"), fontsize=fs)
    if compact and n < nrow * ncol:                       # legend in the first free cell of the grid
        fig.legend(handles, labels, loc="center left", bbox_to_anchor=(left + (n % ncol) * (w + gap) + 0.01, bottom + 0.5 * h), ncol=1,
                   frameon=False, fontsize=fs, handlelength=1.8, labelspacing=0.55, labelcolor=INK, title="threshold", title_fontsize=fs,
                   alignment="left")
    else:
        fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(left, 0.88 if strip else 0.875), ncol=len(handles), frameon=False,
                   fontsize=fs if strip else 12, handlelength=1.8, columnspacing=1.6, labelcolor=INK)
    fig.text(left, 0.955 if compact else 0.945, f"{QNAME[q].capitalize()}" + (" per BX per cm²" if per_area else " per BX") + ", thresholds compared", fontsize=15.5, fontweight="bold")
    fig.text(left, 0.915 if compact else 0.905, f"{sample}; threshold on the " + ("energy of the hit" if q == 0 else "energy summed in the pixel") +
             "; a physics sample is shown per event", fontsize=10.5, fontweight="bold", color="#6f6e6a")
    save(fig, outdir / f"thresholds_{'hits' if q == 0 else 'fired_pixels'}_{'per_BX_per_cm2' if per_area else 'per_layer'}", opaque); plt.close(fig)


# ---------------------------------------------------------------- tables
def scan_table(r, scale, q):
    """Markdown rows: one line per threshold, one column per layer."""
    out = ["| threshold | L0 | L1 | L2 | L3 | L4 | all |", "|---|---|---|---|---|---|---|"]
    for k, t in enumerate(r["thr"]):
        v, e = r["total"][k, q] * scale, r["err"][k, q] * scale
        name = "none" if t == 0 else f"{t:g} keV ({t * 1000 / EV_PER_PAIR:.0f} e)"
        out.append(f"| {name} | " + " | ".join(pm(a, b) for a, b in zip(v, e)) + f" | {pm(v.sum(), math.sqrt((e ** 2).sum()))} |")
    return out


def area_table(r, scale, k, unit="BX"):
    """Markdown rows: densities, per-sensor and per-module numbers for threshold index k."""
    hs, _ = peaks(r, k, 0); ps, pmod = peaks(r, k, 1)
    _, pn = peak_stat(r, k, 1)
    lo, hi = spread(r, k, 1)
    v = r["total"][k] * scale
    out = [("| layer | area [cm²] | sensors | hits / BX / cm² | fired px / BX / cm² | 10% sensor: fired px / BX / cm² "
            "| 90% sensor: fired px / BX / cm² | hottest sensor: hits / BX / cm² "
            "| hottest sensor: fired px / BX / cm² | fired px / sensor / BX | hottest sensor: fired px / BX "
            "| hottest module: fired px / BX | pixel occupancy / BX | hottest sensor: occupancy / BX |").replace("/ BX", f"/ {unit}"),
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for l in range(NL):
        out.append(f"| {l} | {AREA_CM2[l]:,.1f} | {SENSORS[l]} | {v[0][l] / AREA_CM2[l]:.3g} | {v[1][l] / AREA_CM2[l]:.3g} "
                   f"| {lo[l] * scale / SENSOR_CM2[l]:.3g} | {hi[l] * scale / SENSOR_CM2[l]:.3g} "
                   f"| {hs[l] * scale / SENSOR_CM2[l]:.3g} | {ps[l] * scale / SENSOR_CM2[l]:.3g} ({int(round(pn[l]))} raw) "
                   f"| {v[1][l] / SENSORS[l]:.3g} | {ps[l] * scale:.3g} | {pmod[l] * scale:.3g} "
                   f"| {v[1][l] / NPIX[l]:.2e} | {ps[l] * scale / SENSOR_PIX[l]:.2e} |")
    return out


def cmd_plot(args):
    outdir = Path(args.outdir); r = load(outdir, args.tag)
    signal = bool(args.events_per_bx)
    unit = "event" if signal else "BX"                      # a physics event is not a bunch crossing
    scale = 1.0 / r["events"] if signal else scale_of(r["events"], args.weight, args.ntot)
    label = args.label or args.tag
    name, sub = args.short or label, args.subtitle or label
    plt = setup(); d = outdir / args.tag
    k1 = kthr(r, args.thr_kev)
    for k, suffix in ((0, ""),):                        # no threshold; thresholds live in *_thresholds and in compare/
        cut = thr_text(r["thr"][k])
        v, e = r["total"][k] * scale, r["err"][k] * scale
        for q, stem in ((0, "h_avg_hits_x_layer"), (1, "h_avg_firing_cells_x_layer")):
            one_plot(plt, v[q], e[q], f"{name}: {QNAME[q]} per {unit}", f"{sub}, {cut}",
                     ("SimTrackerHits" if q == 0 else "distinct fired pixels") + f" per {unit} (whole layer)", d / (stem + suffix), args.opaque)
        for q, stem in ((0, f"h_hits_per_{unit}_per_cm2_x_layer"), (1, f"h_fired_pixels_per_{unit}_per_cm2_x_layer")):
            raw, _ = peaks(r, k, q); perr, pn = peak_stat(r, k, q)
            band = drawable_band(r, k, q, scale / np.array(SENSOR_CM2))
            density_plot(plt, v[q] / AREA_CM2, e[q] / AREA_CM2, raw * scale / SENSOR_CM2, perr * scale / SENSOR_CM2, band,
                         f"{name}: {QNAME[q]} per {unit} per cm²", f"{sub}, {cut}", f"{QAXIS[q]} per {unit} per cm²",
                         d / (stem + suffix), args.opaque, peak_raw=pn)
    tlist = [t for t in r["thr"] if not args.plot_thresholds or any(abs(t - x) < 1e-9 for x in args.plot_thresholds)]
    ks = [(i, kthr(r, t)) for i, t in enumerate(tlist) if t >= args.valid_from_kev - 1e-9]
    for q, stem in ((0, "h_avg_hits_x_layer_thresholds"), (1, "h_avg_firing_cells_x_layer_thresholds")):
        threshold_overlay(plt, r, scale, ks, q, f"{name}: {QNAME[q]} per {unit}, thresholds",
                          f"{sub}; threshold on the " + ("energy of the hit" if q == 0 else "energy summed in the pixel"),
                          ("SimTrackerHits" if q == 0 else "distinct fired pixels") + f" per {unit} (whole layer)", d / stem, args.opaque,
                          ntot_thr=len(tlist))
    md = [f"# {label}", "", f"{r['events']:,} events from `{r['simdir']}`; per-{unit} scale factor {scale:.6g}."]
    if r["parts"]:
        md[2] = (f"Sum of {r['parts']} weighted productions, {r['events_raw']:,} events in total; the contribution of each one "
                 f"is in `combine.md`.")
    if signal:
        md += [f"One event is one physics event, not a bunch crossing: average per BX = per event × {args.events_per_bx:g}",
               f"(events per bunch crossing = luminosity × cross-section / bunch-crossing rate), i.e. one event every",
               f"{1.0 / args.events_per_bx:,.0f} crossings ({1.0 / args.events_per_bx / BX_RATE_MHZ:,.1f} µs at {BX_RATE_MHZ} MHz)."]
    md += ["Thresholds: hits by the energy of the hit, fired pixels by the energy summed in the pixel.", ""]
    for q in (0, 1):
        md += [f"## {QNAME[q].capitalize()} per {unit} against threshold", ""] + scan_table(r, scale, q) + [""]
    for k in (0, k1):
        md += [f"## Per cm², per sensor and per module, {thr_text(r['thr'][k])}", "",
               "10% / 90% sensor: a tenth of the sensors of the layer lie below / above (sensors never hit count as zero).",
               "Hottest sensor: statistical error sqrt(raw count); biased high when the raw count is small.", ""] + area_table(r, scale, k, unit) + [""]
    (d / "hits_per_layer.md").write_text("\n".join(md))
    u = unit.lower()
    csv = [f"threshold_kev,layer,hits_per_{u},hits_err,pixels_per_{u},pixels_err,hits_per_{u}_cm2,pixels_per_{u}_cm2,"
           f"hottest_sensor_hits_per_{u},hottest_sensor_pixels_per_{u},hottest_module_pixels_per_{u}"]
    for k, t in enumerate(r["thr"]):
        hs, _ = peaks(r, k, 0); ps, pmod = peaks(r, k, 1)
        v, e = r["total"][k] * scale, r["err"][k] * scale
        for l in range(NL):
            csv.append(f"{t:g},{l},{v[0][l]:.6g},{e[0][l]:.6g},{v[1][l]:.6g},{e[1][l]:.6g},{v[0][l] / AREA_CM2[l]:.6g},"
                       f"{v[1][l] / AREA_CM2[l]:.6g},{hs[l] * scale:.6g},{ps[l] * scale:.6g},{pmod[l] * scale:.6g}")
    (d / "hits_per_layer.csv").write_text("\n".join(csv) + "\n")
    (d / "meta.json").write_text(json.dumps({"label": label, "short": name, "weight": args.weight, "ntot": args.ntot, "scale": scale,
                                             "unit": unit, "events_per_bx": args.events_per_bx,
                                             "valid_from_kev": args.valid_from_kev, "combined": r["parts"]}, indent=1) + "\n")
    print("\n".join(md)); print(f"[plot] -> {d}/h_*_x_layer*.png|pdf")


def cmd_compare(args):
    outdir = Path(args.outdir); plt = setup()
    rows = []
    for tag in args.tags:
        rows.append((tag, json.loads((outdir / tag / "meta.json").read_text()), load(outdir, tag)))
    thr = sorted(set(t for _, _, r in rows for t in r["thr"]))          # union of the ladders; a sample that lacks
    def idx(r, t):                                                       # a threshold is left out of that plot
        return next((k for k, x in enumerate(r["thr"]) if abs(x - t) < 1e-9), None)
    nan5 = np.full(NL, np.nan)
    kinds = (("hits_per_layer", 0, False), ("fired_pixels_per_layer", 1, False),
             ("hits_per_BX_per_cm2", 0, True), ("fired_pixels_per_BX_per_cm2", 1, True))
    def curve_set(t, q, per_area):
        curves, ci = [], 0
        for _, m, r in rows:
            k = idx(r, t)
            peak = band = None
            if k is None:
                v, e = nan5.copy(), nan5.copy()
            else:
                v, e = r["total"][k, q] * m["scale"], r["err"][k, q] * m["scale"]
                if per_area:
                    v, e = v / AREA_CM2, e / AREA_CM2
                    raw, _ = peaks(r, k, q); perr, pn = peak_stat(r, k, q)
                    peak = (raw * m["scale"] / SENSOR_CM2, perr * m["scale"] / SENSOR_CM2, pn)
                    band = drawable_band(r, k, q, m["scale"] / np.array(SENSOR_CM2))
            if m.get("events_per_bx"):                   # physics signal: one event, and its average over the crossings
                f = m["events_per_bx"]
                curves.append(dict(label=f"{m['short']}, one event", v=v, e=e, color=SIGNAL, ls="-", group=1, peak=peak, band=band))
                curves.append(dict(label=avg_label(m), gutter=f"{m['short']}, BX average", v=v * f, e=e * f, color=SIGNAL,
                                   ls=(0, (4, 2)), group=1))
            else:
                curves.append(dict(label=m["short"], v=v, e=e, color=SERIES[ci % len(SERIES)], ls="-", group=0, peak=peak, band=band))
                ci += 1
        return curves
    is_std = [t <= STD_MAX_KEV + 1e-9 for t in thr]
    for stem, q, per_area in kinds:
        sets = [curve_set(t, q, per_area) for t in thr]
        def span(use):                                                  # same axis for every threshold of a range
            allv = np.concatenate([c["v"] for cs, u in zip(sets, use) if u for c in cs]
                                  + [c["peak"][0] for cs, u in zip(sets, use) if u for c in cs if c.get("peak") is not None])
            allv = allv[np.isfinite(allv) & (allv > 0)]
            return allv.min(), allv.max()
        ylim_std, ylim_all = span(is_std), span([True] * len(thr))      # thresholds beyond STD_MAX_KEV get the wider axis
        unit = " per BX per cm²" if per_area else " per BX"
        title = QNAME[q].capitalize() + unit
        ylabel = (QAXIS[q] if per_area or q == 0 else "distinct fired pixels") + unit + ("" if per_area else " (whole layer)")
        chosen = [k for k, t in enumerate(thr) if not args.plot_thresholds or any(abs(t - x) < 1e-9 for x in args.plot_thresholds)]
        for k in chosen:                                                # one threshold: plain file name, several: '_thr<n>_<threshold>'
            t = thr[k]
            name = stem if len(chosen) == 1 else f"{stem}_{thr_slug(k, t)}"
            compare_plot(plt, sets[k], title, f"{args.sample}, {thr_text(t)}" + (f"; hollow dot: hottest sensor with < {MIN_RAW_PEAK} raw counts" if per_area else ""),
                         ylabel, ylim_std if is_std[k] else ylim_all, outdir / "compare" / name, args.opaque, style_keys=per_area)
    if all(is_std):
        scan_plots(plt, rows, outdir / "compare", args.sample, args.opaque)
    else:                                                               # standard range as before, plus the whole ladder
        scan_plots(plt, [(tag, m, capped(r, STD_MAX_KEV)) for tag, m, r in rows], outdir / "compare", args.sample, args.opaque)
        scan_plots(plt, rows, outdir / "compare", args.sample, args.opaque, prefix="scan_wide")
    tlist = [t for t in thr if not args.plot_thresholds or any(abs(t - x) < 1e-9 for x in args.plot_thresholds)]
    for q in (1, 0):
        for per_area in (False, True):
            if len(tlist) > 1:                                          # an overlay needs more than one threshold
                threshold_panels(plt, rows, idx, tlist, q, per_area, outdir / "compare", args.sample, args.opaque, cols=args.panel_cols)
    md = ["# Hits per bunch crossing in the vertex-barrel layers: beam backgrounds and signal, own ddsim", "",
          "LCC V106.2 @ Z, own ddsim on MAPS_o1_v01 with the mdi_v2 beam pipe; SimTrackerHits.", "",
          "Layers 0-2 are the inner vertex barrel (25 µm pixels), layers 3-4 the MAPS layers (20 µm pixels).",
          "A hit is one SimTrackerHit of `VertexBarrelCollection`; a fired pixel is a distinct cellID within one",
          "event (bib-studies `drawhits` definitions, `h_avg_hits_x_layer` and `h_avg_firing_cells_x_layer`).",
          "Thresholds: a hit counts if its eDep is above the threshold, a pixel fires if the energy summed over its",
          "hits in the event is above it (3.6 eV per electron). SR numbers are for one bunch passage of ONE beam",
          "(all generator files, weight W per file); errors are statistical (spread of the per-event counts).",
          "Beam-loss samples (beam-gas bremsstrahlung and Coulomb, Touschek) are the sum of BOTH beams and of the regions",
          "along the beam line, each weighted with its lost particles per BX (`<tag>/combine.md`); the beam-gas rates",
          "assume a pessimistic vacuum. IPC is per crossing of the two beams.",
          "A physics signal sample is drawn twice: solid = one event (what a crossing containing that event adds),",
          "dashed = the average over all crossings (per event × events per BX; the legend states how many crossings",
          "pass per event).", ""]
    def head(m):
        if m.get("events_per_bx"):
            return (f"**{m['short']}** (per event; × {m['events_per_bx']:g} events per BX for the average per bunch crossing"
                    f" = one event every {1.0 / m['events_per_bx']:,.0f} crossings, {1.0 / m['events_per_bx'] / BX_RATE_MHZ:,.1f} µs)")
        return f"**{m['short']}**"
    for q in (1, 0):
        md += [f"## {QNAME[q].capitalize()} per BX against threshold", ""]
        for _, m, r in rows:
            md += [head(m), ""] + scan_table(r, m["scale"], q) + [""]
    for t in (0.0, args.thr_kev):
        md += [f"## Per cm², per sensor and per module, {thr_text(t)}", "",
               "Sensitive silicon only. A module is one sensor in L0-2 and four sensors in L3-4. 10% / 90% sensor: a tenth of the",
               "sensors of the layer lie below / above (never-hit sensors count as zero). The plots shade this range wherever",
               "the 10% sensor is above zero; the hottest sensor is always drawn, hollow (comparison) or with its raw count",
               f"printed (single sample) when it holds fewer than {MIN_RAW_PEAK} raw counts, because such a point is counting noise.",
               "The hottest sensor carries a",
               "sqrt(raw count) error and is biased high when its raw count is small (see the raw number in brackets).",
               "Rate in MHz/cm² = value per BX per cm² × 37.04 (bunch-crossing rate in MHz, LCC V106 at the Z).", ""]
        for _, m, r in rows:
            k = idx(r, t)
            if k is None:
                md += [head(m), "", f"(not scanned at {t:g} keV)", ""]
                continue
            md += [head(m), ""] + area_table(r, m["scale"], k, m.get("unit", "BX")) + [""]
    md += ["## Samples", ""]
    for tag, meta, r in rows:
        norm = (f"1 event = 1 physics event, {meta['events_per_bx']:g} events per BX = one every {1.0 / meta['events_per_bx']:,.0f} crossings" if meta.get("events_per_bx")
                else f"W = {meta['weight']:g}, NTOT = {meta['ntot']}" if meta["weight"]
                else f"sum of {r['parts']} weighted productions (`{tag}/combine.md`)" if r["parts"] else "1 event = 1 BX")
        md.append(f"- `{tag}/`: {meta['label']}; {r['events_raw']:,} events, {norm}, scale {meta['scale']:.6g} per {meta.get('unit', 'BX')}; `{r['simdir']}`")
    md += ["", "## Files", "",
           "- `compare/<quantity>` (.png, .pdf): all samples on one log axis, no threshold; quantities `hits_per_layer`,",
           "  `fired_pixels_per_layer`, `hits_per_BX_per_cm2`, `fired_pixels_per_BX_per_cm2`. Realistic thresholds (up to 1000",
           "  electrons) change these by less than 3 %, except SR, which loses one third at the first step (50 electrons): see",
           "  the scan plots. `compare --plot-thresholds 0 0.36 1 1.8` makes one file per threshold (`<quantity>_thr<n>_<threshold>`)",
           "  and the overlays `compare/thresholds_*`",
           "- `compare/scan_{fired_pixels,hits}_per_layer_{absolute,fraction}` and `scan_*_per_BX_per_cm2_absolute`: counts against",
           "  threshold up to 1000 electrons (3.6 keV), one panel per layer; `fraction` = relative to the sample's own no-threshold value",
           "- `compare/scan_wide_*`: the same for the whole ladder (up to 100 keV), threshold in keV on a log axis; a dotted line to a",
           "  triangle on the axis marks the threshold from which a sample has no count left. The typical deposit is 10-35 keV, so",
           "  thresholds above about 10 keV cut the signal as much as the backgrounds: they show the spectra, not operating points",
           "- `<tag>/h_avg_hits_x_layer`, `<tag>/h_avg_firing_cells_x_layer`: one sample, per layer, linear axis",
           "- `<tag>/h_hits_per_BX_per_cm2_x_layer`, `<tag>/h_fired_pixels_per_BX_per_cm2_x_layer`: one sample, layer average, 10-90% range of",
           "  the sensors and hottest sensor",
           "- `<tag>/h_avg_*_x_layer_thresholds`: several thresholds overlaid in one figure; `<tag>/hits_per_layer.{md,csv}`: the numbers",
           "- `<tag>/map_fired_pixels_per_BX_per_cm2`: every sensor in z and φ, relative to the average of its layer",
           "  (`sensor_positions.npz` = mean hit position of each sensor; maps exist for the samples with enough hits per sensor)",
           "- made by `fcc_maps_wrapper_pixesl/analysis/hits_per_layer.py` (scan, plot, compare, sensors, map)", ""]
    (outdir / "README.md").write_text("\n".join(md))
    print(f"[compare] -> {outdir}/compare/, README.md")


# ---------------------------------------------------------------- combination
def cmd_combine(args):
    """Sum of weighted productions, e.g. the regions along the beam line and the two beams of a beam-loss source:
    per BX = sum over productions of total x weight / events, weight = lost particles per BX of that production."""
    outdir = Path(args.outdir)
    rows = []
    for item in args.parts:
        tag, _, w = item.rpartition("=")
        if not tag:
            sys.exit(f"--parts wants TAG=WEIGHT, got '{item}'")
        d = np.load(outdir / tag / "counts.npz", allow_pickle=False)
        n = int(d["events"].sum())
        if n == 0:
            sys.exit(f"{tag}: no events")
        t = d["total"]
        rows.append(dict(tag=tag, w=float(w), n=n, f=float(w) / n, t=t, var=np.clip(d["sum2"] - t * t / n, 0, None),
                         hit=d["events_hit"] if "events_hit" in d else None, d=d))
    thr = rows[0]["d"]["thresholds_kev"]; enc = str(rows[0]["d"]["encoding"]); nk = len(thr)
    for r in rows:
        if len(r["d"]["thresholds_kev"]) != nk or not np.allclose(r["d"]["thresholds_kev"], thr) or str(r["d"]["encoding"]) != enc:
            sys.exit(f"{r['tag']}: thresholds or cellID encoding differ from {rows[0]['tag']}")
    tot = np.zeros((nk, 2, NL)); var = np.zeros((nk, 2, NL)); pvar = np.zeros((nk, 2, NL)); other = 0
    sens: dict[int, list] = {}
    for r in rows:
        f = r["f"]
        tot += r["t"] * f; var += r["var"] * f * f; pvar += r["t"] * f * f; other += int(r["d"]["other_layers"])
        for key, c in zip(r["d"]["sensor_keys"].tolist(), r["d"]["sensor_counts"]):
            acc = sens.get(key)
            if acc is None:
                acc = sens[key] = [np.zeros((nk, 2)), np.zeros((nk, 2))]
            acc[0] += c * f; acc[1] += c * f * f
    keys = np.array(sorted(sens), dtype=np.uint64)
    out = outdir / args.tag; out.mkdir(parents=True, exist_ok=True)
    empty = np.zeros((0, nk, 2))
    np.savez_compressed(out / "counts.npz", files=np.array([r["tag"] for r in rows]), events=np.array([1]),
                        events_raw=sum(r["n"] for r in rows), total=tot, sum2=var + tot * tot, err=np.sqrt(var), total_var=pvar,
                        thresholds_kev=thr, sensor_keys=keys,
                        sensor_counts=np.stack([sens[int(k)][0] for k in keys]) if len(keys) else empty,
                        sensor_var=np.stack([sens[int(k)][1] for k in keys]) if len(keys) else empty,
                        other_layers=other, encoding=enc, simdir=f"combination of {len(rows)} productions", n_parts=len(rows),
                        part_weights=np.array([r["w"] for r in rows]), part_events=np.array([r["n"] for r in rows]))
    label = args.label or args.tag
    have_hit = all(r["hit"] is not None for r in rows)
    md = [f"# {label}: sum of {len(rows)} productions", "",
          "per BX = Σ over the productions of (count × weight / events); weight = lost particles per BX that the production",
          "stands for (rate of its region and beam / bunch-crossing rate). Errors: spread of the per-event counts, added in",
          "quadrature. A production without any hit contributes 0 ± 0; its 95% CL upper limit is 3.0 × weight / events",
          "bunch crossings with a hit, converted with the mean count per hit event of the productions that have hits",
          "(limits added linearly).", ""]
    if have_hit:
        frac = sum(r["hit"][NL] * r["f"] for r in rows)
        md += [f"Bunch crossings with at least one vertex-barrel hit from this source: {frac:.3g} (one in {1 / frac:,.0f})." if frac > 0
               else "No event with a vertex-barrel hit in any production.", ""]
    k1 = next((k for k, t in enumerate(thr) if abs(t - args.thr_kev) < 1e-9), None)
    for q, k in ((1, 0), (1, k1), (0, 0)):
        if k is None:
            continue
        md += [f"## {QNAME[q].capitalize()} per BX, {thr_text(float(thr[k]))}", "",
               "| production | weight [/BX] | events | events with a hit | L0 | L1 | L2 | L3 | L4 |", "|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            v, e = r["t"][k, q] * r["f"], np.sqrt(r["var"][k, q]) * r["f"]
            md.append(f"| `{r['tag']}` | {r['w']:.4g} | {r['n']:,} | {int(r['hit'][NL]) if r['hit'] is not None else '?'} | "
                      + " | ".join(pm(a, b) for a, b in zip(v, e)) + " |")
        md.append(f"| **sum** | {sum(r['w'] for r in rows):.4g} | {sum(r['n'] for r in rows):,} | "
                  f"{int(sum(r['hit'][NL] for r in rows)) if have_hit else '?'} | "
                  + " | ".join(f"**{pm(a, b)}**" for a, b in zip(tot[k, q], np.sqrt(var[k, q]))) + " |")
        if have_hit:
            lim = []
            for l in range(NL):
                nh = sum(r["hit"][l] for r in rows)
                missing = sum(3.0 * r["f"] for r in rows if r["hit"][l] == 0)
                lim.append("-" if missing == 0 else "n/a" if nh == 0 else f"< {missing * sum(r['t'][k, q, l] for r in rows) / nh:.2g}")
            md.append("| 95% CL limit of the productions without a hit in that layer | | | | " + " | ".join(lim) + " |")
        md.append("")
    (out / "combine.md").write_text("\n".join(md))
    print("\n".join(md)); print(f"[combine] -> {out}/counts.npz, combine.md   (next: plot --tag {args.tag})")


# ---------------------------------------------------------------- sensor map
def pos_file(path: str):
    """Per sensor of one file: number of hits, sums of x, y, z, smallest and largest z."""
    import uproot
    names = [CID] + [f"{COLL}/{COLL}.position.{c}" for c in "xyz"]
    try:
        with uproot.open(path) as f:
            a = f["events"].arrays(names, library="np")
    except Exception:                                    # noqa: BLE001
        return None
    cid, x, y, z = (np.concatenate(a[n]) for n in names)
    if len(cid) == 0:
        return None
    u, inv = np.unique(cid & LOW32, return_inverse=True)
    zmin = np.full(len(u), np.inf); zmax = np.full(len(u), -np.inf)
    np.minimum.at(zmin, inv, z); np.maximum.at(zmax, inv, z)
    return u, np.stack([np.bincount(inv), np.bincount(inv, weights=x), np.bincount(inv, weights=y),
                        np.bincount(inv, weights=z)], axis=1), zmin, zmax


def cmd_sensors(args):
    from multiprocessing import Pool
    files = sorted(str(p) for p in Path(args.simdir).glob("*.edm4hep.root"))
    if args.limit:
        files = files[: args.limit]
    acc: dict[int, list] = {}
    with Pool(args.workers) as pool:
        for res in pool.imap_unordered(pos_file, files, chunksize=4):
            if res is None:
                continue
            for key, row, lo, hi in zip(res[0].tolist(), res[1], res[2], res[3]):
                cur = acc.get(key)
                if cur is None:
                    acc[key] = [row.copy(), lo, hi]
                else:
                    cur[0] += row; cur[1] = min(cur[1], lo); cur[2] = max(cur[2], hi)
    keys = np.array(sorted(acc), dtype=np.uint64)
    sums = np.stack([acc[int(k)][0] for k in keys])
    out = Path(args.outdir); out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "sensor_positions.npz", keys=keys, n=sums[:, 0], x=sums[:, 1] / sums[:, 0], y=sums[:, 2] / sums[:, 0],
                        z=sums[:, 3] / sums[:, 0], zmin=np.array([acc[int(k)][1] for k in keys]),
                        zmax=np.array([acc[int(k)][2] for k in keys]), encoding=read_encoding(files[0]), simdir=str(args.simdir))
    lay = bits(keys, field(read_encoding(files[0]), "layer"))
    print(f"[sensors] {len(files)} files -> {len(keys)} sensors: " + ", ".join(f"L{l} {int((lay == l).sum())}/{SENSORS[l]}" for l in range(NL)))
    print(f"[sensors] -> {out / 'sensor_positions.npz'}")


def cmd_map(args):
    """z-phi map of every sensor: fired pixels per BX per cm2 relative to the average of its layer."""
    from matplotlib.collections import PatchCollection
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    from matplotlib.patches import Rectangle
    outdir = Path(args.outdir); r = load(outdir, args.tag)
    meta = json.loads((outdir / args.tag / "meta.json").read_text()); scale = meta["scale"]; unit = meta.get("unit", "BX")
    g = np.load(outdir / "sensor_positions.npz", allow_pickle=False)
    enc = str(g["encoding"]); glay = bits(g["keys"], field(enc, "layer"))
    d = np.load(outdir / args.tag / "counts.npz", allow_pickle=False)
    count = {int(k): c for k, c in zip(d["sensor_keys"], d["sensor_counts"])}
    # two hues with a neutral midpoint: below / above the layer average
    cmap = LinearSegmentedColormap.from_list("below_above", ["#0d366b", "#2a78d6", "#9ec5f4", "#f0efec", "#f4b3b0", "#e34948", "#8a1c1c"])
    plt = setup()
    for k, suffix in ((0, ""),):
        fig = plt.figure(figsize=(15.0, 5.6))
        widths = [1.0, 1.25, 1.6, 1.25, 1.9]
        left, gap, total = 0.055, 0.022, 0.84
        pw = (total - gap * (NL - 1)) / sum(widths)                 # panel width per unit of 'widths'
        x0 = left
        mean_all = r["total"][k, 1] * scale / AREA_CM2
        for l in range(NL):
            ax = fig.add_axes([x0, 0.13, pw * widths[l], 0.66]); x0 += pw * widths[l] + gap
            m = glay == l
            z, phi = g["z"][m], np.degrees(np.arctan2(g["y"][m], g["x"][m]))
            rad = float(np.median(np.hypot(g["x"][m], g["y"][m])))
            ext = (g["zmax"][m] - g["zmin"][m])[g["n"][m] >= 20]
            dz = float(np.percentile(ext, 90)) if len(ext) else 20.0
            sides = (6.4, 32.0) if l < 3 else (18.6, 19.8)
            dz = min(sides, key=lambda s_: abs(s_ - dz))                    # the sensor side that lies along z
            dphi = math.degrees((sides[0] if dz == sides[1] else sides[1]) / rad)
            raw = np.array([count[int(key)][k, 1] if int(key) in count else 0.0 for key in g["keys"][m]])
            ratio = np.clip(raw * scale / SENSOR_CM2[l] / mean_all[l], 0.25, 4.0)
            pc = PatchCollection([Rectangle((zi - dz / 2, pi - dphi / 2), dz, dphi) for zi, pi in zip(z, phi)],
                                 cmap=cmap, norm=LogNorm(0.25, 4.0), lw=0)
            pc.set_array(ratio); ax.add_collection(pc)
            half = float(np.abs(z).max()) + dz
            ax.set_xlim(-half, half); ax.set_ylim(-180, 180); ax.set_yticks(range(-180, 181, 90))
            ax.tick_params(direction="in", top=True, right=True, labelsize=11, labelleft=(l == 0))
            ax.set_title(f"L{l}: average {full(mean_all[l])}", fontsize=12.5, loc="left", pad=6)
            ax.set_xlabel("z [mm]", fontsize=12.5)
            if l == 0:
                ax.set_ylabel("φ [deg]", fontsize=12.5)
        cax = fig.add_axes([left + total + 0.018, 0.13, 0.012, 0.66])
        cb = fig.colorbar(pc, cax=cax, ticks=[0.25, 0.5, 1, 2, 4])
        cb.ax.set_yticklabels(["≤ 0.25", "0.5", "1", "2", "≥ 4"], fontsize=11)
        cb.ax.minorticks_off()
        cb.set_label("relative to the layer average", fontsize=12.5)
        fig.text(left, 0.925, f"{meta['short']}: fired pixels per {unit} per cm² in each sensor", fontsize=15.5, fontweight="bold")
        fig.text(left, 0.868, f"{args.subtitle or meta['label']}, {thr_text(r['thr'][k])}; panel titles: layer average per {unit} per cm²",
                 fontsize=10.5, fontweight="bold", color="#6f6e6a")
        save(fig, outdir / args.tag / f"map_fired_pixels_per_{unit}_per_cm2{suffix}", args.opaque); plt.close(fig)
    print(f"[map] -> {outdir / args.tag}/map_fired_pixels_per_{unit}_per_cm2*.png|pdf")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--outdir", default="outputs/BIB/hits_per_layer", help="result directory (one subfolder per tag)")
    common.add_argument("--opaque", action="store_true", help="white figure background instead of transparent")
    common.add_argument("--thr-kev", type=float, default=1.0, help="threshold of the '_thr' plots and of the second area table")
    s = sub.add_parser("scan", parents=[common], help="count hits and fired pixels per layer and per sensor in the sim files")
    s.add_argument("simdir", help="directory with *.edm4hep.root (or one file)")
    s.add_argument("--tag", required=True)
    s.add_argument("--thresholds-kev", type=float, nargs="+", default=list(THRESHOLDS_KEV), help="energy thresholds to count for (0 is always included)")
    s.add_argument("--workers", type=int, default=6)
    s.add_argument("--limit", type=int, default=0, help="only the first N files (test)")
    s.set_defaults(func=cmd_scan)
    p = sub.add_parser("plot", parents=[common], help="per-layer plots and tables of one production")
    p.add_argument("--tag", required=True)
    p.add_argument("--label", default="", help="full sample description (tables, README)")
    p.add_argument("--short", default="", help="sample name: start of the plot title, legend entry in the comparison plot")
    p.add_argument("--subtitle", default="", help="short grey line under the plot title (default: --label)")
    p.add_argument("--weight", type=float, default=0.0, help="SR: weight per generator file (omit for IPC)")
    p.add_argument("--ntot", type=int, default=0, help="SR: number of generator files the weight refers to")
    p.add_argument("--plot-thresholds", type=float, nargs="*", default=list(PLOT_THRESHOLDS_KEV),
                   help="thresholds [keV] overlaid in the '_thresholds' plots (empty list = all scanned thresholds)")
    p.add_argument("--valid-from-kev", type=float, default=0.0,
                   help="sample simulated with a per-step energy cut: its counts are meaningful only from this threshold on")
    p.add_argument("--events-per-bx", type=float, default=0.0,
                   help="physics signal: events per bunch crossing (luminosity x cross-section / BX rate); plots are then per event")
    p.set_defaults(func=cmd_plot)
    c = sub.add_parser("compare", parents=[common], help="several productions on one log axis, every threshold, + README.md")
    c.add_argument("--tags", nargs="+", required=True)
    c.add_argument("--sample", default="LCC V106.2 @ Z, SR for one beam", help="grey line under the title of the comparison plots")
    c.add_argument("--plot-thresholds", type=float, nargs="*", default=list(COMPARE_THRESHOLDS_KEV),
                   help="thresholds [keV] of the per-layer comparison plots (default: no threshold only; several: one file each "
                        "and the 'thresholds_*' overlays; empty list = all scanned thresholds)")
    c.set_defaults(func=cmd_compare)
    c.add_argument("--panel-cols", type=int, default=0,
                   help="'thresholds_*' overlays as a compact grid of this many columns (for slides; one wide row when >= the number of samples); 0 = one row with the numbers")
    b = sub.add_parser("combine", parents=[common], help="sum of weighted productions (beam losses: regions along the beam line, both beams)")
    b.add_argument("--tag", required=True, help="tag of the combination (then 'plot --tag' without --weight)")
    b.add_argument("--parts", nargs="+", required=True, metavar="TAG=WEIGHT",
                   help="scanned production and its weight = lost particles per BX it stands for (R_region / f_BX)")
    b.add_argument("--label", default="", help="title of combine.md")
    b.set_defaults(func=cmd_combine)
    g = sub.add_parser("sensors", parents=[common], help="mean hit position of every sensor (once, from a sample that hits them all)")
    g.add_argument("simdir", help="directory with *.edm4hep.root")
    g.add_argument("--workers", type=int, default=6)
    g.add_argument("--limit", type=int, default=0)
    g.set_defaults(func=cmd_sensors)
    m = sub.add_parser("map", parents=[common], help="z-phi map of the sensors of one production (needs 'plot' and 'sensors')")
    m.add_argument("--tag", required=True)
    m.add_argument("--subtitle", default="", help="short grey line under the title (default: the sample label)")
    m.set_defaults(func=cmd_map)
    args = ap.parse_args()
    if args.cmd == "plot" and bool(args.weight) != bool(args.ntot):
        ap.error("--weight and --ntot go together")
    args.func(args)


if __name__ == "__main__":
    main()
