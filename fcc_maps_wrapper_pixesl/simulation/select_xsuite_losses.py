#!/usr/bin/env python
"""
select_xsuite_losses.py - copy the part of an Xsuite beam-loss sample (TTree
"xsuite", one entry per lost particle with its rate) that lies in a range of
s, the position along the e+ design orbit relative to the IP [m].

Why: 87-99.6 % of the loss rate of the LCC V106.2 samples (beam-gas, Touschek)
is in the last 0.5 m of the beam-pipe model (s = 5.5-6 m, downstream of the IP,
particles moving away from it). xsuite_to_edm4hep.py draws the events in
proportion to the rate, so a production of the whole sample spends nearly all
its events there, and the losses close to the IP or upstream of it, which are
the ones that reach the vertex detector, stay almost unsampled. Simulating the
regions separately, each with its own rate R_region, fixes that:

    per BX = sum over regions of  counts_region x (R_region / f_BX) / events_region

The output is a normal sample for xsuite_to_edm4hep.py (same tree, same
branches, entries and rates untouched); the tree title records the selection.

  python3 select_xsuite_losses.py -i touschek.root -o touschek_near.root --smax 3
"""
import argparse

import ROOT

ROOT.gROOT.SetBatch(True)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("-i", "--input", required=True, help="Xsuite sample (.root)")
ap.add_argument("-o", "--output", required=True, help="selected sample (.root)")
ap.add_argument("--tree", default="xsuite")
ap.add_argument("--smin", type=float, default=None, help="keep s >= smin [m]")
ap.add_argument("--smax", type=float, default=None, help="keep s < smax [m]")
ap.add_argument("--primaries", action="store_true", help="keep only is_primary == 1")
args = ap.parse_args()

cuts = []
if args.smin is not None:
    cuts.append(f"s >= {args.smin!r}")
if args.smax is not None:
    cuts.append(f"s < {args.smax!r}")
if args.primaries:
    cuts.append("is_primary == 1")
cut = " && ".join(cuts) if cuts else "1"

fin = ROOT.TFile.Open(args.input)
if not fin or fin.IsZombie():
    raise IOError(f"could not open {args.input}")
tin = fin.Get(args.tree)
if not tin:
    raise KeyError(f"{args.input}: no '{args.tree}' tree")


def total_rate(tree):
    total = 0.0
    for entry in tree:
        total += entry.rate
    return total


rate_in = total_rate(tin)
fout = ROOT.TFile.Open(args.output, "RECREATE")
tout = tin.CopyTree(cut)
tout.SetTitle(f"{tin.GetTitle()} | selection: {cut}")
rate_out = total_rate(tout)
n_in, n_out = tin.GetEntries(), tout.GetEntries()
tout.Write("", ROOT.TObject.kOverwrite)
fout.Close()
fin.Close()

if n_out == 0:
    raise SystemExit(f"ERROR: no entry passes '{cut}'")
print(f"Selection: {cut}")
print(f"  {n_out} of {n_in} entries, {rate_out*1e-6:.6g} of {rate_in*1e-6:.6g} MHz "
      f"({100*rate_out/rate_in:.4g}% of the rate)")
print(f"Written {args.output}")
