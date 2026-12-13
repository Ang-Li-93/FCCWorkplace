#!/usr/bin/env bash
#
# loss_per_layer.sh  -  per-layer numbers of the beam-gas and Touschek productions
#                       (submit_loss_all.sh): scan every production, sum the regions
#                       and the two beams with their weights, plot each source.
#
#   source setup_MAPS.sh
#   bash fcc_maps_wrapper_pixesl/analysis/loss_per_layer.sh
#
# A source is the sum of its productions (regions along the beam line x beams):
#   per BX = sum_p count_p x w_p / events_p,   w_p = lost particles per BX of p,
# read from $STORE/BIB_derived/gen/<name>/generation.log. Only finished chunks
# are counted, so the script can run while the jobs are still going.
#
# Output (OUTDIR, default outputs/BIB/hits_per_layer):
#   loss_parts/<name>/counts.npz          one scan per production
#   loss_parts/<source>_<beam>/combine.md one beam alone (check: e+ against e-)
#   <source>/                             both beams: combine.md, tables and plots
#
# Env config:
#   SAMPLES   default "touschek brems coulomb"
#   BEAMS     default "e+ e-"
#   REGIONS   default "up ip dnear dfar"
#   FORCE=1   scan again even if counts.npz is newer than the sim files
#   PLOT=0    numbers only, no figures
#   WORKERS   scan processes (default 8)
#   THRESHOLDS       scan ladder in keV, e.g. "0 1 10 100 1000" (default: that of hits_per_layer.py);
#                    use another OUTDIR for another ladder
#   PLOT_THRESHOLDS  thresholds overlaid in the plots (default: that of hits_per_layer.py)

set -euo pipefail
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
STORE="${STORE:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage}"
OUTDIR="${OUTDIR:-outputs/BIB/hits_per_layer}"
SAMPLES="${SAMPLES:-touschek brems coulomb}"
BEAMS="${BEAMS:-e+ e-}"
REGIONS="${REGIONS:-up ip dnear dfar}"
WORKERS="${WORKERS:-8}"
HPL="python3 ${HERE}/hits_per_layer.py"

for sample in $SAMPLES; do
    case "$sample" in
        touschek) base=touschek;         short="Touschek";         long="Touschek" ;;
        brems)    base=beamgas_brems;    short="Beam-gas brems.";  long="Beam-gas bremsstrahlung" ;;
        coulomb)  base=beamgas_coulomb;  short="Beam-gas Coulomb"; long="Beam-gas Coulomb" ;;
        *) echo "unknown sample '$sample'" >&2; exit 2 ;;
    esac
    all_parts=()
    for beam in $BEAMS; do
        case "$beam" in e+) b=eplus ;; e-) b=eminus ;; *) echo "unknown beam '$beam'" >&2; exit 2 ;; esac
        beam_parts=()
        for region in $REGIONS; do
            name="${base}_${b}_${region}_LCC_V106p2"
            sim="${STORE}/BIB_derived/sim/${name}/sim"
            log="${STORE}/BIB_derived/gen/${name}/generation.log"
            w=$( { grep -o -E '[0-9.eE+-]+ lost particles per BX' "$log" 2>/dev/null || true; } | tail -1 | cut -d' ' -f1)
            nfiles=$( { find "$sim/" -maxdepth 1 -name '*.edm4hep.root' 2>/dev/null || true; } | wc -l)
            if [ -z "$w" ] || [ "$nfiles" -eq 0 ]; then
                echo "[loss] ${name}: no weight or no sim files yet, left out" >&2
                continue
            fi
            npz="${OUTDIR}/loss_parts/${name}/counts.npz"
            if [ "${FORCE:-0}" = 1 ] || [ ! -f "$npz" ] || [ -n "$(find "$sim/" -maxdepth 1 -name '*.edm4hep.root' -newer "$npz" -print -quit)" ]; then
                $HPL scan "$sim" --tag "loss_parts/${name}" --outdir "$OUTDIR" --workers "$WORKERS" ${THRESHOLDS:+--thresholds-kev $THRESHOLDS} | tail -3
            fi
            echo "[loss] ${name}: ${nfiles} chunks, weight ${w} per BX"
            beam_parts+=("loss_parts/${name}=${w}")
        done
        [ "${#beam_parts[@]}" -gt 0 ] || continue
        $HPL combine --outdir "$OUTDIR" --tag "loss_parts/${base}_${b}" --label "${long}, ${beam} beam only" \
             --parts "${beam_parts[@]}" > /dev/null
        all_parts+=("${beam_parts[@]}")
    done
    [ "${#all_parts[@]}" -gt 0 ] || { echo "[loss] ${sample}: nothing to combine" >&2; continue; }
    beams_text=$( [ "$BEAMS" = "e+ e-" ] && echo "both beams" || echo "${BEAMS} beam only" )
    $HPL combine --outdir "$OUTDIR" --tag "$base" --label "${long} @ Z, LCC V106.2, own ddsim (mdi_v2), ${beams_text}" \
         --parts "${all_parts[@]}"
    if [ "${PLOT:-1}" = 1 ]; then
        $HPL plot --outdir "$OUTDIR" --tag "$base" --short "$short" --subtitle "LCC V106.2 @ Z, ${beams_text}" \
             --label "${long} @ Z, LCC V106.2, own ddsim (mdi_v2), ${beams_text}" ${PLOT_THRESHOLDS:+--plot-thresholds $PLOT_THRESHOLDS} > /dev/null
        echo "[loss] ${base}: tables and plots in ${OUTDIR}/${base}/"
    fi
done
