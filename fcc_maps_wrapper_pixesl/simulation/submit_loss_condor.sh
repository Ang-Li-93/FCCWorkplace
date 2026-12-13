#!/usr/bin/env bash
#
# submit_loss_condor.sh  -  HTCondor production of the single-beam losses from
#                           Xsuite tracking (beam-gas bremsstrahlung, beam-gas
#                           Coulomb, Touschek), own ddsim.
#
#   SAMPLE=touschek|brems|coulomb [BEAM=e+|e-] [REGION=<name> SMIN=.. SMAX=..] \
#       [NJOBS=..] [NPER=..] bash submit_loss_condor.sh [--submit]
#
# Steps:
#  0) optional region: REGION=<name> with SMIN and/or SMAX keeps the losses with
#     SMIN <= s < SMAX (s [m] along the e+ orbit, relative to the IP, as in the
#     sample; s > 0 is downstream) via select_xsuite_losses.py. 87-99.6 % of the
#     rate is at s = 5.5-6 m, moving away from the IP: without regions nearly
#     all events go there. Each region is its own production with its own rate;
#     add the per-BX numbers of the regions.
#  1) generator files: xsuite_to_edm4hep.py turns the weighted loss list
#     (TTree "xsuite", one entry per lost particle with its rate) into NJOBS
#     edm4hep files of NPER events, ONE lost particle per event, drawn with a
#     probability proportional to its rate. File i uses the random stream
#     (SEED, i): a later submission with a larger NJOBS keeps the first files
#     and adds new ones. Existing files are never rewritten.
#  2) a .sub queuing NJOBS jobs of run_loss_chunk.sh (one generator file ->
#     one ddsim run, NO crossing-angle boost -> PixESL CSV, BX column = global
#     event id).
# Dry run unless --submit (step 1 is done in both cases: it takes seconds).
#
# Normalisation: with R the total rate of the sample [1/s] and f_BX = 39.688 MHz
# (12000 bunches, the filling the rates were computed for), one bunch crossing
# holds R / f_BX lost particles on average, so
#     per BX = (sum over all events) x (R / f_BX) / events.
# The script prints the harvest command with that weight. One beam (the e+
# ring); BEAM=e- gives the mirror image for the e- ring, a separate production.
#
# Env config:
#   SAMPLE    touschek | brems | coulomb (required)
#   BEAM      e+ (default) or e-
#   REGION    name of the s range (free text, goes into the directory names);
#             needs SMIN and/or SMAX [m]. Default: the whole sample
#   NJOBS     number of generator files = jobs       (default 200)
#   NPER      events per file                        (default 50)
#   SEED      seed of the event sampling             (default 42)
#   SRC       input .root (default BIB/LCC/V106.2/{touschek,beamgas}/Z/<SAMPLE>.root)
#   GENDIR    generator files (default BIB_derived/gen/<name>)
#   OUTDIR    output root     (default BIB_derived/sim/<name>)
#             <name> = touschek_<eplus|eminus>[_<REGION>]_LCC_V106p2,
#                      beamgas_<SAMPLE>_<eplus|eminus>[_<REGION>]_LCC_V106p2
#   COMPACT   BIB compact xml (default MAPS_o1_v01_BIB_v2.xml; the vertices sit
#             on the wall of the mdi_v2 CAD pipe, another pipe is wrong)
#   STEERING  ddsim steering  (default maps_bib_steer.py)
#   JOB_ENV   extra "VAR=value ..." for the runner (BIB_DDSIM_TIMEOUT, BIB_CONV_MODE, ...)
#   ACCT_GROUP / REQUEST_MEMORY / REQUEST_DISK / MAXRUNTIME / FORCE

set -euo pipefail
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT="$( cd "$HERE/../.." >/dev/null 2>&1 && pwd )"
STORE="${STORE:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage}"

SAMPLE="${SAMPLE:-}"
BEAM="${BEAM:-e+}"
case "$SAMPLE" in
    touschek)      SRC_DEFAULT="${STORE}/BIB/LCC/V106.2/touschek/Z/touschek.root"; NAME="touschek" ;;
    brems|coulomb) SRC_DEFAULT="${STORE}/BIB/LCC/V106.2/beamgas/Z/${SAMPLE}.root"; NAME="beamgas_${SAMPLE}" ;;
    *) echo "ERROR: set SAMPLE=touschek, brems or coulomb" >&2; exit 1 ;;
esac
case "$BEAM" in
    e+) BEAMNAME="eplus" ;;
    e-) BEAMNAME="eminus" ;;
    *) echo "ERROR: BEAM must be e+ or e-" >&2; exit 1 ;;
esac
REGION="${REGION:-}"; SMIN="${SMIN:-}"; SMAX="${SMAX:-}"
if [ -n "$REGION" ] && [ -z "${SMIN}${SMAX}" ]; then
    echo "ERROR: REGION=$REGION needs SMIN and/or SMAX [m]" >&2; exit 1
fi
if [ -z "$REGION" ] && [ -n "${SMIN}${SMAX}" ]; then
    echo "ERROR: SMIN/SMAX need a REGION name (it goes into the directory names)" >&2; exit 1
fi
NAME="${NAME}_${BEAMNAME}${REGION:+_${REGION}}_LCC_V106p2"

SRC="${SRC:-$SRC_DEFAULT}"
GENDIR="${GENDIR:-${STORE}/BIB_derived/gen/${NAME}}"
OUTDIR="${OUTDIR:-${STORE}/BIB_derived/sim/${NAME}}"
NJOBS="${NJOBS:-200}"
NPER="${NPER:-50}"
SEED="${SEED:-42}"
COMPACT="${COMPACT:-${REPO_ROOT}/k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml}"
STEERING="${STEERING:-${REPO_ROOT}/fcc_maps_wrapper_pixesl/simulation/maps_bib_steer.py}"
ACCT_GROUP="${ACCT_GROUP:-group_usfcc}"
JOB_ENV="${JOB_ENV:-}"
REQUEST_MEMORY="${REQUEST_MEMORY:-10240}"    # ddsim reaches 7.4 GB after 5 events
REQUEST_DISK="${REQUEST_DISK:-8388608}"    # KB = 8 GB
MAXRUNTIME="${MAXRUNTIME:-86400}"
FORCE="${FORCE:-0}"

RUNNER="${HERE}/run_loss_chunk.sh"
GENERATOR="${HERE}/xsuite_to_edm4hep.py"
SELECTOR="${HERE}/select_xsuite_losses.py"
SUBDIR="${OUTDIR}/condor"; LOGDIR="${SUBDIR}/logs"
STAMP="$(date +%Y%m%d_%H%M%S)"
IDLIST="${SUBDIR}/idlist_${STAMP}.txt"
SUBFILE="${SUBDIR}/maps_loss_${STAMP}.sub"
LOCK="${OUTDIR}/production_config.txt"

for f in "$COMPACT" "$STEERING" "$RUNNER" "$GENERATOR" "$SELECTOR" "$SRC"; do
    [ -e "$f" ] || { echo "ERROR: missing $f" >&2; exit 1; }
done
command -v condor_submit >/dev/null 2>&1 || { echo "ERROR: condor_submit not found" >&2; exit 1; }
mkdir -p "$OUTDIR/sim" "$OUTDIR/csv" "$LOGDIR" "$GENDIR"; chmod +x "$RUNNER"

# partition lock: the event ids of a chunk depend on NPER, the events on SRC/BEAM/SEED
WANT="SRC=${SRC} BEAM=${BEAM} SMIN=${SMIN:-none} SMAX=${SMAX:-none} NPER=${NPER} SEED=${SEED} GENDIR=${GENDIR}"
if [ -s "$LOCK" ]; then
    HAVE=$(head -n1 "$LOCK")
    if [ "$HAVE" != "$WANT" ]; then
        echo "ERROR: OUTDIR already holds a production with" >&2
        echo "         '$HAVE'," >&2
        echo "       requested" >&2
        echo "         '$WANT'." >&2
        echo "       Use another OUTDIR or keep the same settings (NJOBS may grow)." >&2
        exit 1
    fi
else
    echo "$WANT" > "$LOCK"
fi

NQUEUED=$(condor_q -af Cmd Args 2>/dev/null \
          | awk -v r="$RUNNER" -v o="$OUTDIR" '$1==r && $NF==o' | wc -l)
NQUEUED=${NQUEUED:-0}

run_in_env() {   # key4hep environment in a subshell (setup_MAPS.sh clobbers generic variables)
    (   set +eu; bib_cmd=("$@"); set --
        # shellcheck source=/dev/null
        source "${REPO_ROOT}/setup_MAPS.sh" >/dev/null 2>&1
        "${bib_cmd[@]}"
    )
}

# ---- 0) region: the part of the sample with SMIN <= s < SMAX --------------
GENSRC="$SRC"
if [ -n "$REGION" ]; then
    GENSRC="${GENDIR}/selection_${SAMPLE}_${REGION}.root"
    if [ ! -s "$GENSRC" ] || [ ! -s "${GENDIR}/selection.log" ]; then
        run_in_env python3 "$SELECTOR" -i "$SRC" -o "${GENSRC}.tmp" ${SMIN:+--smin "$SMIN"} ${SMAX:+--smax "$SMAX"} \
            > "${GENDIR}/selection.log.tmp" 2>&1 \
            || { echo "ERROR: select_xsuite_losses.py failed, see ${GENDIR}/selection.log.tmp" >&2; exit 1; }
        mv "${GENSRC}.tmp" "$GENSRC"
        grep -E "^(Selection|  [0-9])" "${GENDIR}/selection.log.tmp" > "${GENDIR}/selection.log"; rm -f "${GENDIR}/selection.log.tmp"
    fi
    sed 's/^ */[submit]   /' "${GENDIR}/selection.log"
fi

# ---- 1) generator files: write the missing ones only ----------------------
NHAVE=0
for i in $(seq 0 $(( NJOBS - 1 ))); do
    [ -s "${GENDIR}/${SAMPLE}_$(printf '%04d' "$i").root" ] && NHAVE=$(( NHAVE + 1 ))
done
GENLOG="${GENDIR}/generation.log"
if [ "$NHAVE" -lt "$NJOBS" ] || [ ! -s "$GENLOG" ]; then
    GENTMP="$(mktemp -d "${GENDIR}/.gen.XXXXXX")"
    echo "[submit] generating ${NJOBS} x ${NPER} events (${NHAVE} files exist, kept) ..."
    run_in_env python3 "$GENERATOR" -i "$GENSRC" -o "$GENTMP" -t "$SAMPLE" -n "$NJOBS" -e "$NPER" \
            --seed "$SEED" --beam "$BEAM" > "${GENTMP}/generation.log" 2>&1 \
        || { echo "ERROR: xsuite_to_edm4hep.py failed, see ${GENTMP}/generation.log" >&2; exit 1; }
    for f in "$GENTMP"/"${SAMPLE}"_*.root; do
        [ -s "${GENDIR}/$(basename "$f")" ] || mv "$f" "${GENDIR}/"
    done
    grep -v -E "^Written " "${GENTMP}/generation.log" > "$GENLOG"
    rm -rf "$GENTMP"
fi
grep -E "lost particles|one event|files, " "$GENLOG" | sed 's/^ */[submit]   /'
PERBX=$(sed -n 's/^ *\([0-9.eE+-]\+\) lost particles per BX.*/\1/p' "$GENLOG" | head -1)
[ -n "$PERBX" ] || { echo "ERROR: could not read 'lost particles per BX' from $GENLOG" >&2; exit 1; }

seq 0 $(( NJOBS * NPER - 1 )) > "$IDLIST"

cat > "$SUBFILE" <<EOS
# MAPS beam-loss production ${STAMP} -- ${NAME}: ${NJOBS} jobs x ${NPER} events
universe                = vanilla
executable              = ${RUNNER}
arguments               = \$(Process) ${NPER} ${GENDIR} ${SAMPLE} ${COMPACT} ${STEERING} ${OUTDIR}
initialdir              = ${LOGDIR}
should_transfer_files   = NO
getenv                  = False
environment             = "${JOB_ENV}"
request_cpus            = 1
request_memory          = ${REQUEST_MEMORY}
request_disk            = ${REQUEST_DISK}
accounting_group        = ${ACCT_GROUP}
accounting_group_user   = ${USER}
+MaxRuntime             = ${MAXRUNTIME}
output                  = ${LOGDIR}/job_${STAMP}_\$(Process).out
error                   = ${LOGDIR}/job_${STAMP}_\$(Process).err
log                     = ${LOGDIR}/job_${STAMP}_\$(Process).log
queue ${NJOBS}
EOS

HARVEST="OUTDIR=${OUTDIR} PREFIX=chunk TAG=${NAME} SAMPLE_WEIGHT=${PERBX} SAMPLE_NTOT=1 bash ${HERE}/harvest_bib.sh"
echo "================================================================"
echo "[submit] ${SAMPLE} ${BEAM}${REGION:+ region ${REGION} (s from ${SMIN:--6} to ${SMAX:-6} m)}: ${NJOBS} jobs x ${NPER} events = $(( NJOBS * NPER )) lost particles"
echo "[submit] source   : ${GENSRC}"
echo "[submit] gen files: ${GENDIR}/${SAMPLE}_<job>.root"
echo "[submit] compact  : ${COMPACT}"
echo "[submit] steering : ${STEERING}   (boost switched off by the runner)"
echo "[submit] outdir   : ${OUTDIR}"
echo "[submit] job env  : ${JOB_ENV:-<none>}"
echo "[submit] acct grp : ${ACCT_GROUP}   sub: ${SUBFILE}"
echo "[submit] per BX   : ${PERBX} lost particles (= harvest weight)"
echo "================================================================"

if [ "${1:-}" = "--submit" ]; then
    if [ "$NQUEUED" -gt 0 ] && [ "$FORCE" != "1" ]; then
        echo "ERROR: $NQUEUED job(s) from a previous submission of this OUTDIR are still queued." >&2
        echo "       Wait, condor_rm them, or re-run with FORCE=1." >&2
        exit 1
    fi
    echo "[submit] submitting ${NJOBS} jobs ..."
    condor_submit "$SUBFILE"
    echo "[submit] monitor:  condor_q ;  tail -f ${LOGDIR}/job_${STAMP}_0.err"
else
    echo "[submit] DRY RUN -- wrote ${SUBFILE} but did NOT submit. Re-run with --submit."
fi
echo "[submit] then:     ${HARVEST}"
