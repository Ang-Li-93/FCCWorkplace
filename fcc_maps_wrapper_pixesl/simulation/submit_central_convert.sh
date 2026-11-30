#!/usr/bin/env bash
#
# submit_central_convert.sh  -  HTCondor campaign converting a centrally
#                               simulated BIB sample to PixESL CSV (track A,
#                               no Geant4).
#
#   bash submit_central_convert.sh [--submit]
#
# Scans SRCDIR for output_<id>.root (1 file = 1 event), writes a NEW
# TIMESTAMPED id list and a .sub that queues NJOBS = ceil(N/NBX) jobs of
# run_central_convert.sh (converter in --mode resegment, 20 um frame offsets
# 465/495, one CSV per input file, atomic, per-file resume). Dry run unless
# --submit. Afterwards: OUTDIR=<OUTDIR> TAG=<tag> bash harvest_bib.sh
#
# This replaces the hand-written convert_central.sub of the July 2026 IPC
# campaign (394 jobs x 50 files), with the same guards as submit_bib_condor.sh:
# fresh timestamped list per submission, refuse --submit while a previous
# cluster on this OUTDIR is queued (FORCE=1 overrides), initialdir pinned.
#
# Env config:
#   SRCDIR    central sample dir   (default: IPC_LCC_V106p2 mirror)
#   OUTDIR    output root          (default: BIB_derived/convert/<basename SRCDIR>_central)
#   NBX       files per job        (default 50; ~65 s per file = geometry load)
#   NBXTOTAL  cap on files, -1=all (default -1)
#   BXFILE    explicit id list (one per line) instead of scanning SRCDIR
#   COMPACT   compact xml for the cellID decoder / VolumeManager
#             (default MAPS_o1_v01_BIB_v2.xml; the vertex detector is the same in all BIB variants)
#   ACCT_GROUP / REQUEST_MEMORY / MAXRUNTIME / FORCE

set -euo pipefail
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT="$( cd "$HERE/../.." >/dev/null 2>&1 && pwd )"

SRCDIR="${SRCDIR:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD/IPC_LCC_V106p2}"
OUTDIR="${OUTDIR:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_derived/convert/$(basename "$SRCDIR")_central}"
NBX="${NBX:-50}"
NBXTOTAL="${NBXTOTAL:--1}"
COMPACT="${COMPACT:-${REPO_ROOT}/k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml}"
ACCT_GROUP="${ACCT_GROUP:-group_usfcc}"
REQUEST_MEMORY="${REQUEST_MEMORY:-4096}"   # MB; converter + dd4hep geometry ~2.5 GB
MAXRUNTIME="${MAXRUNTIME:-14400}"          # s = 4 h (50 files x ~65 s + margin)
FORCE="${FORCE:-0}"

RUNNER="${HERE}/run_central_convert.sh"
SUBDIR="${OUTDIR}/condor"; LOGDIR="${SUBDIR}/logs"
STAMP="$(date +%Y%m%d_%H%M%S)"
BXLIST="${SUBDIR}/bxlist_${STAMP}.txt"
SUBFILE="${SUBDIR}/convert_central_${STAMP}.sub"

for f in "$COMPACT" "$RUNNER"; do
    [ -e "$f" ] || { echo "ERROR: missing $f" >&2; exit 1; }
done
[ -d "$SRCDIR" ] || { echo "ERROR: missing SRCDIR $SRCDIR" >&2; exit 1; }
command -v condor_submit >/dev/null 2>&1 || { echo "ERROR: condor_submit not found" >&2; exit 1; }
mkdir -p "$OUTDIR/csv" "$LOGDIR"; chmod +x "$RUNNER"

NQUEUED=$(condor_q -af Cmd Args 2>/dev/null \
          | awk -v r="$RUNNER" -v o="$OUTDIR" '$1==r && $NF==o' | wc -l)
NQUEUED=${NQUEUED:-0}

if [ -n "${BXFILE:-}" ]; then
    [ -s "$BXFILE" ] || { echo "ERROR: BXFILE $BXFILE missing or empty" >&2; exit 1; }
    sed -n 's/^\s*\([0-9]\+\)\s*$/\1/p' "$BXFILE" | sort -n > "$BXLIST"
else
    ls "$SRCDIR" | sed -n 's/^output_\([0-9]\+\)\.root$/\1/p' | sort -n > "$BXLIST"
fi
if [ "$NBXTOTAL" -gt 0 ]; then
    head -n "$NBXTOTAL" "$BXLIST" > "${BXLIST}.tmp" && mv "${BXLIST}.tmp" "$BXLIST"
fi
NFOUND=$(wc -l < "$BXLIST")
[ "$NFOUND" -gt 0 ] || { echo "ERROR: no output_<id>.root in $SRCDIR" >&2; exit 1; }
NJOBS=$(( (NFOUND + NBX - 1) / NBX ))

cat > "$SUBFILE" <<EOS
# central-sample conversion ${STAMP} -- ${NJOBS} jobs x ${NBX} files = ${NFOUND} files from ${SRCDIR}
universe                = vanilla
executable              = ${RUNNER}
arguments               = \$(Process) ${NBX} ${BXLIST} ${COMPACT} ${SRCDIR} ${OUTDIR}
initialdir              = ${LOGDIR}
should_transfer_files   = NO
getenv                  = False
request_cpus            = 1
request_memory          = ${REQUEST_MEMORY}
accounting_group        = ${ACCT_GROUP}
accounting_group_user   = ${USER}
+MaxRuntime             = ${MAXRUNTIME}
output                  = ${LOGDIR}/job_${STAMP}_\$(Process).out
error                   = ${LOGDIR}/job_${STAMP}_\$(Process).err
log                     = ${LOGDIR}/job_${STAMP}_\$(Process).log
queue ${NJOBS}
EOS

echo "================================================================"
echo "[submit] central convert: ${NJOBS} jobs x ${NBX} files = ${NFOUND} files"
echo "[submit] source   : ${SRCDIR}"
echo "[submit] compact  : ${COMPACT}"
echo "[submit] outdir   : ${OUTDIR}"
echo "[submit] id list  : ${BXLIST}"
echo "[submit] acct grp : ${ACCT_GROUP}   sub: ${SUBFILE}"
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
    echo "[submit] then:     OUTDIR=${OUTDIR} TAG=<tag> bash ${HERE}/harvest_bib.sh"
else
    echo "[submit] DRY RUN -- wrote ${SUBFILE} but did NOT submit. Re-run with --submit."
fi
