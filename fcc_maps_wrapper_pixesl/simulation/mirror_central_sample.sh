#!/usr/bin/env bash
#
# mirror_central_sample.sh  -  copy one centrally simulated BIB sample
#                              (flat dir of output_<id>.root on EOS) to gpfs.
#
#   bash mirror_central_sample.sh SAMPLE                 # copy now, in this shell
#   bash mirror_central_sample.sh SAMPLE --condor        # write the .sub only (dry run)
#   bash mirror_central_sample.sh SAMPLE --condor --submit
#
#   SAMPLE  directory name under the central sim tree, e.g.
#           IPC_LCC_V106p2, SR_core_LCC_V106p2, SR_halo_LCC_V106p2,
#           collimation_LCC_V106p2   (xrdfs ls of MIRROR_SRCROOT shows them)
#
# Successor of MAPS_storage/BIB_central/mirror_central_job.sh (IPC only, July
# 2026): same mechanics, parametrised by sample. One `xrdfs ls -l` of the flat
# directory (no recursive walk: that stalls on EOS), then 12 parallel xrdcp
# streams, size-checked, resumable (a re-run copies only missing/short files),
# up to 6 passes, final verification. Reads the EOS `.sys.v#.` version stubs
# out of the listing.
#
# Env config (all optional):
#   MIRROR_SRCROOT  EOS dir holding the samples
#                   (default: eospublic key4hep_2026_04_08/91GeV/ALLEGRO_o1_v03_mdi_v2_CAD/sim)
#   MIRROR_DSTROOT  gpfs dir holding the samples
#                   (default: MAPS_storage/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD)
#   MIRROR_WDIR     work dir: listing, failure lists, condor logs
#                   (default: MAPS_storage/BIB_central/mirror_work_<SAMPLE>)
#   MIRROR_MAX      copy only the first N listed files (smoke test)
#   MIRROR_WORKERS  parallel xrdcp streams (default 12)
#   KRB5CCNAME      Kerberos cache; condor does not forward tickets, so the job
#                   points at the ticket file on the shared home (kinit lia@CERN.CH
#                   on the login node refreshes it for a running job)
#
# After completion the sample is READ-ONLY input for run_central_convert.sh.

SAMPLE="${1:?usage: mirror_central_sample.sh SAMPLE [--condor [--submit]]}"
shift
MODE="run"; SUBMIT=0
for a in "$@"; do
    case "$a" in
        --condor) MODE="condor" ;;
        --submit) SUBMIT=1 ;;
        *) echo "ERROR: unknown option $a" >&2; exit 1 ;;
    esac
done

SERVER="${MIRROR_SERVER:-root://eospublic.cern.ch}"
SRCROOT="${MIRROR_SRCROOT:-/eos/experiment/fcc/ee/simulation/key4hep_2026_04_08/91GeV/ALLEGRO_o1_v03_mdi_v2_CAD/sim}"
DSTROOT="${MIRROR_DSTROOT:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_central/ALLEGRO_o1_v03_mdi_v2_CAD}"
WDIR="${MIRROR_WDIR:-/gpfs/mnt/gpfs01/usfcc/MAPS_storage/BIB_central/mirror_work_${SAMPLE}}"
WORKERS="${MIRROR_WORKERS:-12}"
export KRB5CCNAME="${KRB5CCNAME:-FILE:/usatlas/u/ali3/krb5cc_101884}"

SRC="$SRCROOT/$SAMPLE"
DST="$DSTROOT/$SAMPLE"
FILES="$WDIR/files_${SAMPLE}.txt"
mkdir -p "$WDIR" || exit 1

# ---------------------------------------------------------------- condor mode
if [ "$MODE" = "condor" ]; then
    SELF="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )/$(basename "${BASH_SOURCE[0]}")"
    SUBFILE="$WDIR/mirror_${SAMPLE}.sub"
    ENVLINE="KRB5CCNAME=${KRB5CCNAME}"
    for v in MIRROR_SERVER MIRROR_SRCROOT MIRROR_DSTROOT MIRROR_WDIR MIRROR_MAX MIRROR_WORKERS; do
        [ -n "${!v:-}" ] && ENVLINE="$ENVLINE $v=${!v}"
    done
    cat > "$SUBFILE" <<EOS
# mirror of $SRC -> $DST
universe                = vanilla
executable              = ${SELF}
arguments               = ${SAMPLE}
initialdir              = ${WDIR}
should_transfer_files   = NO
getenv                  = False
environment             = "${ENVLINE}"
request_cpus            = 2
request_memory          = 2048
accounting_group        = ${ACCT_GROUP:-group_usfcc}
accounting_group_user   = ${USER}
output                  = ${WDIR}/mirror_${SAMPLE}.out
error                   = ${WDIR}/mirror_${SAMPLE}.err
log                     = ${WDIR}/mirror_${SAMPLE}.log
queue
EOS
    echo "[mirror] wrote $SUBFILE  (source $SRC)"
    if [ "$SUBMIT" = "1" ]; then
        command -v condor_submit >/dev/null 2>&1 || { echo "ERROR: condor_submit not found" >&2; exit 1; }
        condor_submit "$SUBFILE"
        echo "[mirror] monitor: tail -f $WDIR/mirror_${SAMPLE}.out"
    else
        echo "[mirror] DRY RUN -- not submitted. Re-run with --condor --submit."
    fi
    exit 0
fi

# ------------------------------------------------------------------- run mode
# xrootd client: system install, else from the key4hep stack
if ! command -v xrdcp >/dev/null 2>&1; then
    set --
    # shellcheck source=/dev/null
    source /cvmfs/sw.hsf.org/key4hep/setup.sh -r 2026-04-08 >/dev/null 2>&1
fi
echo "[$(date)] host=$(hostname) xrdcp=$(command -v xrdcp) sample=$SAMPLE"
echo "[$(date)] src=$SERVER/$SRC"
echo "[$(date)] dst=$DST"
klist 2>&1 | head -3

export SERVER SRC DST
copyone() {   # "size path" failure-list
    size="${1%% *}"; path="${1#* }"
    dst="$DST/$(basename "$path")"
    if [ -f "$dst" ] && [ "$(stat -c%s "$dst")" = "$size" ]; then return 0; fi
    xrdcp -f -s "$SERVER/$path" "$dst" || { echo "$path" >> "$2"; return 0; }
}
export -f copyone

# ---- Phase 1: one flat listing (kept; delete the file to re-enumerate) ----
if [ ! -s "$FILES" ]; then
    echo "[$(date)] phase 1: listing $SRC ..."
    xrdfs "$SERVER" ls -l "$SRC" > "$WDIR/ls_${SAMPLE}.raw" 2> "$WDIR/ls_${SAMPLE}.err" \
        || { echo "ERROR: xrdfs ls failed (ticket? path?)"; cat "$WDIR/ls_${SAMPLE}.err"; exit 1; }
    # keep regular files, drop EOS version stubs; "size path"
    grep -v '\.sys\.v#' "$WDIR/ls_${SAMPLE}.raw" \
        | awk '/^-/ {out=""; for(i=7;i<=NF;i++) out=out (i>7?" ":"") $i; print $4, out}' > "$FILES.tmp"
    if [ -n "${MIRROR_MAX:-}" ]; then head -n "$MIRROR_MAX" "$FILES.tmp" > "$FILES"; rm -f "$FILES.tmp"
    else mv "$FILES.tmp" "$FILES"; fi
fi
awk '{s+=$1} END {printf "[listing] %d files, %.1f GB total\n", NR, s/1e9}' "$FILES"
[ -s "$FILES" ] || { echo "ERROR: empty listing"; exit 1; }
mkdir -p "$DST"

# ---- Phase 2: copy passes -------------------------------------------------
for pass in 1 2 3 4 5 6; do
    FAIL="$WDIR/failures_${SAMPLE}_pass$pass.txt"
    : > "$FAIL"
    echo "[$(date)] copy pass $pass ($WORKERS workers)..."
    xargs -a "$FILES" -d '\n' -P"$WORKERS" -I{} bash -c 'copyone "$@"' _ {} "$FAIL"
    nfail=$(wc -l < "$FAIL")
    echo "[$(date)] pass $pass done, failures: $nfail"
    [ "$nfail" -eq 0 ] && break
    sleep 60
done

# ---- Final verification: every listed file present with the listed size --
MISSING="$WDIR/still_missing_${SAMPLE}.txt"
: > "$MISSING"
while IFS= read -r line; do
    size="${line%% *}"; path="${line#* }"
    dst="$DST/$(basename "$path")"
    if [ ! -f "$dst" ] || [ "$(stat -c%s "$dst")" != "$size" ]; then echo "$path" >> "$MISSING"; fi
done < "$FILES"

echo "[$(date)] ===== FINAL SUMMARY ($SAMPLE) ====="
echo "listed files:  $(wc -l < "$FILES")"
echo "still missing: $(wc -l < "$MISSING")"
du -sh "$DST"
if [ -s "$MISSING" ]; then echo "STATUS: INCOMPLETE (see $MISSING; re-run to resume)"; exit 1
else echo "STATUS: COMPLETE"; chmod -R a-w "$DST" 2>/dev/null; fi
