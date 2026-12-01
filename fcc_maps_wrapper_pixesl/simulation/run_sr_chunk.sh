#!/usr/bin/env bash
#
# run_sr_chunk.sh  -  one SELF-CONTAINED HTCondor job: a chunk of NPER .hepevt
#                     files (synchrotron radiation, one file = one event = one
#                     sub-sample of the beam) through ONE ddsim run + PixESL
#                     conversion, BX column = generator file id.
#
#   run_sr_chunk.sh PROC NPER IDLIST COMPACT STEERING SRCDIR OUTDIR
#
#   PROC      condor $(Process): this job handles lines [PROC*NPER, PROC*NPER+NPER)
#             of IDLIST (one file id per line, from submit_sr_condor.sh)
#   SRCDIR    dir of output_<id>.hepevt
#   OUTDIR    writes OUTDIR/sim/chunk_<first>_<last>.edm4hep.root and
#             OUTDIR/csv/chunk_<first>_<last>{.csv,_extended.csv,.metadata.json,.ids}
#
# Why chunks: a ddsim run costs ~300 s of start-up (geometry + EMZ physics
# tables + field map) and only ~5 s (core) / ~25 s (halo) per SR file, so one
# file per run would spend 98 % of the CPU initialising. The NPER files are
# CONCATENATED into one multi-event HEPEvt file (the format is a sequence of
# "<n> + n particle lines" blocks), ddsim reads them as NPER successive events
# (`--numberOfEvents -1`). NOT `--inputFiles a b c`: ddsim overlays several
# input files into the SAME event (that is its pile-up mechanism).
#
# Per chunk: concat (line count checked) -> ddsim under a walltime watchdog
# with 2 deterministic seeds (BIB_SEED = 42 + first id [+1,000,000]) ->
# event count checked == NPER -> convert with --bx-offset 0 (BX = event index)
# -> BX remapped to the generator file id with the chunk's id list -> atomic
# finalize (csv LAST = done marker) -> ledger OUTDIR/ledger/chunk_<f>_<l>.status.
# Same conventions as run_bib_chunk.sh: BIB_-prefixed variables (setup_MAPS.sh
# clobbers generic names), `set --` before sourcing, no set -e/-u (ddsim crashes).

BIB_PROC="$1"
BIB_NPER="$2"
BIB_LIST="$3"
BIB_COMPACT="$4"
BIB_STEER="$5"
BIB_SRC="$6"
BIB_OUT="$7"

BIB_SEED_BASE=42
BIB_DDSIM_TIMEOUT="${BIB_DDSIM_TIMEOUT:-3600}"
BIB_COLOFF="${BIB_COLOFF:-465}"
BIB_ROWOFF="${BIB_ROWOFF:-495}"
BIB_CONV_MODE="${BIB_CONV_MODE:-decode_cellid}"

BIB_REPO_ROOT="$( cd "$( dirname "${BASH_SOURCE[0]}" )/../.." >/dev/null 2>&1 && pwd )"
BIB_CONVERTER="${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/convert_simhits_to_pixesl.py"
BIB_GEOMCFG="${BIB_GEOMCFG:-${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/geometry_config.yaml}"
BIB_SCRATCH="${_CONDOR_SCRATCH_DIR:-$(mktemp -d)}/sr_${BIB_PROC}"

echo "[sr $BIB_PROC] host=$(hostname)  nper=$BIB_NPER  scratch=$BIB_SCRATCH"
echo "[sr $BIB_PROC] compact=$(basename "$BIB_COMPACT")  conv_mode=$BIB_CONV_MODE  geomcfg=$(basename "$BIB_GEOMCFG")  coloff=$BIB_COLOFF rowoff=$BIB_ROWOFF"
mkdir -p "$BIB_OUT/sim" "$BIB_OUT/csv" "$BIB_OUT/ledger" "$BIB_SCRATCH"

set --
# shellcheck source=/dev/null
source "${BIB_REPO_ROOT}/setup_MAPS.sh" >/dev/null 2>&1
command -v ddsim >/dev/null 2>&1 || { echo "[sr $BIB_PROC] ERROR: ddsim not found" >&2; exit 1; }
[ -f "$BIB_COMPACT" ]   || { echo "[sr $BIB_PROC] ERROR: missing compact $BIB_COMPACT" >&2; exit 1; }
[ -f "$BIB_LIST" ]      || { echo "[sr $BIB_PROC] ERROR: missing id list $BIB_LIST" >&2; exit 1; }
[ -f "$BIB_CONVERTER" ] || { echo "[sr $BIB_PROC] ERROR: missing converter $BIB_CONVERTER" >&2; exit 1; }

BIB_FIRSTLINE=$(( BIB_PROC * BIB_NPER + 1 ))
BIB_IDS=$(sed -n "${BIB_FIRSTLINE},$(( BIB_FIRSTLINE + BIB_NPER - 1 ))p" "$BIB_LIST")
[ -n "$BIB_IDS" ] || { echo "[sr $BIB_PROC] nothing to do (list exhausted)"; exit 0; }
bib_first=$(echo "$BIB_IDS" | head -n1); bib_last=$(echo "$BIB_IDS" | tail -n1)
bib_n=$(echo "$BIB_IDS" | wc -l)
bib_name="chunk_${bib_first}_${bib_last}"
bib_simout="${BIB_OUT}/sim/${bib_name}.edm4hep.root"
bib_csvout="${BIB_OUT}/csv/${bib_name}.csv"

bib_finalize() {
    bib_fin_tmp="$(dirname "$2")/.$(basename "$2").tmp.$$"
    cp "$1" "$bib_fin_tmp" && mv "$bib_fin_tmp" "$2"
}
bib_ledger() {   # outcome rc seeds
    echo "$1 rc=$2 seeds=$3 n=$bib_n $(date -u +%FT%TZ)" > "${BIB_OUT}/ledger/.${bib_name}.status.tmp.$$" \
        && mv "${BIB_OUT}/ledger/.${bib_name}.status.tmp.$$" "${BIB_OUT}/ledger/${bib_name}.status"
}

if [ -s "$bib_simout" ] && [ -s "$bib_csvout" ]; then
    echo "[sr $BIB_PROC] $bib_name already done, skipping"; exit 0
fi

# ---- 1) concatenate the chunk's files into one multi-event HEPEvt file ----
bib_hep="${BIB_SCRATCH}/${bib_name}.hepevt"
bib_ids="${BIB_SCRATCH}/${bib_name}.ids"
if [ ! -s "$bib_simout" ]; then
    : > "$bib_hep"; : > "$bib_ids"; bib_lines=0
    for id in $BIB_IDS; do
        f="${BIB_SRC}/output_${id}.hepevt"
        if [ ! -s "$f" ]; then
            echo "[sr $BIB_PROC] ERROR: missing input $f" >&2; bib_ledger failed-input 1 -; exit 1
        fi
        cat "$f" >> "$bib_hep"; echo "$id" >> "$bib_ids"
        bib_lines=$(( bib_lines + $(wc -l < "$f") ))
    done
    if [ "$(wc -l < "$bib_hep")" != "$bib_lines" ]; then
        echo "[sr $BIB_PROC] ERROR: concatenation line count mismatch" >&2; bib_ledger failed-input 1 -; exit 1
    fi
    echo "[sr $BIB_PROC] $bib_name: $bib_n files, $bib_lines lines"

    # ---- 2) ddsim: one run, NPER events, watchdog + 2 seeds ---------------
    bib_tmproot="${BIB_SCRATCH}/${bib_name}.edm4hep.root"
    bib_rc=1; bib_outcome="failed-crash"
    for bib_try in 0 1; do
        bib_seed=$(( BIB_SEED_BASE + bib_first + bib_try * 1000000 ))
        echo "[sr $BIB_PROC] $bib_name: ddsim (seed $bib_seed, attempt $((bib_try+1)), timeout ${BIB_DDSIM_TIMEOUT}s) ..."
        BIB_SEED=$bib_seed \
        timeout -k 60 "$BIB_DDSIM_TIMEOUT" \
        ddsim --steeringFile "$BIB_STEER" \
              --compactFile  "$BIB_COMPACT" \
              --inputFiles   "$bib_hep" \
              --numberOfEvents -1 \
              --outputFile   "$bib_tmproot"
        bib_rc=$?
        if [ $bib_rc -eq 0 ] && [ -s "$bib_tmproot" ]; then
            bib_nev=$(python3 -c "import uproot,sys; print(uproot.open(sys.argv[1])['events'].num_entries)" "$bib_tmproot" 2>/dev/null)
            if [ "$bib_nev" = "$bib_n" ]; then bib_outcome="ok-seed$((bib_try+1))"; break; fi
            echo "[sr $BIB_PROC] WARN: $bib_nev events in output, expected $bib_n" >&2
            bib_rc=99; bib_outcome="failed-nevents"
        elif [ $bib_rc -eq 124 ] || [ $bib_rc -eq 137 ]; then
            bib_outcome="failed-timeout"
        else
            bib_outcome="failed-crash"
        fi
        echo "[sr $BIB_PROC] WARN: ddsim attempt $((bib_try+1)) for $bib_name: $bib_outcome (rc=$bib_rc)" >&2
        rm -f "$bib_tmproot"
    done
    bib_ledger "$bib_outcome" "$bib_rc" "$((BIB_SEED_BASE + bib_first)),$((BIB_SEED_BASE + bib_first + 1000000))"
    if [ "$bib_rc" -ne 0 ]; then
        echo "[sr $BIB_PROC] ERROR: ddsim failed for $bib_name ($bib_outcome)" >&2; rm -f "$bib_tmproot" "$bib_hep"; exit 1
    fi
    bib_finalize "$bib_tmproot" "$bib_simout" || { echo "[sr $BIB_PROC] ERROR: finalize sim" >&2; exit 1; }
    bib_finalize "$bib_ids" "${BIB_OUT}/sim/${bib_name}.ids"
    rm -f "$bib_tmproot" "$bib_hep"
else
    echo "[sr $BIB_PROC] $bib_name: sim exists, skipping ddsim"
    cp "${BIB_OUT}/sim/${bib_name}.ids" "$bib_ids" || { echo "[sr $BIB_PROC] ERROR: missing ${bib_name}.ids next to the sim" >&2; exit 1; }
fi

# ---- 3) convert: BX = event index, then remap to the generator file id ----
bib_csvtmp="${BIB_SCRATCH}/${bib_name}.csv"
echo "[sr $BIB_PROC] $bib_name: convert ..."
python3 "$BIB_CONVERTER" \
    --input "$bib_simout" --output "$bib_csvtmp" \
    --mode "$BIB_CONV_MODE" --compact "$BIB_COMPACT" \
    --geometry "$BIB_GEOMCFG" \
    --collections "${BIB_REPO_ROOT}/fcc_maps_wrapper_pixesl/conversion/collections_config.yaml" \
    --allow-empty --col-offset "$BIB_COLOFF" --row-offset "$BIB_ROWOFF" --bx-offset 0
bib_rc=$?
if [ $bib_rc -ne 0 ] || [ ! -f "$bib_csvtmp" ]; then
    echo "[sr $BIB_PROC] ERROR: converter failed for $bib_name (rc=$bib_rc)" >&2; exit 1
fi
# remap: event index i (0-based) -> i-th id of the chunk; header untouched
for suf in "" "_extended"; do
    awk -F, -v OFS=, 'NR==FNR {id[NR-1]=$1; next} FNR==1 {print; next} {$1=id[$1+0]; print}' \
        "$bib_ids" "${BIB_SCRATCH}/${bib_name}${suf}.csv" > "${BIB_SCRATCH}/${bib_name}${suf}.remap" \
        && mv "${BIB_SCRATCH}/${bib_name}${suf}.remap" "${BIB_SCRATCH}/${bib_name}${suf}.csv" \
        || { echo "[sr $BIB_PROC] ERROR: BX remap failed" >&2; exit 1; }
done
bib_ok=1
bib_finalize "${BIB_SCRATCH}/${bib_name}_extended.csv" "${BIB_OUT}/csv/${bib_name}_extended.csv" || bib_ok=0
bib_finalize "${BIB_SCRATCH}/${bib_name}.metadata.json" "${BIB_OUT}/csv/${bib_name}.metadata.json" || bib_ok=0
bib_finalize "$bib_ids" "${BIB_OUT}/csv/${bib_name}.ids" || bib_ok=0
[ $bib_ok -eq 1 ] && { bib_finalize "$bib_csvtmp" "$bib_csvout" || bib_ok=0; }
if [ $bib_ok -ne 1 ]; then echo "[sr $BIB_PROC] ERROR: finalize csv failed for $bib_name" >&2; exit 1; fi
[ -n "${_CONDOR_SCRATCH_DIR:-}" ] || rm -rf "$BIB_SCRATCH"
echo "[sr $BIB_PROC] $bib_name done -> $(( $(wc -l < "$bib_csvout") - 1 )) hits from $bib_n files"
exit 0
