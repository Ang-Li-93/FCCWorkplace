# Synchrotron-radiation background chain — hands-on walkthrough

How to run the synchrotron-radiation (SR) background through the MAPS/PixESL chain,
the same way as the IPC chain of [BIB_IPC_WALKTHROUGH.md](BIB_IPC_WALKTHROUGH.md).
Everything that is identical to IPC (environment, geometry, converter, condor
conventions, publishing) is only referenced here; read the IPC walkthrough first.
Commands were checked on SDCC on 2026-11-05 on single files. The track-B productions
(§6) ran on 2026-11-06 to 08 and are complete: halo 1,083 chunks, core 3,260 chunks, no
failures; results and numbers in [BIB_STUDIES.md](BIB_STUDIES.md) §12. Track A for SR
(mirror and conversion of the central samples, §4-5) has not been run.

```
REPO=/gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace
STORE=/gpfs/mnt/gpfs01/usfcc/MAPS_storage
```

## 0. How SR differs from IPC

SR photons are radiated by the beam in the last bending magnets and final-focus
quadrupoles upstream of the IP. The generator files (G. Nigrelli / J. Eysermans,
LCC V106.2, Z pole) start every photon at **z = −2.4 m**, inside the pipe (r < 18 mm),
flying towards the IP; energies are 2 keV to ~100 keV (core) and 2 keV to ~2 MeV
(halo). Most are absorbed in the masks and the pipe; what reaches the vertex detector
is X-rays, so the hits are photo-electrons of a few keV released in the silicon.

| | IPC | SR |
|---|---|---|
| file format | GuineaPig `.pairs` | HEPEvt long `.hepevt` (`ISTHEP IDHEP JMO1 JMO2 JDA1 JDA2 px py pz E m x y z t`, GeV / mm) |
| one file is | one bunch crossing | **one event = a sub-sample of one beam**: 200,000 macro-particles, their photons |
| particles | e+e− pairs, ~1,200 | photons only, ~2,500 (core) / ~57,000 (halo) |
| normalisation | count per file | **per-file weight** from the ReadMe, see §7 |
| crossing-angle boost | 0.015 | **0.015** (ReadMe: "the +15 mrad transformation must be applied"; the central files carry `crossingAngleBoost = 0.015`) |
| vertex reset | 2026 files: none | none (positions are real) |
| time of the primaries | 0 at the IP | −8 ns at z = −2.4 m (HEPEvt `t` in mm/c, converted by ddsim), so hits land at t ≈ 0 like IPC |

Two components, both needed:

| component | model | charge | files | photons / file | weight (all files) |
|---|---|---|---|---|---|
| **core** | matched 6-D Gaussian (εx 0.7 nm, εy 2.6 pm, σδ 0.1 %) | 99 % | 65,184 (32 GB) | 2,320–2,620, median 2,480 | **15.34** |
| **halo** | weighted exponential tail, 5-min lifetime | 1 % | 21,644 on disk, 21,641 in the ReadMe (201 GB) | 42k–73k, median 56k | **0.47** |

Weight = real electrons per macro-particle (2.02e11 × 0.99 / (65,184 × 200,000) = 15.3).
Generation cuts: E > 2 keV, r < 18 mm at z = −2.4 m, r > 9 mm at z = +8.4 m.
The ids in `output_<id>.hepevt` are random labels; core, halo and IPC ids overlap by
chance and do not denote the same crossing.

Data flow (same two tracks as IPC):

```
STORE/BIB/LCC/V106.2/SR/{core,halo}/output_<id>.hepevt          read-only mirror of EOS
      |  (track B)  NPER files concatenated -> ONE ddsim run of NPER events        ~9 min core / ~17 min halo per 20 files
      v
chunk_<first>_<last>.edm4hep.root (+ .ids)            run_sr_chunk.sh
      |             convert (BX = event index) -> BX remapped to the file id
      v
chunk_<first>_<last>{.csv,_extended.csv,.metadata.json,.ids}
      |             PREFIX=chunk harvest_bib.sh  ->  outputs/BIB/pixesl_<tag>.csv   (BX column = generator file id)
      v
analysis/sr_rates.py --weight --ntot --nfiles        hits/BX, fired px/BX, per cm2, per layer

STORE/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD/SR_{core,halo}_LCC_V106p2/output_<id>.root   central sim (not mirrored, §4)
      |  (track A)  run_central_convert.sh --mode resegment, 50 files per job          ~65 s per file
```

The central ALLEGRO mdi_v2 simulation of these files exists on eospublic (J. Eysermans,
June/July 2026), same configuration as the central IPC files (FTFP_BERT_EMZ, 0.05 mm
range cut, low-energy EM commands, **1 keV per-step tracker filter**, keepAllParticles
False, boost 0.015, `ALLEGRO_o1_v03_CAD.xml`; read from the `runs` tree on 2026-11-05):

| sample on EOS | files | size | missing vs generator |
|---|---|---|---|
| `SR_core_LCC_V106p2` | 65,056 × ~270 kB | 17.6 GB | 128 |
| `SR_halo_LCC_V106p2` | 21,475 × ~4.8 MB | 102 GB | 169 |

`/eos/experiment/fcc/ee/simulation/key4hep_2026_04_08/91GeV/ALLEGRO_o1_v03_mdi_v2_CAD/sim/`
(the `.sys.v#.` entries in a listing are EOS version stubs, skip them). The GHC V23 SR
files (six single huge `.hepevt`, superseded lattice) are not used.

## 1. Environment

Exactly as IPC §1: `cd $REPO && source setup_MAPS.sh`. The DD4hep 1.36 of the pinned
stack reads `.hepevt` natively (`Geant4EventReaderHepEvtLong`, selected by the extension).

## 2. Look at the input

```bash
P=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/LCC/V106.2/SR
cat $P/ReadMe.md                      # components, cuts, WEIGHTS - read it
ls $P/core | wc -l; ls $P/halo | wc -l
head -3 $P/core/output_100004.hepevt   # "2533" = photons in this event, then one photon per line
awk 'NR>1{print $2, int($14)}' $P/core/output_100004.hepevt | sort | uniq -c   # all pdg 22, all z = -2400 mm
```

Columns 7–10 are px, py, pz, E in GeV (1e-6 = 1 keV), 12–15 are x, y, z, t in mm.
`t = −2400` is the time in mm/c (−8.0 ns), which ddsim converts correctly (checked
on the central files: primaries at −8.0 ns).

## 3. Track B by hand

One file, exactly the IPC command with the `.hepevt` path (the steering's boost of
0.015 is right for SR, do not override it):

```bash
cd /gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace && source setup_MAPS.sh
ID=100047; COMP=halo
OUT=/gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace/outputs/BIB/hands_on_sr; mkdir -p $OUT
BIB_SEED=$((42+ID)) ddsim \
   --steeringFile fcc_maps_wrapper_pixesl/simulation/maps_bib_steer.py \
   --compactFile  k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml \
   --inputFiles   /gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/LCC/V106.2/SR/$COMP/output_${ID}.hepevt \
   --numberOfEvents -1 \
   --outputFile   $OUT/${COMP}_${ID}.edm4hep.root  2>&1 | tee $OUT/ddsim_${COMP}_${ID}.log
python3 fcc_maps_wrapper_pixesl/simulation/check_sim_output.py $OUT/${COMP}_${ID}.edm4hep.root
```

Checked 2026-11-05: core 100004 took 331 s and made **no hit in any tracker** (the
central file has none either); halo 100047 took 352 s, 25 vertex-barrel SimHits of
which 7 on L4 and 0 on L3 (central: 17 SimHits ≥ 1 keV, 2 on L4). A single file says
only that the chain runs; the rates come from tens of thousands of files.

**Where the time goes.** ddsim prints `StartUp Time: 83 s, Processing and Init: 230 s`
for 2,500 photons and 251 s for 49,500: about 225 s is physics-table / field-map
initialisation that every run pays, the photons themselves cost ~3–5 s (core) and
~25 s (halo) per file. One file per run would waste 98 % of the CPU, so the
production concatenates NPER files into one multi-event HEPEvt file (the format is
simply a sequence of `<n>` + n particle lines):

```bash
G=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/LCC/V106.2/SR/core
cat $G/output_100004.hepevt $G/output_100017.hepevt $G/output_100034.hepevt > $OUT/chunk3.hepevt
BIB_SEED=4242 ddsim --steeringFile fcc_maps_wrapper_pixesl/simulation/maps_bib_steer.py \
   --compactFile k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml \
   --inputFiles $OUT/chunk3.hepevt --numberOfEvents -1 --outputFile $OUT/chunk3.edm4hep.root
```

Checked 2026-11-05: 3 events with 2533 / 2462 / 2413 primaries, 331 s in total, i.e.
the same as one file. Do **not** pass several files as `--inputFiles a b c`: ddsim
overlays them into the *same* event (that is its pile-up mechanism).

Conversion of a multi-event file: `--bx-offset 0` gives BX = event index 0, 1, 2;
`run_sr_chunk.sh` then rewrites the BX column with the file ids of the chunk (kept in a
`.ids` sidecar) so that the merged CSV carries the generator file id, like the IPC CSVs
carry the crossing id:

```bash
python3 fcc_maps_wrapper_pixesl/conversion/convert_simhits_to_pixesl.py \
   --input $OUT/chunk3.edm4hep.root --output $OUT/chunk3.csv --mode decode_cellid \
   --compact k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml \
   --geometry fcc_maps_wrapper_pixesl/conversion/geometry_config.yaml \
   --collections fcc_maps_wrapper_pixesl/conversion/collections_config.yaml \
   --allow-empty --col-offset 465 --row-offset 495 --bx-offset 0
```

## 4. Track A by hand: one central file

Fetch one file (the Kerberos ticket `lia@CERN.CH` is needed, `kinit lia@CERN.CH`) and
convert it exactly like a central IPC file (`resegment`, because the central readout
is the stock 50 × 150 µm pitch):

```bash
S=root://eospublic.cern.ch//eos/experiment/fcc/ee/simulation/key4hep_2026_04_08/91GeV/ALLEGRO_o1_v03_mdi_v2_CAD/sim
xrdcp -f $S/SR_halo_LCC_V106p2/output_100047.root $OUT/central_halo_100047.root
python3 fcc_maps_wrapper_pixesl/simulation/check_sim_output.py $OUT/central_halo_100047.root
python3 fcc_maps_wrapper_pixesl/conversion/convert_simhits_to_pixesl.py \
   --input $OUT/central_halo_100047.root --output $OUT/central_halo_100047.csv --mode resegment \
   --compact k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml \
   --geometry fcc_maps_wrapper_pixesl/conversion/geometry_config.yaml \
   --collections fcc_maps_wrapper_pixesl/conversion/collections_config.yaml \
   --allow-empty --col-offset 465 --row-offset 495 --bx-offset 100047
cat $OUT/central_halo_100047_extended.csv
podio-dump -c runs $OUT/central_halo_100047.root | head -60    # the stored ddsim configuration
```

Checked 2026-11-05: 65 s, 2 rows, both L4 (module 517, sensor 3, z = −98 mm, 1.4 ns).

To mirror the whole central samples to gpfs (reads EOS once, 12 parallel streams,
resumable, size-verified; the IPC mirror of July 2026 was the same job hard-wired to
IPC):

```bash
kinit lia@CERN.CH
bash fcc_maps_wrapper_pixesl/simulation/mirror_central_sample.sh SR_core_LCC_V106p2 --condor          # dry run: writes the .sub
bash fcc_maps_wrapper_pixesl/simulation/mirror_central_sample.sh SR_core_LCC_V106p2 --condor --submit  # ~18 GB
bash fcc_maps_wrapper_pixesl/simulation/mirror_central_sample.sh SR_halo_LCC_V106p2 --condor --submit  # ~102 GB, a few hours
tail -f /gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_central/mirror_work_SR_halo_LCC_V106p2/mirror_SR_halo_LCC_V106p2.out
```

Destination `$STORE/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD/<SAMPLE>/`, made read-only
on completion; the listing, failure lists and condor logs are in
`$STORE/BIB_central/mirror_work_<SAMPLE>/`. Re-running the same command resumes.
Without `--condor` the script copies in the current shell (`MIRROR_MAX=5` for a test).

## 5. Track A at scale: central conversion campaign

`submit_central_convert.sh` is the scripted form of the hand-written
`convert_central.sub` of the IPC campaign (same runner `run_central_convert.sh`, same
guards as `submit_bib_condor.sh`: timestamped id list, dry run by default, refuses to
resubmit while jobs of this OUTDIR are queued, per-file resume):

```bash
cd /gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace && source setup_MAPS.sh
export SRCDIR=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD/SR_halo_LCC_V106p2
export OUTDIR=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_derived/convert/SR_halo_LCC_V106p2_central
bash fcc_maps_wrapper_pixesl/simulation/submit_central_convert.sh                 # dry run
NBXTOTAL=100 NBX=50 bash fcc_maps_wrapper_pixesl/simulation/submit_central_convert.sh --submit   # canary, 2 jobs
NBX=50 bash fcc_maps_wrapper_pixesl/simulation/submit_central_convert.sh --submit                # all: 430 jobs
OUTDIR=$OUTDIR TAG=sr_halo_LCC_V106p2_central SAMPLE_WEIGHT=0.47 SAMPLE_NTOT=21641 \
   bash fcc_maps_wrapper_pixesl/simulation/harvest_bib.sh
```

Cost: the converter loads the geometry per file (~65 s), so halo = 21,475 × 65 s ≈
390 CPU-h (430 jobs of ~55 min) and core = 65,056 × 65 s ≈ 1,175 CPU-h (1,302 jobs).
A multi-file converter mode (load the geometry once per job) would cut this 50×; it
has not been written. With both components the per-file cost of track A is higher than
track B, because track B amortises its start-up over a chunk.

## 6. Track B at scale: chunked ddsim production

```bash
cd /gpfs/mnt/gpfs01/usfcc/ali3/FCCWorkplace && source setup_MAPS.sh
export SRCDIR=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/LCC/V106.2/SR/halo
export OUTDIR=/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_derived/sim/SR_halo_LCC_V106p2
export COMPACT=$PWD/k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml
bash fcc_maps_wrapper_pixesl/simulation/submit_sr_condor.sh                  # dry run: condor/idlist_<stamp>.txt + maps_sr_<stamp>.sub
NFILES=40 NPER=20 bash fcc_maps_wrapper_pixesl/simulation/submit_sr_condor.sh --submit   # canary, 2 jobs
condor_q; tail -f $OUTDIR/condor/logs/job_*_0.err
NPER=20 bash fcc_maps_wrapper_pixesl/simulation/submit_sr_condor.sh --submit            # all: 1,083 jobs (halo) / 3,260 (core)
OUTDIR=$OUTDIR PREFIX=chunk TAG=sr_halo_LCC_V106p2 SAMPLE_WEIGHT=0.47 SAMPLE_NTOT=21641 \
   bash fcc_maps_wrapper_pixesl/simulation/harvest_bib.sh
cat $OUTDIR/ledger/*.status | awk '{print $1}' | sort | uniq -c
```

What the scripts do (`run_sr_chunk.sh PROC NPER IDLIST COMPACT STEERING SRCDIR OUTDIR`):

- job = NPER consecutive ids of the list; output name `chunk_<first>_<last>`;
  the files are concatenated in scratch (line count checked), simulated in one ddsim
  run under a walltime watchdog (`BIB_DDSIM_TIMEOUT`, default 3,600 s) with two
  deterministic seeds (42 + first id, then + 1,000,000), the event count is checked
  against NPER, the CSV BX column is rewritten to the file ids, all outputs are
  finalised atomically with the strict CSV last; ledger
  `OUTDIR/ledger/chunk_<f>_<l>.status` = `ok-seed1 | ok-seed2 | failed-timeout | failed-crash | failed-nevents | failed-input`;
- `OUTDIR/production_config.txt` locks SRCDIR and NPER: a different partition of the
  same files would double count, so the submit script refuses it (use another OUTDIR);
- `harvest_bib.sh` with `PREFIX=chunk` merges the chunk CSVs, derives the files done
  from the `.ids` sidecars, checks coverage against the newest id list, tallies the
  ledger and, with `SAMPLE_WEIGHT`/`SAMPLE_NTOT`, prints the per-BX numbers;
- variants (radius/pitch) exactly as IPC §7: `COMPACT=..._<tag>.xml` plus
  `JOB_ENV="BIB_CONV_MODE=resegment BIB_GEOMCFG=... BIB_COLOFF=372 BIB_ROWOFF=396"`.

Budget with NPER = 20: core ≈ 83 + 225 + 20 × 4 s + 70 s conversion ≈ 8 min per job,
3,260 jobs ≈ 430 CPU-h; halo ≈ 83 + 225 + 20 × 25 + 70 ≈ 15 min, 1,083 jobs ≈ 270 CPU-h.
Memory 8 GB, disk 4 GB per job (20 halo files are 200 MB of text).

As run (2026-11-06, condor clusters 603 halo / 604 core, NPER = 20): all 1,083 halo and
3,260 core chunks finished, 5 and 24 of them on the second seed, none failed; median job
time 17 min (halo) and 9 min (core), 95 GB and 12 GB of sim ROOT in
`$STORE/BIB_derived/sim/SR_{halo,core}_LCC_V106p2/`. Merged CSVs:
`outputs/BIB/pixesl_sr_{halo,core}_LCC_V106p2{,_extended}.csv`.

## 7. Normalisation: from files to "per bunch crossing"

The ReadMe defines the weights for a run over **all** files; for n of ntot files:

```
hits per BX (one beam)  =  Σ hits over the n files  ×  W  ×  ntot / n
       core: W = 15.34, ntot = 65,184        halo: W = 0.47, ntot = 21,641
```

Use the generator totals as ntot even for track A (the central set is 128 / 169 files
short; those files are simply "not processed"). `analysis/sr_rates.py` does the
arithmetic per layer, with the Poisson error on the raw counts scaled the same way:

```bash
python3 fcc_maps_wrapper_pixesl/analysis/sr_rates.py outputs/BIB/pixesl_sr_halo_LCC_V106p2_extended.csv \
        --weight 0.47 --ntot 21641 --nfiles <files processed incl. empty ones, from the harvest line> \
        [--qin-min 278] [--bx-rate-mhz 37.04] [--beams 2]
```

Quote raw rows and fired pixels (`px`, deduplicated per file/sensor/pixel). Track B rows are
`edep0` (every deposit), the central files are `≥ 1 keV per step`: compare with
`--qin-min 278`. The per-cm² column of `sr_rates.py` divides by the cylinder area 2πr·2L of
the layer (2,662.8 cm² for L3, 12,904.4 cm² for L4, from `geometry_config.yaml`); the per-layer
tool of §7.1 divides by the sensitive silicon (2,710.5 / 12,020.7 cm²), which is the area to
quote (`BIB_STUDIES.md` §9). The two differ by 2% on L3 and 7% on L4.

Things that are **not** settled and should be asked of the sample authors
(G. Nigrelli, J. Eysermans) before quoting a number:

1. the files describe **one beam** (all photons start at z = −2.4 m and fly to +z); a
   bunch crossing has two. If the detector were symmetric under the rotation that maps
   beam 1 onto beam 2 the answer is `--beams 2`, but the MDI is not exactly symmetric
   and the official plots may quote one beam;
2. whether the official ALLEGRO SR numbers apply these weights and sum core + halo.

**PixESL stream.** For IPC the CSV is already a per-BX stream. For SR it is not: one
real crossing corresponds to W × ntot files, i.e. the *whole* core sample is 1/15 of a
crossing. Independent per-BX realisations therefore cannot be cut from the sample; a
stream has to be synthesised by resampling the hit pool (per pseudo-BX draw
Poisson(W × ntot / n × N_pool) hits with replacement, with their pixel, time and
charge). Nothing is implemented for this yet; decide once the rates are known.

### 7.1 The per-layer plots (bib-studies "hits per layer") for SR

`drawhits.py` runs on the SR sim files (`-e 20`, one event per generator file), but it needs 16 s per
chunk (5 h for the halo production) and its histograms are averages per event, not per bunch crossing.
`analysis/hits_per_layer.py` counts the same two quantities for the five vertex-barrel layers
(SimTrackerHits, and distinct cellIDs per event = fired pixels) with uproot, applies the weight of this
section and draws them in the layout of the labelled IPC plots. Checked against `drawhits.py` on
`chunk_100047_101110` (identical counts) and against the harvest on L3/L4 (identical rows and pixels).

```bash
SIM=$STORE/BIB_derived/sim;  H=fcc_maps_wrapper_pixesl/analysis/hits_per_layer.py
python3 $H scan $SIM/SR_halo_LCC_V106p2/sim --tag sr_halo      # once per production; 8 min with 6 workers
python3 $H scan $SIM/SR_core_LCC_V106p2/sim --tag sr_core
python3 $H scan $SIM/IPC_LCC_V106p2/sim     --tag ipc
python3 $H plot --tag sr_halo --weight 0.47  --ntot 21641 --short "SR halo" --subtitle "LCC V106.2 @ Z, one beam" --label "SR halo @ Z, LCC V106.2, own ddsim, one beam"
python3 $H plot --tag sr_core --weight 15.34 --ntot 65184 --short "SR core" --subtitle "LCC V106.2 @ Z, one beam" --label "SR core @ Z, LCC V106.2, own ddsim, one beam"
python3 $H plot --tag ipc --short "IPC" --subtitle "LCC V106.2 @ Z" --label "IPC @ Z, LCC V106.2, own ddsim"
python3 $H scan $STORE/generation/edm4hep/winter2023/wzp6_ee_qq_ecm91p2 --tag qq      # physics signal (see below)
python3 $H plot --tag qq --events-per-bx 1.15e-3 --short "Z→qq" --subtitle "ee→qq at 91.2 GeV, background settings" \
        --label "ee→qq at 91.2 GeV, own ddsim with the background settings (maps_signal_bibcfg_steer.py, BIB_v2 beam pipe)"
python3 $H compare --tags sr_halo sr_core ipc qq                # all on one log axis, threshold scans, + README.md
                                                                # (with the beam-loss sources: BIB_LOSSES_WALKTHROUGH.md, section 7)
python3 $H sensors $SIM/SR_halo_LCC_V106p2/sim                 # once: mean hit position of every sensor (12 min)
python3 $H map --tag sr_halo --subtitle "LCC V106.2 @ Z, one beam"   # z-phi map of the sensors, relative to the layer average
python3 $H map --tag ipc --subtitle "LCC V106.2 @ Z"                 # (the core sample has too few hits for a map)
```

Output in `outputs/BIB/hits_per_layer/` (`.png` and `.pdf`, transparent background):
- `<tag>/h_avg_hits_x_layer`, `<tag>/h_avg_firing_cells_x_layer`: hits and fired pixels per BX per layer (the bib-studies plots);
- `<tag>/h_hits_per_BX_per_cm2_x_layer`, `<tag>/h_fired_pixels_per_BX_per_cm2_x_layer`: per BX per cm², with the layer average, the
  10-90% range of the sensors (shaded where the 10% sensor is above zero) and the hottest sensor (always; its raw count
  is printed, or the marker hollow in the comparison, below 20 raw counts, where it is counting noise);
- `<tag>/h_avg_{hits,firing_cells}_x_layer_thresholds`: the per-layer counts for several thresholds in one figure
  (`plot --plot-thresholds`); `<tag>/hits_per_layer.{md,csv}`: all numbers (the tables also give the `--thr-kev` threshold);
- `compare/<quantity>`: all samples on one log axis, no threshold (quantities `hits_per_layer`, `fired_pixels_per_layer`,
  `hits_per_BX_per_cm2`, `fired_pixels_per_BX_per_cm2`). One plot per quantity is enough: thresholds up to 1000 electrons
  change the counts by less than 3 %, except SR, which loses one third at the first step (50 electrons) and is flat
  after it. `compare --plot-thresholds 0 0.36 1 1.8` gives one file per threshold (`<quantity>_thr<n>_<threshold>`) and
  the overlays `compare/thresholds_*` if they are wanted.
- `compare/scan_*`: counts against threshold over the sensor range of the ladder (0, 50, 100, 150, 200, 278, 400, 500,
  700, 1000 electrons = 0 to 3.6 keV), one panel per layer, per layer and per cm², absolute and relative to the
  no-threshold value; `README.md`: all tables.
- The scan ladder goes on above the sensor range, 5, 7, 10, 15, 20, 30, 40, 50, 70, 100 keV, only to show where the counts
  fall (`scan --thresholds-kev` changes the ladder): `compare/scan_wide_*` has the whole ladder on a keV axis (linear below
  0.1 keV, log above; a dotted drop to a triangle on the axis marks the first threshold at which a sample has no count
  left). Fired pixels left, five layers summed, at 10 keV / 100 keV:
  SR halo 47 % / 0.5 %, SR core 52 % / 0.2 %, IPC 95 % / 10 %, Z→qq 95 % / 3 %, beam-gas and Touschek 95 % / 18 %.
  Up to 10 keV only SR moves; above, the Z→qq signal falls faster than IPC and the beam losses, because the deposit in
  a fired pixel is typically 10-35 keV. So a threshold up there removes SR but costs signal more than it costs the
  other backgrounds.
- `<tag>/map_fired_pixels_per_BX_per_cm2`: each sensor in z and φ, coloured by its rate relative to the layer average.
A hit passes a threshold on its own eDep, a pixel on the energy summed over its hits in the event.
A physics sample (`--events-per-bx`) is plotted per event in its own folder; in the comparison it appears twice, solid =
one event, dashed = average per bunch crossing (× events per BX = L σ / f_BX; 1.15e-3 for L = 1.4e36 cm⁻²s⁻¹, σ(ee→qq) =
30.44 nb from the WHIZARD run, 37.04 MHz, i.e. one hadronic Z every 870 crossings = 23.5 µs — the luminosity of
LCC V106.2 is an assumption to confirm; the legend of the dashed curve states the crossings per event). The Z→qq sample is
produced with `submit_ddsim_condor.sh` (COMPACT = BIB_v2.xml, STEERING = `maps_signal_bibcfg_steer.py`, NEVENTS=10000
NPER=100; README in the output folder); the June-2026 production with the physics steering was deleted on 2026-11-09.
Plot title = `--short` + quantity, grey line = `--subtitle` + threshold, bin labels to two decimals; `--label` is the
full sample description used in the tables. The scan reads whole files: 8 / 5 / 20 min (halo / core / IPC) when the
files are cold, 3 / 6 / 20 min afterwards.
The numbers and what they mean are in `BIB_STUDIES.md` §12.3.

### 7.2 Publishing the per-layer results (2026-11-10)

`analysis/stage_bib_lcc.py` assembles the site tree `FCC/MAPS/BIB_LCC/{SR_Halo,SR_Core,IPC,qq,compare}` (plots, tables,
scan data and the PixESL CSV of each sample, a README per folder) in `outputs/BIB/BIB_LCC_site/`;
`analysis/publish_bib_lcc.sh` empties the remote tree, uploads it and refreshes the index pages, this walkthrough and
`BIB_STUDIES.md` (needs `kinit lia@CERN.CH`). `outputs/BIB/README_share_BIB_LCC.md` and `README_share_SR_LCC.md` are the
index texts. Published at https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/.

## 8. Checked so far (2026-11-05)

| step | result |
|---|---|
| `.hepevt` through our ddsim (`MAPS_o1_v01_BIB_v2.xml`, `maps_bib_steer.py`) | core 100004: 331 s, 0 tracker hits; halo 100047: 352 s, 7 L4 hits (central 2) |
| 3 concatenated core files in one run | 3 events, 331 s |
| central halo file through the converter (`resegment`) | 65 s, 2 L4 rows |
| `mirror_central_sample.sh` (run mode, `MIRROR_MAX=2`; condor dry run) | 2 files copied, sizes verified |
| `submit_central_convert.sh` dry run, `run_central_convert.sh` on 2 central files, weighted harvest, `sr_rates.py` | 0 + 2 rows, harvest and rate table print the weighted numbers |
| `submit_sr_condor.sh` dry run, partition-lock refusal, `run_sr_chunk.sh` on a 2-file core chunk, `PREFIX=chunk` harvest | 398 s (83 s + 230 s ddsim, ~70 s conversion), ledger `ok-seed1`, `.ids` sidecar, 0 hits (header-only CSV), coverage 2 of 4 listed |

## 9. Publishing

As IPC §10. The share folder `FCC/MAPS/BIB_SR_LCC/` holds the index page and this walkthrough
(`walkthrough/`, with `BIB_STUDIES.md`); the results of all samples (merged CSVs, tables, plots) are in
`FCC/MAPS/BIB_LCC/`, staged and uploaded as described in §7.2. Sample label: "LCC V106.2 SR core + halo,
mdi_v2, weights W_core = 15.34 / W_halo = 0.47, one beam".
