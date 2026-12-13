# Beam-Induced Background (BIB) for the MAPS/PixESL study

> Hands-on, step-by-step commands (checked 2026-11-04) are in
> [BIB_IPC_WALKTHROUGH.md](BIB_IPC_WALKTHROUGH.md) for IPC and, for synchrotron radiation (checked 2026-11-05),
> in [BIB_SR_WALKTHROUGH.md](BIB_SR_WALKTHROUGH.md); this file keeps the history, audited numbers and quoting rules.
> **Paths note (2026-11-06):** `outputs/BIB/` now holds own-ddsim (track B) results only. Every
> `outputs/BIB/...` path below that refers to central-sample products (`pixesl_ipc_LCC_V106p2_central*`,
> `plots_LCC`, `bibstudies_LCC*`, `plots_LCC_truth`, `displays3d`) now lives under
> `MAPS_storage/BIB_derived/archive/outputs_BIB_2026-11-06/trackA/` (same relative names, sha256 manifest).
> All local GHC V24.4 results and the GHC production tree were deleted on 2026-11-06 (share folder `BIB_IPC/` remains).

Explainer + run book for the BIB work package of WP1 (FCC-ee pixel hit streams
for the PixESL readout simulation). Companion to
[MAPS_PIXESL.md](MAPS_PIXESL.md), which documents the physics (Z→qq) chain.

## 1. What BIB is and why it drives the MAPS design

At FCC-ee the collider itself creates particles unrelated to the e+e- → Z
physics — **beam-induced background**. For a MAPS vertex detector this is *the*
design driver: BIB arrives **every bunch crossing** (every ~20–30 ns at the Z
pole), while physics events are comparatively rare. Detector occupancy, pixel
readout bandwidth, and the PixESL readout architecture are stressed by BIB,
not by physics.

The five BIB sources (as documented in the per-source READMEs shipped with the
datasets, see §3):

| Source | Mechanism | Format | Crossing-angle boost? | Key caveat |
|---|---|---|---|---|
| **IPC** (incoherent pair creation) | Bunch EM fields at collision radiate photons that convert to e+e- pairs — O(1000)/BX, low energy, spiral in the solenoid into the innermost layers. Generator: **GuineaPig++** | `.pairs`, 1 file = 1 BX | **Yes** (0.015 rad) | GuineaPig has no solenoid field: pre-2026 files need vertices reset to (0,0,0) (`bib-studies/simulation/set_vertex_000.py`) |
| **RB** (radiative Bhabha) | e+e- scatter radiating a hard photon (generator BBBREM); off-energy particles lost downstream | text `.out` (x y z px/p py/p p) | already lab/beam frame | Not ddsim-readable directly — needs conversion. Normalize with the BBBREM cross-section in `bbbrem.log` |
| **SR** (synchrotron radiation) | Photons radiated in the final bends, entering from z = −2.4 m | `.hepevt` | **Yes** (0.015 rad; the ReadMe asks for +15 mrad, the central files have it) | One file = one event = a sub-sample of the beam (LCC V106.2: 200k macro-particles, ~2.5k core / ~57k halo photons), NOT one BX: scale with the per-file weight, see §10 |
| **Beam-gas** | Coulomb scattering off residual gas; losses on the SR collimators ~5.3 m from the IP shower into the detector (Xsuite tracking) | `.hepevt` | **No** (explicitly) | Scale with quoted ⟨rate⟩ at MDI = 17.9 GHz |
| **Injection** | Top-up injection losses (imperfect injection + scraped halo) on collimators 400–700 m away | `.hepevt` | no | Several variants (injbeam 12% loss, 1% halo, "8 m dump" corrections) |

For the MAPS/VTXOB layers, **IPC dominates**; SR and beam-gas are the usual
second-order checks.

## 2. GHC vs LCC — two competing accelerator designs

The dataset tree is organized **lattice design → lattice version → BIB
source**. GHC and LCC are two independent designs of the FCC-ee optics
(chromaticity-correction schemes) still in competition:

- **GHC** — Global Hybrid Correction (K. Oide)
- **LCC** — Local Chromatic Correction (P. Raimondi)

They produce different beam distributions at the IP and different loss maps,
hence different BIB. The MDI group's **blessed reference versions** (from the
top-level EOS README, 2026):

| BIB source | Reference dataset |
|---|---|
| SR | `GHC/V23` |
| IPC, beam-gas, RB | `GHC/V24.4` |
| Injection | `GHC/V25.1` |
| (LCC) | no blessed reference yet |

**Our plan: baseline on GHC, keep LCC as comparison.**
1. Validate on the reference `GHC/V24.4/IPC/Z` — these are the samples the
   official ALLEGRO/IDEA occupancy plots use, so our numbers are directly
   comparable (cross-check before trusting PixESL CSVs).
2. High-stats production / systematics on `LCC/V106.2/IPC/Z` when useful: it is
   the newest and largest set (20,501 BXs vs ~4,000; vertices already fixed at
   generation, no `set_vertex_000` step).
3. A GHC-vs-LCC occupancy comparison in the MAPS layers is itself a useful
   deliverable — the lattice choice is an open machine question and PixESL
   readout numbers for both feed into it.

## 3. The local data mirror

The full MDI BIB tree is mirrored on SDCC gpfs (copied 2026-07-04, 157,063
files / 253 GB, byte-size verified):

```
/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/          # = /eos/project/f/fcc-ee-mdi/BIB/
├── GHC/{V23, V24.4, V25.1, V25.2, V25.3-4}
│     e.g. V24.4/IPC/Z/dataN/pairs.pairs          # ~4,000 BXs, ~1,350 pairs/BX
│          V24.4/{RB, beamgas}/..., V23/SR/*.hepevt
└── LCC/{V105, V106.2}
      e.g. V106.2/IPC/Z/output_N.pairs            # 20,501 BXs (2026 files, vertices OK)
           V106.2/{SR/{core,halo}, beamgas, collimation}
```

Each source directory carries its own `README`/`ReadMe.md`/`README.log` with
generation details and normalization — read it before using a sample.

Mirror machinery (kept for re-syncs when MDI publishes new versions):
`/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_mirror/{mirror_bib_job.sh,mirror_bib.sub}`
— a condor job doing parallel BFS enumeration of the EOS tree (16 `xrdfs`
workers) + 12 parallel `xrdcp` streams, size-checked and resumable
(`condor_submit mirror_bib.sub` re-syncs, copying only new/changed files).
Gotchas that cost time, don't rediscover them:
- No `/eos` mount at SDCC: access is `xrdcp`/`xrdfs` against
  `root://eosproject-f.cern.ch` (or `eospublic` for `/eos/experiment/fcc/...`)
  with the `lia@CERN.CH` Kerberos ticket.
- A naive `xrdcp --recursive` (or `xrdfs ls -R`) stalls for hours: serial WAN
  round-trips over ~157k entries. Parallelize the walk.
- Condor does not forward Kerberos: the job exports
  `KRB5CCNAME=FILE:/usatlas/u/ali3/krb5cc_101884` (ticket file on the shared
  home, visible to workers; a fresh `kinit` on the login node is picked up
  live by a running job).
- Use `accounting_group = group_usfcc` + `accounting_group_user = ali3`; a raw
  `+AccountingGroup = "group_usfcc"` (no user suffix) never matches.
- `.pairs` format (GuineaPig): one particle/line — energy (sign = charge),
  velocities βx βy βz, position x y z in **nanometers**, process labels.

## 4. The bib-studies code

Official detector-agnostic tooling: https://github.com/HEP-FCC/bib-studies
(cloned at `FCCWorkplace/bib-studies/`). Three pieces:

- **`simulation/`** — `submit_pairs.py` makes one condor job per `.pairs`
  file (per BX), each running `ddsim` → one EDM4hep file per BX (written for
  lxplus; needs the same SDCC adaptations as our qq production).
  `set_vertex_000.py` fixes pre-2026 IPC vertices. The README documents the
  **BIB simulation recipe** (see §5).
- **`plotting/`** — `xml2json.py` digests a compact XML into a detector
  dictionary (`detectors_dicts/*.json`: layer radii, areas, channel counts);
  `drawhits.py` reads EDM4hep with podio, decodes cellIDs via
  `python/{ALLEGRO,IDEA,CLD,ILD_FCCee}.py` and fills per-layer occupancy
  (e.g. `drawhits.py -s VertexBarrel`); `hits2highLevelEstimations.py` turns
  that into hits/BX/cm² and data rates.
- **`python/`** — shared cellID-decoding / geometry-lookup layer.

We reuse the *recipe* and the occupancy plots as cross-check; the hit → CSV
step stays our `convert_simhits_to_pixesl.py`.

## 5. BIB simulation recipe (differs from physics sim!)

Low-energy secondaries matter for BIB, so (per `bib-studies/simulation/README.md`):

- k4geo built with `-DINSTALL_BEAMPIPE_STL_FILES=ON`; swap the **CAD beampipe**
  (real engineered MDI shape) into the compact XML and set the **world volume
  to vacuum** (workaround: the CAD pipe contains air).
- Steering: `SIM.physics.list = "FTFP_BERT_EMZ"`, `SIM.physics.rangecut =
  0.05*mm`, `SIM.filter.tracker = "edep0"`, `--part.keepAllParticles True`,
  UI commands `/cuts/setLowEdge 50 eV`, `/process/em/lowestElectronEnergy 1 eV`,
  `/process/em/auger true`, `/process/em/deexcitationIgnoreCut true`.
- `SIM.crossingAngleBoost = 0.015` for IPC/RB **and the LCC SR files** (not beam-gas!).
- No vertex smearing (BIB files carry their own vertices/timing).
- Our pinned 2026-04-08 stack's DD4hep 1.36 has `Geant4EventReaderGuineaPig`:
  ddsim reads `.pairs` directly (extension-triggered). `.hepevt` is likewise a
  native ddsim input.

## 6. Pipeline for MAPS/PixESL and status

```
BIB/GHC/V24.4/IPC/Z/dataN/pairs.pairs             (1 BX, local gpfs)
  → ddsim (BIB variant of MAPS_o1_v01 + maps_bib_steer.py)     [TO BUILD]
  → events_N.edm4hep.root (1 BX of SimTrackerHits)
  → convert_simhits_to_pixesl.py (VTXOB layers 3,4)            [reuse as-is]
  → PixESL CSV with BX = N  (+ drawhits.py occupancy cross-check)
```

vs the qq workflow: WHIZARD disappears (generator = pre-made pairs file) and
per-BX bookkeeping is trivial (1 file = 1 BX, no `--bx-offset`).

Status 2026-07-06: **IPC production COMPLETE — 3,996/3,996 BXs** (cluster
770575 + 32-BX sweep 770576). Deliverables in `outputs/BIB/`:
`pixesl_ipc_GHC_V24p4_Z.csv` (+`_extended`, row-aligned): 23,926 hits,
5.99 hits/BX on the MAPS layers (layer 3: 5,275, layer 4: 18,651 — the outer
layer dominates ~3.5:1); 2,909/3,996 BXs have ≥1 hit. CAD-beampipe stuck-track
aborts hit ~1% of BXs; 31/32 were transient (same seed passed on re-run), 1 BX
used the runner's automatic alternate-seed retry. Sweep mode for any future
gaps: `BXFILE=<missing_bx.txt> NBX=1 submit_bib_condor.sh --submit`.
Workflow: `simulation/{run_bib_chunk.sh,submit_bib_condor.sh,harvest_bib.sh}`,
mirror kept read-only (`chmod -R u-w`; restore `u+w` before re-syncing).
Workflow guarantees (from the 2026-07-05 multi-agent audit + fixes):
- CSV `BX` column = true bunch-crossing id (`--bx-offset`, was silently unused)
- one pixel frame for all BXs: fixed `--col-offset 465 --row-offset 495`
  (= half of 930×990 px/sensor), same local-address convention as the qq CSVs
- per-BX reproducible seed via `BIB_SEED` env (byte-identical re-run verified);
  `--random.seed` CLI segfaults, `--meta.runNumberOffset` does not seed
- atomic outputs (same-dir tmp+rename, strict csv finalized last = resume
  marker): per-step resume/resubmission is safe, duplicates can't corrupt
- submit: timestamped bx list per submission; refuses `--submit` while a
  previous cluster on the same OUTDIR is queued (`FORCE=1` overrides)
- ~27% of IPC BXs have zero MAPS hits → header-only CSVs (`--allow-empty`),
  counted as complete by the harvest coverage report
Remaining: SR / beam-gas / RB sources, and the GHC-vs-LCC comparison.

**BASELINE CHANGE 2026-07-09** (A. Ilg, via Ang): the baseline lattice is now
**LCC V106.2** — GHC results below are superseded/archival. LCC production:
cluster 770585, 20,501 BXs (`BIB/LCC/V106.2/IPC/Z`, flat `output_<id>.pairs`,
new GuineaPig with 2 T field at generation → **no vertex reset**; boost 0.015
still applies; ~15× fewer MAPS-layer hits/BX than GHC). Reference: A. Ilg,
*Vertex backgrounds*, FCC Week 2026 (boost applied, 2,129 BXs, key4hep
2026-04-08, BX rate 37.04 MHz, outer barrel ≈0.31 hits/BX per layer):
<https://indico.cern.ch/event/1552126/contributions/7128843/attachments/3290966/5884415/Vertex%20backgrounds_FCC%20Week%202026_Armin%20Ilg.pdf>
Outputs: `BIB_derived/sim/LCC_V106.2_IPC_Z/`, tag `ipc_LCC_V106p2_Z` (new
defaults in submit/harvest scripts; GHC re-runs need SRCDIR/OUTDIR/VTXRESET=1).

## 8. LCC V106.2 IPC study — CONCLUDED (2026-07-20)

The LCC IPC study is closed. Approach settled on two tracks (the first LCC
attempt used the GHC-era MDI and disagreed 3–12× — the fix was to match **both
lattice and MDI version**, see the MDI-version incident notes):

- **Track A — the deliverable (central-sample conversion).** The mdi_v2 CAD
  central production is reused directly (no re-simulation; sensor geometry/material
  identical, only readout pitch differs, invisible to Geant4). All **19,673**
  central BXs converted (394-job campaign, 0 failures) and re-segmented to the
  20 µm MAPS grid. Deliverables `outputs/BIB/pixesl_ipc_LCC_V106p2_central{,_extended}.csv`.
  Headline (recomputed from the CSV 2026-07-20, over all 19,673 BXs):
  17,141 raw SIM hits = 13,849 unique pixels; **L3 (r=131 mm) 0.306 hits/BX**
  (1.1e-4 hits/BX/cm²), **L4 (r=315.5 mm) 0.565 hits/BX** (4.4e-5 hits/BX/cm²);
  per-cm² L3 is ~2.6× busier than L4 (raw totals L3 6,019 / L4 11,122 — L4 wins
  only via ~5× area + 2× z-extent). 8,240/19,673 BXs (42%) non-empty; mean 2.1
  hits per non-empty BX; max 112 in one BX. ~4×(L3)/~8×(L4) lower than GHC V24.4.
  Validated layer-by-layer vs A. Ilg FCC Week 2026 (avg firing cells/evt:
  L0 24.0, L1 7.8, L2 4.9, L3 0.31, L4 0.57 vs his ~24/7.5/4.7/0.30/0.45–0.50).
  Published to share `BIB_IPC_LCC/`.

- **Track B — the capability (our own mdi_v2 ddsim), VALIDATED.** Same GuineaPig
  crossings through our `MAPS_o1_v01_BIB_v2`, 400-BX batch. Ledger 377 clean /
  4 seed-retry / **19 deterministic hangs**. With matched 1 keV threshold the
  MAPS layers agree with central (L3 ×1.28 +1.8σ, L4 ×0.94) → absolute scale
  anchored; inner barrel keeps +9/+23/+34% (L0/L1/L2) from an unknown central
  config, common-mode for variant comparisons. This unlocks the LDRD endgame:
  radius/pitch detector variants now run on a trusted chain.

- **Upstream, still open:** `documents/BIB_MDI_V2_UPSTREAM_NOTE.md` (Geant4-hang
  reproducers + central sample ~4% short: 19,673 sim vs 20,501 GuineaPig inputs,
  plus a request for the exact central ddsim config) is **drafted, for Ang to send** to
  A. Ciarma / J. Eysermans / A. Ilg.

**Group-update slides:** `documents/BIB_LCC_SLIDES_TEXT.md` (11-slide source, same
convention as the GHC `BIB_IPC_SLIDES_TEXT.md`) + a ready-to-present HTML deck with
the plots embedded (`scratchpad/lcc_bib_update.html`, published as a Claude artifact
2026-07-20). LCC plots: `outputs/BIB/{plots_LCC,bibstudies_LCC}/`.

**Next:** variant scan (Track B) · PixESL readout on the stream · physics⊕BIB
overlay with Z→qq · send the MDI note · other sources (SR, beam-gas) as needed.

## 9. Follow-up to the 4 Aug 2026 review: axes, L4 vs L3, truth ntuple (2026-10-05)

Two review comments on the LCC deck — "do the Y axes make sense?" and "why is layer 4
above layer 3, is it low-pT loopers?" — plus a request for ROOT files for event displays.
Slide source with all numbers: `documents/BIB_LCC_FOLLOWUP_SLIDES_TEXT.md`.

**Truth ntuple (the tool for everything below).** `analysis/make_bib_truth_ntuple.py` reads
the central EDM4hep files with uproot (no geometry load; 100 condor slices of about a minute
each; runner + submit file in `MAPS_storage/BIB_derived/truth/IPC_LCC_V106p2_central/condor/`),
`analysis/merge_bib_truth_ntuple.py` merges them into flat ROOT files one level up, in
`MAPS_storage/BIB_derived/truth/IPC_LCC_V106p2_central/`:
`ipc_LCC_V106p2_central_truth.root` (whole tracker, 2,745,527 hits),
`..._truth_vertex.root` (`--dets 0,1`, 117 MB) and `..._truth_primaries.root` (all primaries
above 1 MeV pT). Trees `hits` (hit + linked MC particle + primary ancestor + barcode +
20 µm pixel address), `particles`, `bx`. Plots and tables: `analysis/plot_bib_truth.py` →
`outputs/BIB/plots_LCC_truth/` (+ `summary_numbers.md`); event displays:
`analysis/bib_event_display.py` (uproot + matplotlib only); bib-studies histograms with
correct axis titles: `analysis/redraw_bibstudies_labelled.py` → `outputs/BIB/bibstudies_LCC_labelled/`.
Published at share `BIB_IPC_LCC/truth_ntuple/` (staging: `fcc_maps_wrapper_pixesl/results/bib_ipc_lcc_truth/`).

**What a hit is in the central sample** (read from the DD4hep v01-36 source and confirmed on
the files; the full ddsim configuration is in the `runs` tree of every central file):
one Geant4 track during one stay in one sensor; position = midpoint of first and last stored
step; momentum = mean of the momenta there (half the entry value for a stopping track);
steps below 1 keV are dropped *before* the hit is built (`filter.tracker = edep1kev` acts per
step: no hit below 1 keV, charge 10–20% low for e± below 100 MeV, and a track re-entering a
sensor can be merged into one hit, 6–11% of vertex-barrel hits); secondaries created below
1 MeV are not stored — a hit made by one has quality bit 30 set and links to its nearest
stored ancestor. `--part.keepAllParticles` alone has **no effect** with
`Geant4TCUserParticleHandler`; full truth needs `SIM.part.userParticleHandler = ""` (or
`minimalKineticEnergy = 0`).

**Axes.** bib-studies "occupancy [%]" = fired pixels ÷ number of sensors (cellIDs carry
pixel indices, the dictionary counts sensors) — not an occupancy. The x–y / r–z map colours
are hits per map cell of an edge-on projection, not densities. `sensor_size_map` of our
`MAPS_o1_v01_DetectorDimensions.json` is thickness × length (wrong by 128× / 372×; unused by
drawhits). The rateDensity plots carry 52 MHz × 3 × 5 (21× the simulated rate at 37.04 MHz).

**L4 > L3.** Real (0.565 vs 0.306 hits/BX, 20σ) and not loopers. Field + geometry: pT > 39 MeV
(L3) / 95 MeV (L4) to arrive from the beam line; 0.024 / 0.0036 primaries per BX do, confirmed
particle by particle (91% / 86%). 65% (L3) and 94% (L4) of the hits are sub-MeV electrons
released in the silicon by X-rays and soft photons from showers of the forward pairs in the
beam pipe / MDI (plus a late part returning from the outer detector); per cm² they fall only
×0.61 from L3 to L4 (charged-particle hits ×0.07) and L4 has 4.43× the silicon. A pT cut of
1 MeV on the hit-making track gives L3 0.103 vs L4 0.028; a charge threshold does not change
the order. Loopers are 23% of L3 and 3.6% of L4 hits.

**Quoting rules (replace the LCC ones of July):**
- label "LCC V106.2 IPC @ Z, central mdi_v2 sim, SimTrackerHits, 1 keV simulation cut" — not "no threshold";
- hits ≠ fired pixels: 0.306 / 0.565 hits are 0.259 / 0.445 fired 20 µm pixels per BX; the
  duplicates are 1.6 keV silicon Auger electrons next to a photo-electron (not step splitting);
- per area use the sensitive silicon: 2,710.5 cm² (L3), 12,020.7 cm² (L4) → 1.13e-4 and
  4.70e-5 hits/BX/cm², 4.2 and 1.7 kHz/cm² at 37.04 MHz;
- PixESL CSV addresses run 0–930 × 0–990 inclusive (half-width edge pixels), not [0,930)×[0,990);
- 9% (L3) / 13% (L4) of the hits are later than one bunch spacing and sit in their original BX;
- the Ilg FCC Week 2026 chart is hits with a 1.8 keV threshold on the first 2,129 BX
  (reproduced exactly): 24.00 / 7.55 / 4.65 / 0.279 / 0.390.

**Open:** dependence of the soft-photon component on sensitive thickness, Auger setting and
the beam-pipe CAD model (needs a full-truth re-simulation without the step cut); decide how
PixESL should treat duplicate-pixel rows, edge addresses, merged hits and late hits.
The central steering sets `SIM.filter.tracker` twice (`edep0`, then the template default
`edep1kev`, which wins), so the 1 keV per-step cut is probably unintended; and our July
"central-matched" test (`maps_central_steer.py`: FTFP_BERT, default range cut) was not
matched — the real central config is our BIB recipe with `edep1kev` and
`keepAllParticles = False`. With the per-step cut 8–11% of the central L0–L2 hits are merged
re-entries (each hiding at least one crossing), which our `edep0` chain keeps separate; this
probably explains part of the inner-barrel excess of our chain. A rerun of the 400-BX
validation with the verbatim central steering would settle it. Both points are in the
addendum of `BIB_MDI_V2_UPSTREAM_NOTE.md` (for Ang to send).

## 7. Validation vs official results (2026-07-07 audit)

The layer-4/layer-3 total-hit ratio (~3.5×) was independently audited (7-probe
multi-agent check: raw-file recounts with independent decoders, geometry/sensor
arithmetic, converter review, threshold/window scans, qq cross-check, sim
settings, official references). **Verdict: simulation physics, not a bug.**
Decomposition: 3.54 = (4.4–4.8× more silicon on L4) × (0.73–0.80× per-area
rate — per cm² L4 is ~25% *quieter* than L3). Prompt hits (h_time < 2 ns)
obey the solid-angle expectation (L4/L3 = 0.74); the excess is a late
(median 14 ns) population of 0.5–12 MeV looper/backsplash electrons leaving
3–31-hit strings, plus L4's double z-extent (52.6% of its hits at |z|>163 mm
where L3 has no silicon).

Layer-by-layer agreement with the official analysis (independent samples,
geometry files, and analyzer — A. Ilg, FCC Physics Workshop Jan 2026, "SIM
hits per layer", no threshold, 3,994 BX IPC@Z GHC):

| layer | official [hits/BX] | ours [hits/BX] |
|---|---|---|
| 0 | 34.3 | ~34 |
| 1 | 12.1 | ~12 |
| 2 | 8.0 | ~8 |
| 3 | 1.37 | 1.32 |
| 4 | 4.71 | 4.67 |

Reference talks:
- A. Ilg, *Studies of backgrounds in vertex detectors*, FCC Physics Workshop,
  28 Jan 2026 (the matching "SIM hits per layer" plot):
  <https://indico.cern.ch/event/1588696/contributions/6856981/attachments/3208537/5714124/Studies%20of%20backgrounds%20in%20vertex%20detectors_Armin%20Ilg.pdf>
- S. Franchellucci, A. Koulouris et al., *ALLEGRO rate and occupancy studies*,
  1st FCC TDAQ workshop, 6 Nov 2025 (slide 12: "IPC barrel occupancy
  inflation, maybe due to loopers!" — the same mechanism, flagged
  independently):
  <https://indico.cern.ch/event/1583755/contributions/6727403/attachments/3168257/5631576/FCC-TDAQ%20workshop%20ALLEGRO%20occupancy%20studies.pdf>
- A. Koulouris, *Detector occupancy studies*, FCC Physics Workshop, 29 Jan 2026:
  <https://indico.cern.ch/event/1636499/contributions/6897621/attachments/3205630/5708048/FCC%20physics%20workshop%20-%20Detector%20occupancy%20studies%20(1).pdf>
- A. Ilg, *Vertex backgrounds*, FCC Week 2026, 11 Jun 2026 (newest LCC v106.2
  lattice: L3=L4=0.31 hits/BX — the ratio is LATTICE-DEPENDENT):
  <https://indico.cern.ch/event/1552126/contributions/7128843/attachments/3290966/5884415/Vertex%20backgrounds_FCC%20Week%202026_Armin%20Ilg.pdf>
- J. Eysermans, *IPC background for LCC 25/50 ns*, MDI meeting #78, 4 May 2026
  (primaries-only counting — not comparable to raw SIM-hit totals):
  <https://indico.cern.ch/event/1679640/contributions/7066539/attachments/3267924/5836966/MDI78_GP_IPC_04052026.pdf>
- IDEA concept paper (vertex = same ARCADIA design): <https://arxiv.org/abs/2502.21223>

**Quoting rules (audit hygiene):**
- Always label results "**GHC V24.4 IPC@Z, raw SIM hits, no threshold**" —
  official numbers span ratio 1.0–3.4 depending on lattice and counting
  convention.
- Raw CSV rows overstate *fired-pixel* occupancy ~1.6× (Geant4 step-splitting,
  layer-symmetric): use the harvest's "fired px" line or
  `plot_readout_metrics.py --dedup-pixels` for absolute occupancy.
- BIB CSVs carry NO charge threshold (edep0) while the qq sample used 1 keV:
  use `--qin-min 278` for threshold-consistent comparisons (qin is in
  electrons, 3.6 eV per e-h pair).
- Divide per-BX rates by all 3,996 BXs (1,087 are empty and absent from the
  merged CSV); h_time tails reach ~2.2 µs, so quoted rates depend on the
  readout window.

## 10. Synchrotron radiation — chain prepared (2026-11-05)

Second BIB source after IPC, same two tracks, run book
`documents/BIB_SR_WALKTHROUGH.md` (hands-on, commands checked on single files). Branch
`MAPS-BIB-SR`. No production had been submitted at this date; the track-B productions followed on
2026-11-06 (§12).

**Sample facts (LCC V106.2, Z, `BIB/LCC/V106.2/SR/{core,halo}`, G. Nigrelli /
J. Eysermans).** HEPEvt files of photons only, all starting at z = −2.4 m inside the
pipe and flying towards the IP, **one beam**. One file = one event = 200,000
macro-particles of the beam, *not* a bunch crossing: the ReadMe gives a per-file
weight valid when all files are run (n of ntot files → × ntot/n). Core (99 % of the
charge, matched Gaussian): 65,184 files, ~2,480 photons each (2–100 keV, median 3 keV),
**W = 15.34**. Halo (1 %, 5-min-lifetime exponential tail): 21,644 files, ~56k photons
each (median 20 keV, up to ~2 MeV), **W = 0.47**. Generation cuts E > 2 keV, r < 18 mm at
−2.4 m, r > 9 mm at +8.4 m. **The crossing-angle boost 0.015 applies** (ReadMe; the
central files carry `crossingAngleBoost = 0.015`) — the "no boost" entry this file
carried for SR since July was wrong and is corrected in §1/§5.

**Central simulation exists.** eospublic
`.../key4hep_2026_04_08/91GeV/ALLEGRO_o1_v03_mdi_v2_CAD/sim/SR_{core,halo}_LCC_V106p2`:
65,056 files / 17.6 GB and 21,475 files / 102 GB (128 and 169 generator files short),
exactly the central IPC configuration (FTFP_BERT_EMZ, 0.05 mm, 1 keV per-step tracker
filter, keepAllParticles False, `ALLEGRO_o1_v03_CAD.xml`). Not mirrored (track A for SR was not run):
`simulation/mirror_central_sample.sh <SAMPLE> --condor --submit`.

**Chain changes.** ddsim reads `.hepevt` natively, but a run spends ~83 s on the
geometry and ~225 s on physics tables / field map against 3–5 s (core) or ~25 s (halo)
of photon tracking per file, so one file per run is 98 % overhead. `run_sr_chunk.sh` +
`submit_sr_condor.sh` concatenate NPER files into one multi-event HEPEvt input (format =
sequence of `<n>` + n lines; verified 3 files → 3 events in 331 s), run ddsim once with
the IPC steering and geometry, convert, and rewrite the CSV BX column to the generator
file ids (`.ids` sidecar; outputs `chunk_<first>_<last>`; `production_config.txt` locks
SRCDIR/NPER so a different partition cannot double count). Never pass several files as
`--inputFiles a b c`: ddsim overlays them into one event. `harvest_bib.sh` gained
`PREFIX=chunk`, a per-layer line and `SAMPLE_WEIGHT`/`SAMPLE_NTOT`;
`submit_central_convert.sh` scripts the July `convert_central.sub`; `analysis/sr_rates.py`
turns counts into hits/BX, fired px/BX and per-cm² with the weights.

**Checked 2026-11-05 (single files).** Ours, `MAPS_o1_v01_BIB_v2` + `maps_bib_steer.py`
(edep0): core 100004 → 0 tracker hits in 331 s (central: 0); halo 100047 → 25 vertex
SimHits, 7 on L4, 0 on L3, 352 s (central, ≥ 1 keV: 17, 2 on L4). Central halo file
through the converter (`resegment`): 65 s, 2 L4 rows. Mirror script (2 files, run mode
+ condor dry run), central-conversion submit (dry run) + runner on 2 files + weighted
harvest + `sr_rates.py`: all run as written. SR submit (dry run, partition-lock
refusal) + `run_sr_chunk.sh` on a 2-file core chunk: 398 s, ledger `ok-seed1`, 0 hits,
chunk-mode harvest reports coverage file by file.

**Budget.** Track B with NPER = 20: core 3,260 jobs × ~8 min ≈ 430 CPU-h, halo 1,083
jobs × ~15 min ≈ 270 CPU-h. Track A: 65 s per file in the converter → core ≈ 1,175 CPU-h,
halo ≈ 390 CPU-h (a multi-file converter mode would cut this 50×, not written).

**Open before any number is quoted** (ask G. Nigrelli / J. Eysermans):
(1) the files describe one beam — whether per-BX numbers count both (`--beams 2`);
(2) whether the official ALLEGRO SR plots apply these weights and sum core + halo;
(3) the PixESL per-BX stream cannot be cut from the sample (the whole core sample is
1/15 of one crossing) — it has to be synthesised by resampling the hit pool, not
implemented. The single halo file above extrapolates to ~1e4 L4 hits per BX; that is
the statistics of one file and must not be quoted.

## 11. Outputs folder reorganised, GHC results deleted (2026-11-06)

Before launching the SR productions, `outputs/BIB/` was restricted to results of our own
ddsim runs (track B): the 400-BX `pixesl_ipc_LCC_V106p2_v2_validation*` CSVs, the walkthrough
`hands_on/` and `hands_on_sr/` folders, and `geometry/MAPS_o1_v01_DetectorDimensions.json`
(bib-studies dictionary, rescued from `bibstudies_LCC/`). Everything derived from the central
IPC production was moved, byte-identical, to
`MAPS_storage/BIB_derived/archive/outputs_BIB_2026-11-06/trackA/` (README + `MANIFEST.sha256`,
126 MB: the central CSVs, `plots_LCC`, `bibstudies_LCC`, `bibstudies_LCC_labelled`,
`plots_LCC_truth`, `displays3d`, both `README_share_LCC*.md`, `hands_on/central_bx_100003.*`).
The published copies on the share site are untouched.

GHC V24.4 / v1-MDI material was deleted: `outputs/BIB/pixesl_ipc_GHC_V24p4_Z*`, `plots/`,
`bibstudies/`, `README_share.md`, `ddsim_bx1.log`, the production tree
`MAPS_storage/BIB_derived/sim/GHC_V24.4_IPC_Z` (32 GB, 18,484 files), the one-crossing test
`BIB_derived/GHC_V24.4_IPC_Z_vtx000` and the GHC smoke files in `BIB_derived/test/`. What remains
of GHC: the raw input mirror `MAPS_storage/BIB/GHC/` (13 GB, from EOS) and the published share
folder `FCC/MAPS/BIB_IPC/`. Section 3 above stays as the record of those numbers.

The loose June-2026 MAPS-wrapper smoke tests and the Hbb checks at the top of `outputs/` were
grouped into `outputs/maps_wrapper_smoke_2026-06/` and `outputs/Hbb_checks_2026-06/`; `gun/`,
`whizard_*` and `diag_check/` stay where scripts expect them.

## 12. SR and IPC own-ddsim productions submitted (2026-11-06 17:55-17:58)

`BIB_derived/sim/` was emptied (the 400-BX v2 validation, the central-match test, V2CHECK and the radius-scan
dry runs; the merged validation CSVs stay in `outputs/BIB/`) and the two track-B SR productions were submitted
with `submit_sr_condor.sh --submit`, NPER = 20, `MAPS_o1_v01_BIB_v2.xml`, `maps_bib_steer.py`, 8 GB, 8 h:

| sample | condor cluster | jobs | output |
|---|---|---|---|
| halo | 603 | 1,083 | `MAPS_storage/BIB_derived/sim/SR_halo_LCC_V106p2/` |
| core | 604 | 3,260 | `MAPS_storage/BIB_derived/sim/SR_core_LCC_V106p2/` |
| IPC (own ddsim, all 20,501 LCC V106.2 crossings, NBX = 10, no vertex reset) | 605 | 2,051 | `MAPS_storage/BIB_derived/sim/IPC_LCC_V106p2/` |

Each job concatenates 20 generator files into one ddsim run (`sim/chunk_<first>_<last>.edm4hep.root` + `.ids`)
and converts it (`csv/chunk_*.csv`, BX column = generator file id); `ledger/chunk_*.status` records the outcome.
Harvest with `PREFIX=chunk` and the sample weight (halo W = 0.47, NTOT = 21641; core W = 15.34, NTOT = 65184),
then `analysis/sr_rates.py` (see BIB_SR_WALKTHROUGH.md §6-7). Findings of the same day that frame the result:
the core fan is absorbed on the tungsten two-jaw mask at z = -2.33 m (7 mm half-gap), the halo photons are
quadrupole SR from QC1/QC2 and 83% of them leave the simulated volume because the pipe model ends at 6 m
(also true of the central production) — see the SR walkthrough §7 before quoting halo rates.

### 12.1 First result: SR halo complete (2026-11-06 23:20)

All 1,083 halo chunks finished (1,078 on the first seed, 5 on the retry seed; mean 17 min per job,
95 GB of sim ROOT), harvested to `outputs/BIB/pixesl_sr_halo_LCC_V106p2{,_extended}.csv`
(`PREFIX=chunk SAMPLE_WEIGHT=0.47 SAMPLE_NTOT=21641`). 89.6% of the 21,644 halo files give at least one
MAPS hit (median 10 rows per file with hits, max 49), so the statistics are spread, not a few outliers.
Scaled with W × ntot/nfiles = 0.4699 to **one bunch passage of one beam** (`analysis/sr_rates.py`):

| | L3 | L4 | both |
|---|---|---|---|
| raw SimHit rows | 96,003 | 123,360 | 219,363 |
| fired 20 µm pixels / BX, no threshold | 16,375 ± 88 | 20,605 ± 98 | 36,980 ± 132 |
| fired pixels / BX, qin ≥ 1 keV (278 e⁻) | 10,493 | 13,799 | 24,292 |
| fired pixels / BX / cm², no threshold | 6.1 | 1.6 | |

Hit times (CSV `h_time` is in **picoseconds**, PixESL convention): 97.6% within −2…+5 ns of the crossing,
1.8% at 5–20 ns, 0.6% later (max 71 ns, photons bounced back from the forward pipe). 64% of the rows
carry less than 1 keV. Caveats before quoting: one beam (×2 if both count), the halo model (1% of the
charge, 5-minute lifetime) sets the absolute scale, our `edep0`/full-truth steering versus the central
1 keV per-step cut, and the pipe model ending at 6 m (§10/§12). For scale, the IPC baseline is
0.26 / 0.45 fired pixels per BX on L3 / L4.

Core: 870 of 3,260 chunks (17,400 files) done at 23:30 with 113 hit rows in total, i.e. the dipole fan
is fully absorbed on the mask as expected; its final rate will be a per-mille of the halo. IPC (605)
had not started.


### 12.2 All three productions complete and checked (2026-11-08 10:45)

Check of 2026-11-08: the three clusters show only submit/execute/terminate events (no held, evicted or
aborted jobs), every unit has a ledger entry, and the sim and csv file counts equal the ok count.

| production | units | ok seed 1 | ok seed 2 | failed | sim ROOT | job wall time (median) |
|---|---|---|---|---|---|---|
| SR halo (603) | 1,083 chunks = 21,644 files | 1,078 | 5 | 0 | 95 GB | 17 min |
| SR core (604) | 3,260 chunks = 65,184 files | 3,236 | 24 | 0 | 12 GB | 9 min |
| IPC (605) | 20,501 crossings in 2,051 jobs | 19,457 | 184 | 859 timeout + 1 crash | 84 GB | 114 min per 10-BX job |

IPC failures: 860 crossings (4.2%), listed in `outputs/BIB/pixesl_ipc_LCC_V106p2.failed_bx.txt`; 859 hung the
Geant4 navigation on both seeds (2 x 2400 s watchdog, rc 124), one aborted (bx 110909, rc 133). This is the known
mdi_v2 CAD behaviour, not a farm problem: the July 400-BX validation had 19/400 = 4.75% hangs and 4 seed rescues,
the hourly timeout fraction is flat over the 33 h of running, and the timeouts per 10-BX job follow Poisson(0.42)
(1331 / 603 / 96 / 20 / 1 jobs with 0 / 1 / 2 / 3 / 4). The 720 jobs that exited with code 1 are exactly the jobs
with at least one failed crossing. The central production is 4% short for the same reason (19,673 of 20,501, §6).

**SR core** (`PREFIX=chunk SAMPLE_WEIGHT=15.34 SAMPLE_NTOT=65184`, `outputs/BIB/pixesl_sr_core_LCC_V106p2*`):
only 81 of the 65,184 files (0.12%) give a MAPS hit, 1-3 pixels each and never in both layers; 382 raw rows,
126 fired pixels in total (63 per layer). Scaled with W = 15.34 to one bunch passage of one beam:

| | L3 | L4 | both |
|---|---|---|---|
| raw SimHit rows / BX | 2,961 | 2,899 | 5,860 |
| fired 20 µm pixels / BX, no threshold | 966 ± 122 | 966 ± 122 | 1,933 ± 172 |
| fired pixels / BX, qin ≥ 1 keV (278 e⁻) | 598 ± 96 | 598 ± 96 | 1,197 ± 135 |
| fired pixels / BX / cm², no threshold | 0.36 | 0.075 | |

That is 5% of the halo rate of §12.1 (36,980 /BX), with a 9-11% statistical error from the 81 contributing
files: the dipole fan is removed by the two-jaw mask, what remains are mask leak-through and secondaries.
The halo caveats of §12.1 (one beam, model normalisation, edep0 steering, pipe model ending at 6 m) apply.

**IPC own ddsim, full sample** (standard harvest, `outputs/BIB/pixesl_ipc_LCC_V106p2*`): 19,641 crossings,
8,471 (43.1%) with at least one MAPS hit, at most 70 rows in one crossing; 42,367 raw rows = 21,335 fired pixels:

| | L3 | L4 | both |
|---|---|---|---|
| fired pixels / BX, no threshold | 0.355 ± 0.004 | 0.731 ± 0.006 | 1.086 |
| fired pixels / BX, qin ≥ 1 keV | 0.272 ± 0.004 | 0.484 ± 0.005 | 0.756 |
| central production, 1 keV step cut (§6) | 0.259 | 0.445 | 0.704 |
| ratio own / central at 1 keV | 1.05 | 1.09 | 1.07 |

With the matched 1 keV threshold the own chain reproduces the central sample to 5-9% on the full statistics
(the 400-BX validation of §6 gave ×1.28 / ×0.94); the no-threshold column is what the `edep0` steering adds
(sub-keV depositions: 23% of the L3 and 34% of the L4 pixels). Hit times (ps in the CSV): 45.9% within
-2..+5 ns, 33.4% at 5-20 ns, 20.7% later, up to 7.5 µs (loopers, backscatter, muon-decay electrons; cf. the
3D displays). For scale: one beam's SR halo is 3.4e4 times the IPC rate on the MAPS layers before any of the
SR caveats are resolved.

Open after this: the MDI questions of §12 (one beam or two, pipe model beyond 6 m, official SR weighting),
the upstream note on the 4% hangs (§6), and a resampled per-BX PixESL stream for the SR samples (not implemented;
the SR CSVs hold one macro-event per generator file, BX column = file id).

**Are the 860 lost IPC crossings worth a rerun? (2026-11-08)** No. (i) The hangs are deterministic for a given
seed: all 19 July failures failed again with the same seeds, and a plain resubmission would replay the same two
seeds. (ii) 574 of our 860 failed crossings are exactly crossings that the central production also lacks
(`BIB_central/.../IPC_LCC_V106p2` has 19,673 of 20,501; 35 would overlap by chance), so both chains lose the
same pathological events of the mdi_v2 CAD geometry. (iii) The failed crossings are ordinary GuineaPig events:
1125 vs 1124 pairs per crossing, same maximum energies. (iv) Bias bound from the 184 crossings that hung on seed 1
but finished on seed 2: they yield 1.27 ± 0.13 fired px/BX against 1.085 ± 0.015 for the rest (1.4σ); if all
860 lost crossings behaved like them, the all-crossing rate would be 1.094 instead of 1.086 px/BX (+0.7%), well
below the other uncertainties. A third-seed retry (needs `BIB_SEED_BASE` made overridable in `run_bib_chunk.sh`,
hard-coded 42, and an id list restricted to the 860) would recover of order 100-150 crossings for ~600 CPU-h;
the real fix is upstream in the CAD import (upstream note, §6).

### 12.3 Hits per BX in each vertex-barrel layer: SR halo, SR core, own IPC (2026-11-09)

The bib-studies "hits per layer" plots (`h_avg_hits_x_layer`, `h_avg_firing_cells_x_layer`) for the three own
productions, made with `analysis/hits_per_layer.py` from the sim files (uproot, same definitions as `drawhits.py`:
identical counts on a test chunk, and identical to the harvests on L3/L4). Plots, CSV tables and a README with all
numbers: `outputs/BIB/hits_per_layer/{sr_halo,sr_core,ipc}/` and `compare/`; commands in
`BIB_SR_WALKTHROUGH.md` §7.1. No threshold (our `edep0` steering); SR = one bunch passage of one beam.
Two conventions differ from §12.1-12.2 (`sr_rates.py`): the errors here are the spread of the per-file counts
(there: Poisson on the raw counts, e.g. halo L3 ± 119 against ± 88), and per cm² uses the sensitive silicon
(there: the cylinder area 2πr·2L, 2,662.8 / 12,904.4 cm² for L3 / L4, hence 6.1 / 1.6 against 6.04 / 1.71 below).
Quote the numbers of this section:

| layer | SR halo hits / BX | SR halo fired px / BX | SR core hits / BX | SR core fired px / BX | IPC hits / BX | IPC fired px / BX |
|---|---|---|---|---|---|---|
| 0 | 68,936 ± 414 | 23,309 ± 142 | 5,415 ± 680 | 1,549 ± 202 | 27.86 ± 0.11 | 26.82 ± 0.10 |
| 1 | 68,243 ± 408 | 24,214 ± 145 | 4,096 ± 598 | 1,089 ± 163 | 9.095 ± 0.067 | 8.392 ± 0.063 |
| 2 | 84,712 ± 453 | 30,441 ± 164 | 6,351 ± 722 | 2,117 ± 247 | 6.187 ± 0.059 | 5.496 ± 0.056 |
| 3 | 45,115 ± 329 | 16,375 ± 119 | 2,961 ± 476 | 966 ± 157 | 0.625 ± 0.015 | 0.355 ± 0.011 |
| 4 | 57,971 ± 372 | 20,605 ± 133 | 2,899 ± 485 | 966 ± 163 | 1.532 ± 0.019 | 0.731 ± 0.010 |

| layer | sensitive area [cm²] | SR halo hits / BX / cm² | SR halo pixel occupancy / BX | IPC hits / BX / cm² | IPC pixel occupancy / BX |
|---|---|---|---|---|---|
| 0 | 184.3 | 374 | 7.9e-4 | 0.151 | 9.1e-7 |
| 1 | 491.5 | 139 | 3.1e-4 | 0.0185 | 1.1e-7 |
| 2 | 1,105.9 | 76.6 | 1.7e-4 | 0.0056 | 3.1e-8 |
| 3 | 2,710.5 | 16.6 | 2.4e-5 | 2.3e-4 | 5.2e-10 |
| 4 | 12,020.7 | 4.8 | 6.9e-6 | 1.3e-4 | 2.4e-10 |

What the plots show:
- **SR halo is flat across the layers** (45k-85k hits per BX in every layer) where IPC falls by a factor 45 from L0 to
  L3. Per cm² the halo falls by 78 from L0 to L4, IPC by 1,200: the halo hits are made by photons that cross the whole
  vertex detector, not by low-pT charged particles confined by the field.
- **Halo over IPC** grows with radius: ×2,500 (L0), ×7,500 (L1), ×13,700 (L2), ×72,000 (L3), ×38,000 (L4) in hits.
  As simulated, one beam's halo would give a pixel occupancy of 8e-4 per BX in L0, against 9e-7 for IPC.
- **SR core is 5-8% of the halo** in every layer, with 11-17% statistical error (1,416 raw hits in the whole sample).
- **Hits are not fired pixels for SR**: a halo photon interaction gives about 3 SimTrackerHits per fired pixel with
  `edep0` (1.6 after a 1 keV cut per hit), IPC in L0 gives 1.04. 64% of the halo hits are below 1 keV. Use the
  fired-pixel plot for occupancy.
- **Own IPC against central** with hits ≥ 1 keV (comparable to, not the same as, the central per-step cut):
  26.9 / 8.43 / 5.51 / 0.325 / 0.634 hits per BX against 24.0 / 7.8 / 4.9 / 0.306 / 0.565, i.e. +12 / +8 / +12 /
  +6 / +12%. The inner-barrel excess of the 400-BX validation (+9 / +23 / +34%) shrinks to about 10% on full statistics.

The halo caveats of §12.1 apply unchanged to all halo numbers here (one beam, halo-model normalisation, `edep0`,
pipe model ending at 6 m); the size of the halo rate makes the open MDI questions of §12 the next thing to settle.

**Normalisation re-checked (2026-11-09, "why is SR so different from IPC?").** The SR ReadMe states: weights are for
a run over all files (n of ntot files: weight × ntot / n), bunch intensity 2.02e11, halo = 1% of the bunch charge
(exponential tails, 5-minute lifetime), core = 99%, 200,000 macro-electrons per file. Its weights follow from these
inputs: 2.02e11 × 0.01 / (200,000 × 21,641) = 0.467 and 2.02e11 × 0.99 / (200,000 × 65,184) = 15.34, so W is the
number of real electrons per macro-electron and one bunch is 10,100 halo files or 999,900 core files. The input files
carry no per-photon weight (status 1, PDG 22, zero mass and mother/daughter fields for every line). Per bunch passage
of one beam the samples therefore contain 5.75e8 halo photons (mean 48 keV, 14% above 100 keV; 164 W at 37.04 MHz)
and 2.47e9 core photons (mean 3.9 keV; 57 W), against about 1,125 e± per crossing for IPC. Hits per primary:
halo 5.7e-4, core 8.8e-6, IPC 0.040. The halo photon is 70 times less likely to leave a hit than an IPC particle;
there are 5e5 times more of them. Dividing the per-file average by anything other than this (for example quoting
"hits per event × W" = 7 hits) would be wrong by the 21,641 files. The absolute halo rate is linear in the assumed 1%
halo population; no published SR occupancy for FCC-ee was found to compare with (André, FCC Physics Workshop 2025:
occupancy from SR tails "under study").

**Hits versus fired pixels in the SR samples (2026-11-09, chunk_100047_101110).** 499 hits sit in 183 pixels: 75 pixels
have one hit, 108 have two to seven. A multi-hit pixel is one photon absorbed in the silicon: the photo-electron
(e.g. 30.2 keV from a 32.6 keV photon), the 1.6 keV silicon K-Auger electron and two to four L-shell Auger electrons of
0.03-0.1 keV are separate Geant4 tracks, hence separate SimTrackerHits in the same pixel (all link to the photon as
nearest stored ancestor). Energy summed per pixel: median 14 keV for the multi-hit pixels, 0.05 keV for the single-hit
ones, which are isolated sub-keV deposits kept only because of `edep0` and vanish with any threshold.

**Why the three sources differ so much (2026-11-09).** Every vertex-barrel hit of the SR samples was traced back to
its primary photon (30 halo chunks = 34.2 M photons; all 3,260 core chunks = 161 M photons). The hit is made by the
primary photon itself in all cases, by photo-absorption in the silicon; what decides is the photon energy:

| photon energy | share of halo photons | share of core photons | P(photon leaves a hit), halo | P, core |
|---|---|---|---|---|
| 2-10 keV | 33.7% | 98.3% | 1.7e-7 | 0 |
| 10-30 keV | 25.9% | 1.35% | 9.2e-5 | 4.9e-5 |
| 30-100 keV | 26.8% | 0.27% | 2.4e-4 | 3.6e-4 |
| 100-300 keV | 12.0% | 0.05% | 3.0e-4 | 2.3e-4 |
| > 300 keV | 1.7% | 0 | 3.0e-4 | - |

Below 10 keV nothing gets through the beam pipe; above 30 keV two to four photons in 10,000 leave hits (4.5 hits each),
the same for core and halo. So: SR core has the most photons (2.47e9 per bunch) but 98.3% are below 10 keV (dipole
fan, critical energy ~8 keV) and only 4e7 can matter; SR halo has 5.75e8 photons of which 66% are above 10 keV
(quadrupole SR at large amplitude, median 20 keV, tail to MeV), 3.8e8 that can matter, hence 15 times the core hits;
IPC has only about 1,125 e± per crossing, 4% of which leave a hit because the 2 T field confines the rest near the
beam line (pT above 4 MeV needed for L0, 39 MeV for L3). Hit-making halo photons have a median of 62 keV against
20 keV for all halo photons; 62% of them end inside |z| < 150 mm.

**Per cm², per sensor, thresholds (2026-11-09, second pass of `hits_per_layer.py`).** The scan now also counts per
sensor and for a threshold ladder (0, 50, 100, 150, 200, 278, 400, 500, 700, 1000 electrons = 0 to 3.6 keV, refined from
six to ten steps the same day; comparison plots at none / 100 / 278 / 500 electrons, `compare/scan_*` over the whole ladder;
a hit passes on its own eDep, a pixel on the energy summed over its hits). Plots: `<tag>/h_{hits,fired_pixels}_per_BX_per_cm2_x_layer`
(layer average, shaded 10-90% range of the sensors, hottest sensor), and every comparison plot for every
threshold in `compare/` (`thr0_none` = no threshold; since 2026-12-02 one plot per quantity, without threshold,
`compare/<quantity>`, and the ladder goes on to 100 keV in `compare/scan_wide_*`). Fired pixels per BX per cm², no threshold:

| layer | SR halo average | halo 10-90% of sensors | halo hottest sensor | SR core average | IPC average | IPC hottest sensor |
|---|---|---|---|---|---|---|
| 0 | 126 | 55.9 - 250 | 350 | 8.41 | 0.146 | 0.169 |
| 1 | 49.3 | 24.7 - 81.5 | 114 | 2.22 | 0.0171 | 0.0238 |
| 2 | 27.5 | 12.8 - 44.8 | 60.1 | 1.91 | 0.00497 | 0.0168 |
| 3 | 6.04 | 4.08 - 8.17 | 11.1 | 0.357 | 1.31e-4 | 3.5e-4 |
| 4 | 1.71 | 0.89 - 2.68 | 4.59 | 0.080 | 6.1e-5 | 2.9e-4 |

- The halo is not uniform inside a layer: the hottest sensor is 2-3 times the layer average and the 10-90% range spans
  a factor 2-4.5; IPC is uniform in L0-L1 (hottest 1.2-1.4 times the average). The core sample has too few hits for any
  per-sensor statement (most sensors never hit; hottest sensor 3-8 raw counts), so the plots mark a hottest sensor
  below 20 raw counts (hollow point, or raw count printed) and draw the 10-90% band only where the 10% sensor is above
  zero (halo: all layers; IPC: all layers; core: none, the plot says so).
- Thresholds: the halo fired pixels drop by a third between no threshold and 100 electrons (isolated sub-keV deposits,
  §12.3 above) and then hardly move: all layers 114,944 / 76,490 / 75,478 / 74,766 / 71,651 / 66,881 per BX for
  0 / 100 / 200 / 278 / 500 / 1000 electrons (the first, six-step ladder). Halo hits drop 325k -> 119k at 100 electrons and again to 70k at 500 electrons, where the 1.6 keV Auger
  hits go. IPC L0-L2 are flat (26.82 -> 26.46 in L0); IPC L3 / L4 fall from 0.355 / 0.731 to 0.275 / 0.493 at 100 electrons.
- With the pixel-summed threshold the 1 keV numbers are 10,516 (L3) and 13,832 (L4) fired pixels per BX for the halo,
  against 10,493 / 13,799 with the per-row cut of the CSV tools.
- As rates at 37.04 MHz, one beam, 1 keV threshold: halo 144 MHz/cm² on L3 and 43 MHz/cm² on L4 (3.1 GHz/cm² on L0),
  against 3.7 kHz/cm² for IPC on L3. These halo rates are the reason the normalisation questions of §12 come first.

**Where the hot sensors are (sensor maps, 2026-11-09).** `sr_halo/map_fired_pixels_per_BX_per_cm2` shows the halo pattern
directly: in L0 two bands along z at φ = ±90° (top and bottom), 2.6 times the rate of the sensors at φ = 0 / 180°; this is
the vertical stripe of the quadrupole-SR photons that passes the horizontal mask gap. The top/bottom excess fades with
radius (1.7 / 1.4 / 1.3 / 1.2 in L1-L4). L1-L4 are in addition hotter on the upstream side of this beam, z < 0 against
z > 0: 1.6 / 2.0 / 1.3 / 1.2 (L0: 1.0); the second beam would mirror this in z. IPC (`ipc/map_...`) is uniform in L0-L1 and
has hot spots at both ends of L2 around φ = 0 (about 3 times the layer average); its L3 / L4 maps and the core sample are
statistics-limited.

**Physics signal on the comparison plots (2026-11-09).** A Z → qq̄ event is not a bunch crossing, so the signal is drawn
twice: "one event" (hits of one hadronic Z, what a crossing containing a Z adds) and "BX average" (× events per crossing =
L σ / f_BX = 1.4e36 cm⁻²s⁻¹ × 30.44 nb / 37.04 MHz = 1.15e-3, i.e. one hadronic Z every 870 crossings or 23.5 µs; the
luminosity is the FCC-ee baseline, not confirmed for LCC V106.2 — `--events-per-bx` of `hits_per_layer.py`). The June-2026 qq production (10,000 events, `MAPS_o1_v01.xml`,
`maps_steer.py` with a 1 keV step cut) gave 24.9 / 24.4 / 27.6 / 20.1 / 20.5 hits per event in L0-L4 (≈ 1 hit per fired
pixel), i.e. a Z event equals IPC in L0 and exceeds it 15-30× in the MAPS layers, while the BX average (0.03 per layer) is
1,000× below IPC; even a crossing with a Z is three orders of magnitude below the SR halo. Signal hits concentrate at
|z| < 32 mm in L0 (20× the end sensors), as expected from 1 + cos²θ. That production was deleted at the user's request and
re-simulated with the background settings (`maps_signal_bibcfg_steer.py`, BIB_v2 beam pipe, no energy threshold): condor
cluster 606, 100 jobs × 100 events, into `MAPS_storage/generation/edm4hep/winter2023/wzp6_ee_qq_ecm91p2/` (README there).

**Decision 2026-11-09: no extra SR core simulation.** The core sample's per-sensor numbers are statistics-limited (436 raw
fired pixels in the whole sample, 94-99% of the MAPS sensors never hit) because the 65,184 central files are 6.5% of one
bunch. A filtered multi-seed re-simulation of the same photons (photons above 5 keV only, ~7 CPU-h per pass, 100 passes
for a resolved pattern in L0-L3) was proposed and declined: we stay with the central samples as delivered. More statistics
would have to come from the sample authors as additional generator files. The central ALLEGRO SR simulations carry the
same photon population and would not help.

**Z → qq̄ with the background settings, done (2026-11-09 22:10).** Cluster 606: 99 of 100 jobs finished (exit 0, median
39 min, peak memory 7.3-7.7 GB, so the 8 GB request was needed with the CAD beam pipe); job 20 hung in the Geant4
navigation at its event 65 and was removed, its partial file deleted → 9,900 events in
`MAPS_storage/generation/edm4hep/winter2023/wzp6_ee_qq_ecm91p2/`. Per event, no threshold (fired pixels in brackets):
L0 25.73 (25.38), L1 25.03 (24.66), L2 28.42 (27.99), L3 20.24 (19.95), L4 23.52 (23.18); a 1 keV threshold removes
0.7% of the hits and 0.2% of the pixels, 500 electrons 1%. Against the June production (old beam pipe, 1 keV step cut):
+3% in L0-L2, +1% in L3, +15% in L4, i.e. the beam-pipe model, not the threshold. Per sensor: central L0 sensors
(|z| < 32 mm) see 20× the end sensors (1 + cos²θ), hottest L0 sensor 0.371 fired pixels per event per cm² = 2.7× the
layer average. The June stand-in (`qq_june2026`) was removed from `outputs/BIB/hits_per_layer/`; `qq/` replaces it in
all comparison plots (solid = one event, dashed = average per crossing, 1 per 870 BX).

**Z → qq̄ complete and converted (2026-11-10 00:30).** Chunk 20 was regenerated with WHIZARD seed 10062 (cluster 607,
exit 0, 100 events, 7.5 GB peak): the sample is 10,000 events in 100 files. Per event, no threshold: 25.74 / 25.04 / 28.45 /
20.25 / 23.54 hits and 25.40 / 24.67 / 28.02 / 19.96 / 23.20 fired pixels (L0-L4). PixESL tables of the MAPS layers made with
`harvest_pixesl.sh` (NPER=100, BIB_v2 compact): `outputs/BIB/pixesl_qq_ecm91p2_bibcfg{,_extended}.csv` + `.metadata.json`,
437,863 rows (L3 202,456, L4 235,407 = the scan counts), 9,986 events with a MAPS hit, BX column = event index; the June
`MAPS_storage/pixesl_qq_10k*` tables of the deleted production are stale and should be removed (left in place). All four PixESL tables (IPC, SR halo, SR
core, Z → qq̄) and the per-layer results are published under
https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/{SR_Halo,SR_Core,IPC,qq,compare} (`stage_bib_lcc.py` + `publish_bib_lcc.sh`);
plots are also written as SVG, which the 10 Nov slides embed as vector graphics with a PNG fallback.
