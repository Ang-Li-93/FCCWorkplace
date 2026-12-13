# Beam-gas and Touschek background chain — hands-on walkthrough

How to run the two single-beam loss backgrounds, **beam-gas** (bremsstrahlung and
Coulomb scattering on the residual gas) and **Touschek** scattering, through the
MAPS/PixESL chain with our own ddsim. Environment, geometry, converter and condor
conventions are those of [BIB_IPC_WALKTHROUGH.md](BIB_IPC_WALKTHROUGH.md) and
[BIB_SR_WALKTHROUGH.md](BIB_SR_WALKTHROUGH.md); only the differences are described here.

State on 2026-12-01: samples mirrored, scripts written, a 5-event test per sample and a
pilot of 15 condor jobs (§4) ran without failures, and the full plan of §5 (both beams,
900 jobs) was submitted as condor clusters 708–731; submit log
`$STORE/BIB_derived/sim/submit_loss_all_20261201.log`.

State on 2026-12-02: all 900 chunks finished (893 on the first seed, 7 on the second, no
failure; 180,000 events, 58 GB). Results in §8; the two beams do not agree for losses
inside QC1, for two reasons that are not ours (§9).

```
REPO=/gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace
STORE=/gpfs/mnt/gpfs01/usfcc/MAPS_storage
SIM=$REPO/fcc_maps_wrapper_pixesl/simulation
```

## 1. The samples

Xsuite multi-turn tracking of the e+ ring with FLUKA collimators (G. Broggi), LCC V106.2
at the Z, version v2 of 2026-11-04. Mirror of `/eos/project/f/fcc-ee-mdi/BIB/LCC/V106.2/`,
checksums compared with EOS on 2026-12-01:

| file | process | entries | rate, one beam, one IR | lost particles per BX |
|---|---|---|---|---|
| `$STORE/BIB/LCC/V106.2/touschek/Z/touschek.root` | Touschek | 35,880 | 1.56 MHz | 0.039 |
| `$STORE/BIB/LCC/V106.2/beamgas/Z/brems.root` | beam-gas bremsstrahlung | 11,933 | 32.2 MHz | 0.81 |
| `$STORE/BIB/LCC/V106.2/beamgas/Z/coulomb.root` | beam-gas Coulomb | 26,915 | 7.31 MHz | 0.18 |

Read the `README.md` next to each file before quoting anything. What matters for us:

- One entry of the TTree `xsuite` is one e+ or e− **lost on the beam pipe within ±6 m of
  the IP**, with the `rate` [1/s] it stands for. The vertex sits 20 µm inside the wall of
  the CAD pipe of k4geo `mdi_v2`, so the simulation must use that pipe
  (`MAPS_o1_v01_BIB_v2.xml`; our port is commit 866d8de4 of `aciarma/k4geo:mdi_v2`, still
  the head of that branch).
- Almost all particles have the full beam energy (median 44.8 GeV) and hit the wall at
  about 5 mrad.
- **e+ beam only.** The e− beam is the mirror image (z → −z, e+ ↔ e−, same rates) and is
  simulated separately because the solenoid is not mirror-symmetric.
- Rates are for 12,000 bunches of 2.02e11, so per bunch crossing divide by
  **f_BX = 39.688 MHz**. (The SR and IPC plots quote 37.04 MHz for the conversion of
  per-BX numbers into rates; per-BX numbers do not depend on it.)
- The beam-gas rates assume a **pessimistic vacuum** (1e-7 mbar in the arcs, about one
  hour of conditioning). They scale with the arc pressure: a conditioned machine is up to
  100 times lower.
- Left out by the authors because k4geo has no pipe there: losses beyond ±6 m and on the
  aperture step at s = −6 m. For Coulomb this is 57 % of the loss rate within ±10 m, for
  bremsstrahlung 17 %, for Touschek 14 %. Most of it is the step at s = −6 m, i.e.
  upstream losses, the kind that reaches the detector (§4), so the numbers of this chain
  are a lower bound.
- Only e±. No photons (not the bremsstrahlung photon itself, not the collimator showers).
- An older, separate beam-gas dataset (FLUKA showers from the IR collimators,
  `$STORE/BIB/LCC/V106.2/collimation/Z/*.hepevt`, preliminary rates) is not used here.

## 2. How the chain differs from SR and IPC

| | IPC | SR | beam-gas, Touschek |
|---|---|---|---|
| input | `.pairs`, one file = one BX | `.hepevt`, one file = a sub-sample of one beam | weighted list of lost particles |
| one ddsim event | one bunch crossing | one generator file | **one lost particle** |
| crossing-angle boost | 0.015 | 0.015 | **0**: the converter already rotates into the k4geo frame |
| normalisation | count per event | weight per file | events drawn ∝ rate; per BX = counts × (R / f_BX) / events |

```
touschek.root / brems.root / coulomb.root         weighted losses, Xsuite frame of the e+ orbit
   | select_xsuite_losses.py --smin --smax         (optional) one region along the beam line
   | xsuite_to_edm4hep.py -n NJOBS -e NPER         one particle per event, drawn ∝ rate, k4geo frame
   v
$STORE/BIB_derived/gen/<name>/<sample>_<job>.root
   | run_loss_chunk.sh      ddsim --crossingAngleBoost 0, then the PixESL converter
   v
$STORE/BIB_derived/sim/<name>/{sim,csv,ledger}/chunk_<first>_<last>.*      BX column = event id
   | PREFIX=chunk SAMPLE_WEIGHT=<R/f_BX> SAMPLE_NTOT=1 harvest_bib.sh
   v
outputs/BIB/pixesl_<name>.csv   and the per-BX numbers of that production
```

`xsuite_to_edm4hep.py` is the upstream converter, copied unchanged from the
`xsuite-beam-losses` branch of `gbrogginess/bib-studies` (commit d2bea2c); it is not in
HEP-FCC/bib-studies `main` yet. `<name>` is `touschek_<eplus|eminus>[_<region>]_LCC_V106p2`
or `beamgas_<brems|coulomb>_<eplus|eminus>[_<region>]_LCC_V106p2`.

## 3. One job by hand

```
source $REPO/setup_MAPS.sh
T=$STORE/BIB_derived/test

# 5 events drawn from the whole Touschek sample
python3 $SIM/xsuite_to_edm4hep.py -i $STORE/BIB/LCC/V106.2/touschek/Z/touschek.root \
        -o $T/loss_gen -n 1 -e 5

# job 0 of 5 events: ddsim + conversion (9 min, of which 6 are start-up; 7.4 GB)
bash $SIM/run_loss_chunk.sh 0 5 $T/loss_gen touschek \
     $REPO/k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml \
     $SIM/maps_bib_steer.py $T/loss_touschek
```

The converter prints the normalisation (`0.03925 lost particles per BX, one event = 25.47 BX`).
The runner writes `sim/chunk_0_4.edm4hep.root`, `csv/chunk_0_4{,_extended}.csv` and
`ledger/chunk_0_4.status`. Use `--beam e-` in the converter for the other beam.

## 4. Why the production is split into regions

Where the rate is, in s [m] along the e+ orbit (s > 0 is downstream of the IP):

| region | s range | Touschek | bremsstrahlung | Coulomb |
|---|---|---|---|---|
| `up` | s < −0.5 | 4.3 % (602 entries) | 3.9 % (2,316) | 0.085 % (12,635) |
| `ip` | −0.5 ≤ s < 0.5 | 0.93 % (64) | 0.72 % (979) | 0.019 % (2,393) |
| `dnear` | 0.5 ≤ s < 3 | 2.2 % (30) | 0.19 % (336) | 0.0055 % (1,211) |
| `dfar` | s ≥ 3 | 92.5 % (35,184) | 95.2 % (8,302) | 99.89 % (10,676) |

Inside `dfar`, 87 % (Touschek), 89 % (bremsstrahlung) and 99.6 % (Coulomb) of the whole
rate is in the last half metre of the pipe model, s = 5.5–6 m, and those particles move
away from the IP.

Pilot of 2026-12-01 (e+ beam, 40 events per sample in each of `up`, `ip`, `dnear`,
3–5.5 m and 5.5–6 m; `$STORE/BIB_derived/test/pilot`): events with at least one hit in
the vertex barrel

| | `up` | `ip` | `dnear` | 3–5.5 m | 5.5–6 m |
|---|---|---|---|---|---|
| Touschek | 7 / 40 | 30 / 40 | 0 / 40 | 0 / 40 | 0 / 40 |
| bremsstrahlung | 8 / 40 | 29 / 40 | 0 / 40 | 0 / 40 | 0 / 40 |
| Coulomb | 24 / 40 | 25 / 40 | 0 / 40 | 0 / 40 | 0 / 40 |

So the hits come from the few per cent of the rate that is lost upstream of the IP or in
the central chamber. A production drawn from the whole sample would put 93–99.9 % of its
events where nothing reaches the vertex detector. Each region is therefore its own
production with its own rate, and the regions are added:

    per BX = Σ_regions  counts_region × (R_region / f_BX) / events_region

Pilot estimate of fired pixels per BX, e+ beam only, no threshold, statistical errors of
40 events per region (order of magnitude only):

| | L3 | L4 |
|---|---|---|
| Touschek | (0.8 ± 0.4) e-4 | (1.9 ± 0.6) e-4 |
| bremsstrahlung | (1.2 ± 0.9) e-3 | (5.7 ± 2.8) e-3 |
| Coulomb | (2.7 ± 1.5) e-5 | (2.1 ± 0.8) e-5 |

These are **one beam** (e+). A bunch crossing sees the losses of both beams, so the
background of the two beams together is the sum of the e+ and the e− productions, about
twice these numbers until the e− productions exist (same rates; the hit pattern is
mirrored in z). For comparison, own-ddsim IPC, which is per crossing of both beams, gives
0.355 (L3) and 0.731 (L4) fired pixels per BX.

Generator statistics limit some regions whatever the number of events: in the Touschek
`ip` region one entry carries 76 % of the rate, and the Coulomb sample as a whole has
about 50 effective entries.

## 5. The production

```
bash $SIM/submit_loss_all.sh              # dry run: writes generator files and .sub files
bash $SIM/submit_loss_all.sh --submit     # submits
```

Plan (defaults of `submit_loss_all.sh`): 3 samples × 2 beams × 4 regions, 200 events per job.

| region | jobs | events per sample and beam |
|---|---|---|
| `up` | 20 | 4,000 |
| `ip` | 20 | 4,000 |
| `dnear` | 10 | 2,000 |
| `dfar` | 100 | 20,000 |

In total 900 jobs and 180,000 events. A job is 6 min of start-up plus 10–30 s per event
(pilot), so 40–110 min; ddsim used up to 6.8 GB, the request is 10 GB. `dfar` gets the
most events because its rate is 20 to 1000 times that of the other regions: the zero seen
in the pilot has to become an upper limit that is small on that scale.

One production alone, or a different size:

```
SAMPLE=brems BEAM=e- REGION=up SMAX=-0.5 NJOBS=20 NPER=200 bash $SIM/submit_loss_condor.sh [--submit]
```

- Generator files are written at the dry run already (seconds) and never rewritten. File
  i uses the random stream (seed, i): a later call with a larger `NJOBS` adds files.
- `OUTDIR/production_config.txt` locks source, beam, region, `NPER` and seed; a call
  with other values for the same directory is refused.
- Resubmitting the same call resumes: finished chunks are skipped.
- Per chunk two ddsim attempts (seeds 42 + job and + 1,000,000) under a 6 h watchdog;
  the outcome is in `ledger/chunk_<first>_<last>.status`.

## 6. Harvest and normalisation

The submit script prints the harvest command of each production with its weight
R_region / f_BX, for example

```
OUTDIR=$STORE/BIB_derived/sim/touschek_eplus_up_LCC_V106p2 PREFIX=chunk \
  TAG=touschek_eplus_up_LCC_V106p2 SAMPLE_WEIGHT=0.001682 SAMPLE_NTOT=1 bash $SIM/harvest_bib.sh
```

The `weighted` line of the harvest is the contribution of that region and beam per BX
(MAPS layers 3 and 4). The total of a source is the sum over the four regions **and the
two beams**; no extra factor 2 is applied anywhere. Weights (lost particles per BX of
one beam, the same for e+ and e−):

| | `up` | `ip` | `dnear` | `dfar` |
|---|---|---|---|---|
| Touschek | 0.001682 | 0.000367 | 0.0008826 | 0.03632 |
| bremsstrahlung | 0.03131 | 0.00588 | 0.00155 | 0.7731 |
| Coulomb | 0.000156 | 3.513e-05 | 1.021e-05 | 0.1841 |

The weight is also in `$STORE/BIB_derived/gen/<name>/generation.log`.

## 7. Sum over regions and beams, all five layers

```
source $REPO/setup_MAPS.sh
bash $REPO/fcc_maps_wrapper_pixesl/analysis/loss_per_layer.sh       # PLOT=0 for numbers only
```

For every source this scans the 8 productions (`hits_per_layer.py scan`, tags
`loss_parts/<name>`), sums them with the weights of the generation logs
(`hits_per_layer.py combine`) and makes the tables and plots of the sum
(`hits_per_layer.py plot`) in `outputs/BIB/hits_per_layer/{touschek,beamgas_brems,beamgas_coulomb}/`.
It counts the finished chunks only, so it can run while jobs are still going.

- `<source>/combine.md`: contribution of every region and beam to each layer (fired
  pixels without threshold and at 1 keV, hits), the sum with its error, the fraction of
  bunch crossings with a vertex-barrel hit, and the 95 % CL upper limit of the productions
  that have no hit in a layer (3.0 × weight / events crossings with a hit, times the mean
  count per hit event of the productions that have hits).
- `loss_parts/<source>_<eplus|eminus>/combine.md`: one beam alone, to compare e+ with e−.
- The sum is a normal tag afterwards. The comparison with SR, IPC and the Z→qq signal
  (`outputs/BIB/hits_per_layer/compare/` and `README.md`, all seven samples, per layer
  without threshold and against threshold) is made with

  ```
  python3 $REPO/fcc_maps_wrapper_pixesl/analysis/hits_per_layer.py compare \
      --tags sr_halo sr_core ipc qq beamgas_brems touschek beamgas_coulomb \
      --sample "LCC V106.2 @ Z; SR one beam, beam losses both beams"
  ```

  Keep this order of the tags: a sample's colour is its position in the list. No z-φ
  sensor maps for the loss sources (too few hits per sensor).
- Thresholds: every scan uses the same ladder, 0 to 3.6 keV (0 to 1000 electrons, the
  sensor range) and then ten more steps from 5 to 100 keV to show where the counts fall
  (`compare/scan_*` = sensor range, `compare/scan_wide_*` = whole ladder; see
  BIB_SR_WALKTHROUGH.md for the files). The loss sources keep 97 % of their fired
  pixels at 3.6 keV, 95 % at 10 keV and 18 % at 100 keV (IPC 10 %, Z→qq 3 %).

Checked on the Touschek pilot: `combine` reproduces the pilot table of §4, and the SR
halo and IPC tables come out unchanged with the extended script.

## 8. Results (2026-12-02)

Fired pixels per BX, whole layer, **both beams**, statistical errors
(`outputs/BIB/hits_per_layer/<source>/combine.md` has every region and beam, hits, and
the per-cm² and per-sensor tables are in `hits_per_layer.md`):

| no threshold | L0 | L1 | L2 | L3 | L4 |
|---|---|---|---|---|---|
| beam-gas bremsstrahlung | 0.2122 ± 0.0061 | 0.2480 ± 0.0084 | 0.2061 ± 0.0078 | (9.11 ± 0.71) e-3 | (8.53 ± 0.63) e-3 |
| Touschek | (1.04 ± 0.04) e-2 | (1.53 ± 0.06) e-2 | (1.32 ± 0.05) e-2 | (5.77 ± 0.42) e-4 | (6.81 ± 0.34) e-4 |
| beam-gas Coulomb | (4.39 ± 0.09) e-3 | (4.64 ± 0.10) e-3 | (3.84 ± 0.09) e-3 | (1.45 ± 0.07) e-4 | (1.27 ± 0.11) e-4 |
| IPC, own ddsim | 26.82 | 8.39 | 5.50 | 0.355 | 0.731 |

| 1 keV (278 e) | L0 | L1 | L2 | L3 | L4 |
|---|---|---|---|---|---|
| beam-gas bremsstrahlung | 0.2091 ± 0.0060 | 0.2439 ± 0.0082 | 0.2017 ± 0.0076 | (7.99 ± 0.68) e-3 | (7.07 ± 0.59) e-3 |
| Touschek | (1.02 ± 0.04) e-2 | (1.51 ± 0.06) e-2 | (1.29 ± 0.05) e-2 | (5.11 ± 0.40) e-4 | (5.53 ± 0.31) e-4 |
| beam-gas Coulomb | (4.32 ± 0.09) e-3 | (4.57 ± 0.10) e-3 | (3.76 ± 0.09) e-3 | (1.28 ± 0.07) e-4 | (1.07 ± 0.10) e-4 |

- The three sources together are 36 (L3) and 78 (L4) times below IPC in the MAPS layers,
  and 25 to 120 times below in L0–L2. Bremsstrahlung is 92 % of the sum, and it is the
  one that scales with the vacuum (pessimistic vacuum here, up to 100 times lower when
  conditioned).
- A bunch crossing has a vertex-barrel hit from bremsstrahlung once in 43 crossings,
  from Touschek once in 986, from Coulomb once in 4,556.
- Where it comes from: `up` (lost upstream of −0.5 m) gives about three quarters or more
  of every layer (half for Touschek in L4), `ip` the rest. `dnear` is below 1 % (2–13 hit events of 2,000). `dfar`, with 87–99.6 %
  of the rate, gave 3 hit events in 120,000: 0–1 per production.
- `dfar` is the statistical limit of the Coulomb number: its weight is so large that the
  95 % CL limit of the productions without a hit (L3 < 1.9e-4, L4 < 7e-5) is comparable to
  the measured sum. For bremsstrahlung and Touschek the limit is below 10 % of the sum.
- Not included, as before: losses beyond ±6 m and on the step at −6 m (§1), photons.

## 9. The two beams differ: quadrupole field of the e+ line, and vertices that miss the wall

One beam alone (`loss_parts/<source>_<eplus|eminus>/combine.md`), fired pixels per BX
without threshold:

| | L0 e+ | L0 e− | L3 e+ | L3 e− | L4 e+ | L4 e− |
|---|---|---|---|---|---|---|
| bremsstrahlung | 0.1152 ± 0.0046 | 0.0971 ± 0.0039 | (5.19 ± 0.55) e-3 | (3.92 ± 0.45) e-3 | (4.32 ± 0.35) e-3 | (4.21 ± 0.53) e-3 |
| Touschek | (5.54 ± 0.28) e-3 | (4.85 ± 0.27) e-3 | (3.37 ± 0.35) e-4 | (2.40 ± 0.24) e-4 | (3.64 ± 0.25) e-4 | (3.17 ± 0.23) e-4 |
| Coulomb | (2.34 ± 0.06) e-3 | (2.05 ± 0.06) e-3 | (7.90 ± 0.50) e-5 | (6.59 ± 0.48) e-5 | (7.16 ± 0.99) e-5 | (5.54 ± 0.38) e-5 |

The e− beam is 12–16 % lower in L0–L2. The e− generator files hold the same entries as
the e+ ones, mirrored (checked), so this is not statistics. The `ip` region agrees
(2,742 against 2,742 hit events for bremsstrahlung); the difference is all in `up`, for
losses inside QC1 (|z| > 2.4 m), e.g. Coulomb at 4–5 m: 739 hit events for e+, 202 for e−.

Two things combine:

1. **The quadrupole fields of the e+ line have the wrong sign in k4geo.**
   `MDI_o1_CADBased_v02/FFQuads_v01.xml` gives the e− arms the gradient −E·K/0.3 and the
   e+ arms +E·K/0.3. An e+ moving towards −z and an e− moving towards +z are focused the
   same way by the same field, so the opposite sign inverts the e+ line: there QC1
   defocuses vertically and QC2 focuses vertically, the reverse of the lattice
   (KQC1 < 0, KQC2 > 0). The e− line is right.
   `python3 fcc_maps_wrapper_pixesl/analysis/check_ffq_field.py` reads the field of the
   four arms from DD4hep and prints this (seconds).
2. **In a field of the right sign, part of the primaries never reach the wall.** The
   vertices are 20 µm inside the vacuum with the momentum of the tracking loss point, and
   vertical losses in a vertically focusing quadrupole graze the wall at well below a
   mrad: the field turns them back before they have covered the 20 µm. In the e− line
   24 % of the Coulomb primaries of `up` travel on through the IP (92 % of those lost at
   3.25–4.6 m), 6 % for bremsstrahlung, 4 % for Touschek. In the inverted e+ line the
   field pushes them into the wall instead, so there they all interact (0.4–3 %
   leftover, the same as in the field-free part).

So neither beam is simulated as intended: the e+ primaries interact where Xsuite lost
them but their showers travel through an inverted QC1, the e− showers see the right
field but some primaries are missing. The sum of §8 lies between the two; taking twice
the e+ numbers would raise it by 6–9 % in L0–L2 and up to 17 % in L3. Both points are
for the authors (FFQuads: A. Ciarma; vertex placement: G. Broggi) and have not been
reported yet. The inverted e+ quadrupoles also act on every other sample simulated with
this MDI model (IPC, SR), where charged particles inside the 27 mm bore of the e+ arms
beyond 2.4 m are affected; not evaluated.
