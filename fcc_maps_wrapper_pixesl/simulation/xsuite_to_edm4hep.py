#!/usr/bin/env python

# Copied unchanged (apart from this note) from HEP-FCC/bib-studies, fork
# github.com/gbrogginess/bib-studies, branch xsuite-beam-losses, commit d2bea2c
# (2026-11-05), simulation/xsuite_to_edm4hep.py. Not yet in upstream main on
# 2026-12-01; replace by the upstream file once it is merged.

"""
  Convert the beam losses near the IP from Xsuite multi-turn tracking
  (beam-gas, Touschek, ...) into edm4hep files for ddsim.

  Input: a ROOT file with a TTree "xsuite", one entry per particle lost on
  the beam pipe, e.g. the samples in
  /eos/project/f/fcc-ee-mdi/BIB/LCC/V106.2/{beamgas,touschek}/Z/
  Branches: s, x, y [m] and px, py (= Px/P0, Py/P0) at the loss, in the
  Xsuite frame of the e+ design orbit (s relative to the IP), the total
  energy [GeV], the rate [1/s] the entry stands for and the pdg_id.

  Same idea as the BeamBkgGenerator of basf2 for the SAD samples of
  SuperKEKB: every event holds ONE lost particle, picked at random with a
  probability proportional to its rate. With R the total rate of the sample
  and f_BX the bunch crossing rate, one event stands for f_BX / R bunch
  crossings (stored as "bxPerEvent" in the metadata): in the overlay, use
  R / f_BX background events per BX, Poisson-distributed. Events without
  particles are never written, the edm4hep reader of ddsim stops the run
  on them.

  The particles are written in the global frame of k4geo: the e+ moves
  towards -z on the line x = -z tan(phi), the outgoing beam pipes are at
  x > 0 (see the FFQuads of the k4geo MDI). The sample is already in this
  frame, so ddsim must run with --crossingAngleBoost 0 (stored in the
  metadata, read by submit_bkg.py). The vertex time is s / c: the loss
  happens when the bunch passes there, relative to its crossing at the IP.
"""

import argparse
import os

import numpy as np
import ROOT

import podio
import edm4hep
from podio import root_io

ROOT.gROOT.SetBatch(True)

C_LIGHT = 299.792458            # mm/ns
ELECTRON_MASS = 0.51099895e-3   # GeV

# Argument parser
parser = argparse.ArgumentParser('Convert Xsuite beam losses into edm4hep files for ddsim.')
parser.add_argument('-i', '--input', required=True,
                    help='ROOT file with the Xsuite beam losses.')
parser.add_argument('-o', '--output', required=True,
                    help='Output folder.')
parser.add_argument('-t', '--tag', default=None,
                    help='Prefix of the output files. Default: name of the input file.')
parser.add_argument('--tree', default='xsuite',
                    help='Name of the TTree. Default: xsuite')
parser.add_argument('-n', '--n_files', default=1, type=int,
                    help='Number of output files.')
parser.add_argument('-e', '--events_per_file', default=1000, type=int,
                    help='Events (= lost particles) per output file.')
parser.add_argument('--seed', default=42, type=int,
                    help='Random seed. File i uses the stream (seed, i).')
parser.add_argument('--bxRate', default=39.688e6, type=float,
                    help='Bunch crossing rate at the IP [Hz]. Default: FCC-ee Z, '
                         '12000 bunches x 3307.3 Hz revolution frequency.')
parser.add_argument('--p0', default=45.6, type=float,
                    help='Reference momentum of the tracking [GeV/c], to convert '
                         'px, py = Px/P0, Py/P0. Default: 45.6 (Z).')
parser.add_argument('--halfCrossingAngle', default=0.015, type=float,
                    help='Half crossing angle [rad]: angle between the e+ design '
                         'orbit and the detector axis. Default: 0.015')
parser.add_argument('--mcCollection', default='MCParticles',
                    help='Name of the MCParticle collection. Default: MCParticles')
parser.add_argument('--beam', default='e+', choices=['e+', 'e-'],
                    help='Beam of the output. The samples are tracked in the e+ ring; e- '
                         'gives the e- ring by mirror symmetry (z -> -z, e+ <-> e-), '
                         'with the same rates. Default: e+')
parser.add_argument('--zMax', default=None, type=float,
                    help='Keep only the losses with |z| <= zMax [mm] in the detector frame, '
                         'e.g. to stay within the part of the beamline described by the '
                         'geometry, or within the world volume (6100 mm for CLD_o2_v08, '
                         '25 m for ALLEGRO_o1_v03 and IDEA_o1_v03). Default: no cut.')


def read_losses(path, tree_name):
    """The branches of the Xsuite tree, as numpy arrays."""
    f = ROOT.TFile.Open(path)
    if not f or f.IsZombie():
        raise IOError(f"Could not open {path}")
    tree = f.Get(tree_name)
    if not tree:
        raise KeyError(f"{path}: no '{tree_name}' tree")
    title = tree.GetTitle()
    f.Close()

    columns = ['s', 'x', 'px', 'y', 'py', 'energy', 'rate', 'pdg_id']
    data = ROOT.RDataFrame(tree_name, path).AsNumpy(columns)
    losses = {kk: np.asarray(vv) for kk, vv in data.items()}
    if np.any(losses['rate'] < 0) or not np.all(np.isfinite(losses['rate'])):
        raise ValueError(f"{path}: negative or non finite rates")
    return losses, title


def to_detector_frame(losses, p0, phi, beam='e+'):
    """
    Position [mm] and momentum [GeV] in the global frame of k4geo.

    Within +-10 m of the IP the Xsuite frame of the e+ design orbit is
    Cartesian (no bends). It is rotated by phi around the vertical axis to
    the frame of the detector axis with the e+ along +z, then by pi around x
    (a proper rotation, the helices keep their sense) so that the e+ moves
    towards -z as in k4geo.

    For beam 'e-', the mirror z -> -z maps the e+ ring onto the e- ring
    (the e- moves towards +z on x = z tan(phi)); the charges are swapped by
    the caller.
    """
    c, s = np.cos(phi), np.sin(phi)
    mass = np.full(len(losses['energy']), ELECTRON_MASS)
    p = np.sqrt(losses['energy']**2 - mass**2)
    px = losses['px']*p0
    py = losses['py']*p0
    ps = np.sqrt(p**2 - px**2 - py**2)
    x, y, ss = losses['x']*1e3, losses['y']*1e3, losses['s']*1e3   # mm

    vertex = np.stack([x*c + ss*s, -y, x*s - ss*c], axis=1)
    momentum = np.stack([px*c + ps*s, -py, px*s - ps*c], axis=1)
    if beam == 'e-':
        vertex[:, 2] *= -1
        momentum[:, 2] *= -1
    time = ss/C_LIGHT
    return vertex, momentum, time, mass


def write_file(path, entries, losses, vertex, momentum, time, mass, mc_collection, metadata):
    writer = root_io.Writer(path)
    for ii in entries:
        coll = edm4hep.MCParticleCollection()
        part = coll.create()
        pdg = int(losses['pdg_id'][ii])
        part.setPDG(pdg)
        part.setGeneratorStatus(1)
        part.setCharge(-1.0 if pdg == 11 else 1.0)
        part.setMass(float(mass[ii]))
        part.setTime(float(time[ii]))
        part.setVertex(edm4hep.Vector3d(*vertex[ii]))
        part.setMomentum(edm4hep.Vector3d(*momentum[ii]))
        frame = podio.Frame()
        frame.put(coll, mc_collection)
        writer.write_frame(frame, "events")

    meta = podio.Frame()
    for key, value in metadata.items():
        # podio wants python int/float/str, not numpy scalars
        meta.put_parameter(key, value.item() if isinstance(value, np.generic) else value)
    writer.write_frame(meta, "metadata")
    writer._writer.finish()


def run(args):

    losses, title = read_losses(args.input, args.tree)
    unknown = set(np.unique(losses['pdg_id'])) - {11, -11}
    if unknown:
        raise ValueError(f"Only e+ and e- are supported, found pdg {sorted(unknown)}")

    n_input = len(losses['rate'])
    input_rate = losses['rate'].sum()
    print(f"Input: {args.input} ({title})")
    print(f"  {n_input} lost particles, total rate {input_rate*1e-6:.4g} MHz")

    vertex, momentum, time, mass = to_detector_frame(losses, args.p0, args.halfCrossingAngle,
                                                     args.beam)
    if args.beam == 'e-':
        losses['pdg_id'] = -losses['pdg_id']

    # Losses outside the volume that is simulated
    if args.zMax is not None:
        keep = np.abs(vertex[:, 2]) <= args.zMax
        losses = {kk: vv[keep] for kk, vv in losses.items()}
        vertex, momentum, time, mass = vertex[keep], momentum[keep], time[keep], mass[keep]
        print(f"  |z| <= {args.zMax:g} mm: {keep.sum()} lost particles kept, "
              f"{100*(1 - losses['rate'].sum()/input_rate):.3g}% of the rate removed")
    if len(losses['rate']) == 0:
        raise ValueError("No lost particle left")

    rate = losses['rate']
    total_rate = rate.sum()
    bx_per_event = args.bxRate/total_rate
    n_events = args.events_per_file
    print(f"  {total_rate/args.bxRate:.4g} lost particles per BX, one event = {bx_per_event:.4g} BX")
    print(f"  one file of {n_events} events = {n_events*bx_per_event:.4g} BX "
          f"= {n_events/total_rate*1e6:.4g} us")
    print(f"  z range of the losses: [{vertex[:, 2].min():.0f}, {vertex[:, 2].max():.0f}] mm")

    tag = args.tag or os.path.splitext(os.path.basename(args.input))[0]
    os.makedirs(args.output, exist_ok=True)

    metadata = {
        "nEvents":                 n_events,
        # one primary per event; also the key edm4hep_helper looks for
        "nPrimariesTotal":         n_events,
        "bxPerEvent":              bx_per_event,
        "nBunchCrossings":         n_events*bx_per_event,
        "equivalentTime_ns":       n_events/total_rate*1e9,
        "totalRate_Hz":            total_rate,
        "bunchCrossingRate_Hz":    args.bxRate,
        "crossingAngleBoost":      0.0,
        "beam":                    args.beam,
        "halfCrossingAngle_rad":   args.halfCrossingAngle,
        "p0_GeV":                  args.p0,
        "nEntriesInput":           n_input,
        "nEntriesSelected":        len(rate),
        "inputRate_Hz":            input_rate,
        "zMax_mm":                 -1.0 if args.zMax is None else args.zMax,
        "inputFile":               os.path.abspath(args.input),
        "inputTitle":              title,
        "mcParticleCollection":    args.mcCollection,
        "units":                   "momentum GeV, vertex mm, time ns, mass GeV",
        "frame":                   "k4geo global frame: e+ towards -z on x = -z tan(phi), "
                                   "e- towards +z on x = z tan(phi), outgoing pipes at "
                                   "x > 0; no crossing angle boost",
        "weightFormula":           "one lost particle per event, picked with probability "
                                   "rate/totalRate; one event = bxPerEvent BX, i.e. "
                                   "totalRate/bunchCrossingRate events per BX (Poisson)",
    }

    probability = rate/total_rate
    usage = np.zeros(len(rate), dtype=np.int64)
    for i_file in range(args.n_files):
        rng = np.random.default_rng([args.seed, i_file])
        entries = rng.choice(len(rate), size=n_events, p=probability)
        np.add.at(usage, entries, 1)

        path = os.path.join(args.output, f"{tag}_{i_file:04d}.root")
        write_file(path, entries, losses, vertex, momentum, time, mass, args.mcCollection,
                   dict(metadata, seed=args.seed, fileIndex=i_file))
        print(f"Written {path}")

    n_total = args.n_files*n_events
    print(f"{args.n_files} files, {n_total} events = {n_total*bx_per_event:.4g} BX "
          f"= {n_total/total_rate*1e6:.4g} us")
    print(f"Entry usage: on average {usage.mean():.3g} times, max {usage.max()} times "
          f"(entry {usage.argmax()}, {100*probability.max():.2g}% of the rate)")


if __name__ == "__main__":
    args = parser.parse_args()
    run(args)
