#!/usr/bin/env bash
#
# submit_loss_all.sh  -  the beam-gas + Touschek production plan: every sample,
#                        both beams, four regions along the beam line. One
#                        call of submit_loss_condor.sh per (sample, beam, region).
#
#   bash submit_loss_all.sh [--submit]          # dry run without --submit
#
# Regions (s [m] along the e+ orbit relative to the IP, s > 0 downstream; the
# e- beam is the mirror image, same s):
#
#   up      s < -0.5         upstream, moving towards the IP
#   ip      -0.5 <= s < 0.5  central chamber
#   dnear   0.5 <= s < 3     downstream, up to the start of QC1
#   dfar    s >= 3           downstream inside QC1 (87-99.6 % of the rate, of
#                            which most at 5.5-6 m)
#
# Pilot of 1 Dec 2026 (40 events per region and sample, e+ beam): hits in the
# vertex barrel only from "up" and "ip"; 0 of 120 events with a hit in each of
# the three downstream regions. The downstream regions are simulated to turn
# that zero into an upper limit, "dfar" with the most events because its rate
# is 20-1000 times the rate of the others.
#
# Env config:
#   SAMPLES   default "touschek brems coulomb"
#   BEAMS     default "e+ e-"
#   NPER      events per job (default 200: ~6 min start-up + 10-30 s per event)
#   PLAN      "region:smin:smax:njobs ..." ('' = open end)
#             default "up::-0.5:20 ip:-0.5:0.5:20 dnear:0.5:3:10 dfar:3::100"
#             = 4000 + 4000 + 2000 + 20000 events per sample and beam
# Everything else (COMPACT, STEERING, JOB_ENV, REQUEST_MEMORY, STORE, ...) is
# passed through to submit_loss_condor.sh.

set -euo pipefail
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"

SAMPLES="${SAMPLES:-touschek brems coulomb}"
BEAMS="${BEAMS:-e+ e-}"
export NPER="${NPER:-200}"
PLAN="${PLAN:-up::-0.5:20 ip:-0.5:0.5:20 dnear:0.5:3:10 dfar:3::100}"

njobs_total=0
for sample in $SAMPLES; do
    for beam in $BEAMS; do
        for item in $PLAN; do
            IFS=: read -r region smin smax njobs <<< "$item"
            echo
            echo "######## ${sample} ${beam} ${region}"
            SAMPLE="$sample" BEAM="$beam" REGION="$region" SMIN="$smin" SMAX="$smax" NJOBS="$njobs" \
                bash "${HERE}/submit_loss_condor.sh" "$@"
            njobs_total=$(( njobs_total + njobs ))
        done
    done
done
echo
echo "[all] ${njobs_total} jobs x ${NPER} events = $(( njobs_total * NPER )) events in total$( [ "${1:-}" = "--submit" ] || echo "  (DRY RUN, nothing submitted)" )"
