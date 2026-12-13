#!/usr/bin/env bash
#
# run_loss_chunk.sh  -  one SELF-CONTAINED HTCondor job: one edm4hep generator
#                       file of single-beam losses (beam-gas, Touschek; made by
#                       xsuite_to_edm4hep.py, one lost e+/e- per event) through
#                       ONE ddsim run + PixESL conversion.
#
#   run_loss_chunk.sh PROC NPER GENDIR GENTAG COMPACT STEERING OUTDIR
#
#   PROC      condor $(Process): this job reads GENDIR/GENTAG_<PROC, 4 digits>.root
#   NPER      events in that file (checked); the job covers the global event
#             ids [PROC*NPER, PROC*NPER + NPER)
#   OUTDIR    writes OUTDIR/sim/chunk_<first>_<last>.edm4hep.root and
#             OUTDIR/csv/chunk_<first>_<last>{.csv,_extended.csv,.metadata.json,.ids}
#
# The BX column of the CSV is the GLOBAL EVENT ID, not a bunch crossing: one
# event is one lost particle and stands for bxPerEvent crossings (metadata of
# the generator file). Per-BX numbers = counts x (R / f_BX) / events, which is
# what harvest_bib.sh prints with PREFIX=chunk SAMPLE_WEIGHT=<R/f_BX> SAMPLE_NTOT=1.
#
# Differences to run_sr_chunk.sh: the input is already one multi-event file
# (nothing to concatenate), the edm4hep reader of ddsim needs the exact event
# count and the collection name, and the particles are already in the k4geo
# frame, so the crossing-angle boost of the steering file (0.015, right for
# IPC and SR) is switched OFF on the command line.
#
# Per chunk: event count of the generator file checked -> ddsim under a
# walltime watchdog with 2 deterministic seeds (BIB_SEED = 42 + PROC
# [+1,000,000]) -> event count of the output checked -> convert with
# --bx-offset <first> -> atomic finalize (csv LAST = done marker); the ddsim
# outcome goes to the ledger OUTDIR/ledger/chunk_<f>_<l>.status.
# Same conventions as the other runners: BIB_-prefixed variables
# (setup_MAPS.sh clobbers generic names), `set --` before sourcing, no
# set -e/-u (ddsim crashes).

BIB_PROC="$1"
BIB_NPER="$2"
BIB_GENDIR="$3"
BIB_GENTAG="$4"
BIB_COMPACT="$5"
BIB_STEER="$6"
BIB_OUT="$7"

BIB_SEED_BASE=42
BIB_DDSIM_TIMEOUT="${BIB_DDSIM_TIMEOUT:-21600}"
BIB_COLOFF="${BIB_COLOFF:-465}"
BIB_ROWOFF="${BIB_ROWOFF:-495}"
BIB_CONV_MODE="${BIB_CONV_MODE:-decode_cellid}"
BIB_MCCOLL="${BIB_MCCOLL:-MCParticles}"

BIB_REPO_ROOT="$( cd "$( dirname "${BASH_SOURCE[0]}" )/../.." >/dev/null 2>&1 && pwd )"
BIB_CONVERTER="${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/convert_simhits_to_pixesl.py"
BIB_GEOMCFG="${BIB_GEOMCFG:-${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/geometry_config.yaml}"
BIB_SCRATCH="${_CONDOR_SCRATCH_DIR:-$(mktemp -d)}/loss_${BIB_PROC}"

echo "[loss $BIB_PROC] host=$(hostname)  nper=$BIB_NPER  scratch=$BIB_SCRATCH"
echo "[loss $BIB_PROC] compact=$(basename "$BIB_COMPACT")  conv_mode=$BIB_CONV_MODE  geomcfg=$(basename "$BIB_GEOMCFG")  coloff=$BIB_COLOFF rowoff=$BIB_ROWOFF"
mkdir -p "$BIB_OUT/sim" "$BIB_OUT/csv" "$BIB_OUT/ledger" "$BIB_SCRATCH"

set --
# shellcheck source=/dev/null
source "${BIB_REPO_ROOT}/setup_MAPS.sh" >/dev/null 2>&1
command -v ddsim >/dev/null 2>&1 || { echo "[loss $BIB_PROC] ERROR: ddsim not found" >&2; exit 1; }
[ -f "$BIB_COMPACT" ]   || { echo "[loss $BIB_PROC] ERROR: missing compact $BIB_COMPACT" >&2; exit 1; }
[ -f "$BIB_CONVERTER" ] || { echo "[loss $BIB_PROC] ERROR: missing converter $BIB_CONVERTER" >&2; exit 1; }

bib_gen="${BIB_GENDIR}/${BIB_GENTAG}_$(printf '%04d' "$BIB_PROC").root"
bib_first=$(( BIB_PROC * BIB_NPER )); bib_last=$(( bib_first + BIB_NPER - 1 ))
bib_name="chunk_${bib_first}_${bib_last}"
bib_simout="${BIB_OUT}/sim/${bib_name}.edm4hep.root"
bib_csvout="${BIB_OUT}/csv/${bib_name}.csv"
bib_ids="${BIB_SCRATCH}/${bib_name}.ids"
seq "$bib_first" "$bib_last" > "$bib_ids"

bib_count() { python3 -c "import uproot,sys; print(uproot.open(sys.argv[1])['events'].num_entries)" "$1" 2>/dev/null; }
bib_finalize() {
    bib_fin_tmp="$(dirname "$2")/.$(basename "$2").tmp.$$"
    cp "$1" "$bib_fin_tmp" && mv "$bib_fin_tmp" "$2"
}
bib_ledger() {   # outcome rc seeds
    echo "$1 rc=$2 seeds=$3 n=$BIB_NPER $(date -u +%FT%TZ)" > "${BIB_OUT}/ledger/.${bib_name}.status.tmp.$$" \
        && mv "${BIB_OUT}/ledger/.${bib_name}.status.tmp.$$" "${BIB_OUT}/ledger/${bib_name}.status"
}

if [ -s "$bib_simout" ] && [ -s "$bib_csvout" ]; then
    echo "[loss $BIB_PROC] $bib_name already done, skipping"; exit 0
fi

bib_seeds="$((BIB_SEED_BASE + BIB_PROC)),$((BIB_SEED_BASE + BIB_PROC + 1000000))"
if [ ! -s "$bib_simout" ]; then
    # ---- 1) the generator file --------------------------------------------
    if [ ! -s "$bib_gen" ]; then
        echo "[loss $BIB_PROC] ERROR: missing input $bib_gen" >&2; bib_ledger failed-input 1 -; exit 1
    fi
    bib_ngen=$(bib_count "$bib_gen")
    if [ "$bib_ngen" != "$BIB_NPER" ]; then
        echo "[loss $BIB_PROC] ERROR: $bib_gen holds '$bib_ngen' events, expected $BIB_NPER" >&2
        bib_ledger failed-input 1 -; exit 1
    fi
    echo "[loss $BIB_PROC] $bib_name: $(basename "$bib_gen"), $bib_ngen events"

    # ---- 2) ddsim: one run, NPER events, no boost, watchdog + 2 seeds -----
    bib_tmproot="${BIB_SCRATCH}/${bib_name}.edm4hep.root"
    bib_rc=1; bib_outcome="failed-crash"
    for bib_try in 0 1; do
        bib_seed=$(( BIB_SEED_BASE + BIB_PROC + bib_try * 1000000 ))
        echo "[loss $BIB_PROC] $bib_name: ddsim (seed $bib_seed, attempt $((bib_try+1)), timeout ${BIB_DDSIM_TIMEOUT}s) ..."
        BIB_SEED=$bib_seed \
        timeout -k 60 "$BIB_DDSIM_TIMEOUT" \
        ddsim --steeringFile "$BIB_STEER" \
              --compactFile  "$BIB_COMPACT" \
              --inputFiles   "$bib_gen" \
              --edm4hep.mcParticleCollectionName "$BIB_MCCOLL" \
              --crossingAngleBoost 0 \
              --numberOfEvents "$BIB_NPER" \
              --outputFile   "$bib_tmproot"
        bib_rc=$?
        if [ $bib_rc -eq 0 ] && [ -s "$bib_tmproot" ]; then
            bib_nev=$(bib_count "$bib_tmproot")
            if [ "$bib_nev" = "$BIB_NPER" ]; then bib_outcome="ok-seed$((bib_try+1))"; break; fi
            echo "[loss $BIB_PROC] WARN: $bib_nev events in output, expected $BIB_NPER" >&2
            bib_rc=99; bib_outcome="failed-nevents"
        elif [ $bib_rc -eq 124 ] || [ $bib_rc -eq 137 ]; then
            bib_outcome="failed-timeout"
        else
            bib_outcome="failed-crash"
        fi
        echo "[loss $BIB_PROC] WARN: ddsim attempt $((bib_try+1)) for $bib_name: $bib_outcome (rc=$bib_rc)" >&2
        rm -f "$bib_tmproot"
    done
    bib_ledger "$bib_outcome" "$bib_rc" "$bib_seeds"
    if [ "$bib_rc" -ne 0 ]; then
        echo "[loss $BIB_PROC] ERROR: ddsim failed for $bib_name ($bib_outcome)" >&2; rm -f "$bib_tmproot"; exit 1
    fi
    bib_finalize "$bib_tmproot" "$bib_simout" || { echo "[loss $BIB_PROC] ERROR: finalize sim" >&2; exit 1; }
    bib_finalize "$bib_ids" "${BIB_OUT}/sim/${bib_name}.ids"
    rm -f "$bib_tmproot"
else
    echo "[loss $BIB_PROC] $bib_name: sim exists, skipping ddsim"
fi

# ---- 3) convert: BX column = global event id ------------------------------
bib_csvtmp="${BIB_SCRATCH}/${bib_name}.csv"
echo "[loss $BIB_PROC] $bib_name: convert ..."
python3 "$BIB_CONVERTER" \
    --input "$bib_simout" --output "$bib_csvtmp" \
    --mode "$BIB_CONV_MODE" --compact "$BIB_COMPACT" \
    --geometry "$BIB_GEOMCFG" \
    --collections "${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/collections_config.yaml" \
    --allow-empty --col-offset "$BIB_COLOFF" --row-offset "$BIB_ROWOFF" --bx-offset "$bib_first"
bib_rc=$?
if [ $bib_rc -ne 0 ] || [ ! -f "$bib_csvtmp" ]; then
    echo "[loss $BIB_PROC] ERROR: converter failed for $bib_name (rc=$bib_rc)" >&2; exit 1
fi
bib_ok=1
bib_finalize "${BIB_SCRATCH}/${bib_name}_extended.csv" "${BIB_OUT}/csv/${bib_name}_extended.csv" || bib_ok=0
bib_finalize "${BIB_SCRATCH}/${bib_name}.metadata.json" "${BIB_OUT}/csv/${bib_name}.metadata.json" || bib_ok=0
bib_finalize "$bib_ids" "${BIB_OUT}/csv/${bib_name}.ids" || bib_ok=0
[ $bib_ok -eq 1 ] && { bib_finalize "$bib_csvtmp" "$bib_csvout" || bib_ok=0; }
if [ $bib_ok -ne 1 ]; then echo "[loss $BIB_PROC] ERROR: finalize csv failed for $bib_name" >&2; exit 1; fi
[ -n "${_CONDOR_SCRATCH_DIR:-}" ] || rm -rf "$BIB_SCRATCH"
echo "[loss $BIB_PROC] $bib_name done -> $(( $(wc -l < "$bib_csvout") - 1 )) hits from $BIB_NPER events"
exit 0
