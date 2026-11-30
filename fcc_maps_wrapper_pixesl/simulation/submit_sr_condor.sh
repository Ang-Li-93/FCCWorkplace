#!/usr/bin/env bash
#
# submit_sr_condor.sh  -  HTCondor production over synchrotron-radiation
#                         .hepevt files, NPER files per job (track B, own ddsim).
#
#   bash submit_sr_condor.sh [--submit]
#
# Scans SRCDIR for output_<id>.hepevt, writes a NEW TIMESTAMPED id list and a
# .sub queuing NJOBS = ceil(N/NPER) jobs of run_sr_chunk.sh (concatenate NPER
# files -> one ddsim run of NPER events -> PixESL CSV with BX = file id).
# Dry run unless --submit. Afterwards:
#   OUTDIR=<OUTDIR> TAG=<tag> PREFIX=chunk SAMPLE_WEIGHT=.. SAMPLE_NTOT=.. bash harvest_bib.sh
#
# Chunk outputs are named chunk_<first>_<last> after the ids they contain, so
# re-submitting the SAME list resumes; a different NPER or source would
# partition the files differently and double count -> OUTDIR carries a
# production_config.txt lock (SRCDIR, NPER) and the script refuses drift.
#
# Env config:
#   SRCDIR    .hepevt dir             (default: BIB/LCC/V106.2/SR/core)
#   OUTDIR    output root             (default: BIB_derived/sim/SR_<core|halo>_LCC_V106p2)
#   NPER      files per job           (default 20: ~5 min start-up + 20 x 5 s core / 25 s halo)
#   NFILES    cap on files, -1 = all  (default -1)
#   IDFILE    explicit id list (one per line) instead of scanning SRCDIR
#   COMPACT   BIB compact xml         (default MAPS_o1_v01_BIB_v2.xml)
#   STEERING  ddsim steering          (default maps_bib_steer.py; boost 0.015 is right for SR)
#   JOB_ENV   extra "VAR=value ..." for the runner (BIB_CONV_MODE, BIB_GEOMCFG, BIB_COLOFF, BIB_ROWOFF, BIB_DDSIM_TIMEOUT)
#   ACCT_GROUP / REQUEST_MEMORY / REQUEST_DISK / MAXRUNTIME / FORCE

set -euo pipefail
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT="$( cd "$HERE/../.." >/dev/null 2>&1 && pwd )"

SRCDIR="${SRCDIR:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB/LCC/V106.2/SR/core}"
OUTDIR="${OUTDIR:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_derived/sim/SR_$(basename "$SRCDIR")_LCC_V106p2}"
NPER="${NPER:-20}"
NFILES="${NFILES:--1}"
COMPACT="${COMPACT:-${REPO_ROOT}/k4geo/FCCee/BNL_MAPS/compact/MAPS_o1_v01/MAPS_o1_v01_BIB_v2.xml}"
STEERING="${STEERING:-${REPO_ROOT}/fcc_maps_wrapper_pixesl/simulation/maps_bib_steer.py}"
ACCT_GROUP="${ACCT_GROUP:-group_usfcc}"
JOB_ENV="${JOB_ENV:-}"
REQUEST_MEMORY="${REQUEST_MEMORY:-8192}"
REQUEST_DISK="${REQUEST_DISK:-4194304}"    # KB = 4 GB (20 halo files = 200 MB text + output)
MAXRUNTIME="${MAXRUNTIME:-28800}"
FORCE="${FORCE:-0}"

RUNNER="${HERE}/run_sr_chunk.sh"
SUBDIR="${OUTDIR}/condor"; LOGDIR="${SUBDIR}/logs"
STAMP="$(date +%Y%m%d_%H%M%S)"
IDLIST="${SUBDIR}/idlist_${STAMP}.txt"
SUBFILE="${SUBDIR}/maps_sr_${STAMP}.sub"
LOCK="${OUTDIR}/production_config.txt"

for f in "$COMPACT" "$STEERING" "$RUNNER"; do
    [ -e "$f" ] || { echo "ERROR: missing $f" >&2; exit 1; }
done
[ -d "$SRCDIR" ] || { echo "ERROR: missing SRCDIR $SRCDIR" >&2; exit 1; }
command -v condor_submit >/dev/null 2>&1 || { echo "ERROR: condor_submit not found" >&2; exit 1; }
mkdir -p "$OUTDIR/sim" "$OUTDIR/csv" "$LOGDIR"; chmod +x "$RUNNER"

# partition lock
WANT="SRCDIR=${SRCDIR} NPER=${NPER}"
if [ -s "$LOCK" ]; then
    HAVE=$(head -n1 "$LOCK")
    if [ "$HAVE" != "$WANT" ]; then
        echo "ERROR: OUTDIR already holds a production with '$HAVE'," >&2
        echo "       requested '$WANT'. Chunks would not line up (double counting)." >&2
        echo "       Use another OUTDIR or keep the same SRCDIR/NPER." >&2
        exit 1
    fi
else
    echo "$WANT" > "$LOCK"
fi

NQUEUED=$(condor_q -af Cmd Args 2>/dev/null \
          | awk -v r="$RUNNER" -v o="$OUTDIR" '$1==r && $NF==o' | wc -l)
NQUEUED=${NQUEUED:-0}

if [ -n "${IDFILE:-}" ]; then
    [ -s "$IDFILE" ] || { echo "ERROR: IDFILE $IDFILE missing or empty" >&2; exit 1; }
    sed -n 's/^\s*\([0-9]\+\)\s*$/\1/p' "$IDFILE" | sort -n > "$IDLIST"
else
    ls "$SRCDIR" | sed -n 's/^output_\([0-9]\+\)\.hepevt$/\1/p' | sort -n > "$IDLIST"
fi
if [ "$NFILES" -gt 0 ]; then
    head -n "$NFILES" "$IDLIST" > "${IDLIST}.tmp" && mv "${IDLIST}.tmp" "$IDLIST"
fi
NFOUND=$(wc -l < "$IDLIST")
[ "$NFOUND" -gt 0 ] || { echo "ERROR: no output_<id>.hepevt in $SRCDIR" >&2; exit 1; }
NJOBS=$(( (NFOUND + NPER - 1) / NPER ))

cat > "$SUBFILE" <<EOS
# MAPS SR production ${STAMP} -- ${NJOBS} jobs x ${NPER} files = ${NFOUND} hepevt files
universe                = vanilla
executable              = ${RUNNER}
arguments               = \$(Process) ${NPER} ${IDLIST} ${COMPACT} ${STEERING} ${SRCDIR} ${OUTDIR}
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

echo "================================================================"
echo "[submit] SR: ${NJOBS} jobs x ${NPER} files = ${NFOUND} hepevt files"
echo "[submit] source   : ${SRCDIR}"
echo "[submit] compact  : ${COMPACT}"
echo "[submit] steering : ${STEERING}"
echo "[submit] outdir   : ${OUTDIR}"
echo "[submit] id list  : ${IDLIST}"
echo "[submit] job env  : ${JOB_ENV:-<none>}"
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
    echo "[submit] then:     OUTDIR=${OUTDIR} PREFIX=chunk TAG=<tag> bash ${HERE}/harvest_bib.sh"
else
    echo "[submit] DRY RUN -- wrote ${SUBFILE} but did NOT submit. Re-run with --submit."
fi
